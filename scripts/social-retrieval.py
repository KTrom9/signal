"""Bounded public/authorized source retrieval feeding Signal's existing transcript queue."""
import argparse
import datetime as dt
import email.utils
import hashlib
import html
from html.parser import HTMLParser
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import tempfile
import time
import ipaddress
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

BASE = pathlib.Path(".signal-private")
TRANSCRIPTS = BASE / "transcripts"
INVENTORY = BASE / "inventory.json"
QUEUE = BASE / "retrieval-queue.json"
HEALTH = BASE / "retrieval-health.json"
ET_ZONE = ZoneInfo("America/Detroit")
MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_MEDIA_BYTES = 32 * 1024 * 1024
MAX_VIDEO_SECONDS = 120
MAX_SOURCES = 20
MAX_POSTS_PER_SOURCE = 8
HTTP_TIMEOUT = 15
SUPPORTED_PLATFORMS = {"X", "YouTube", "Reddit", "Discord", "Podcast", "Website"}
VIDEO_URL = re.compile(r"https://video\.twimg\.com/[A-Za-z0-9_./?=&%-]+\.mp4(?:\?[A-Za-z0-9_=&%-]+)?")


class EmbedParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.links = []
        self.times = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == "time" and attrs.get("datetime"):
            self.times.append(attrs["datetime"])

    def handle_data(self, data):
        value = " ".join(data.split())
        value = re.sub(r"\s*pic\.twitter\.com/\S+\s*$", "", value)
        if value:
            self.text.append(value)


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.metadata = {}
        self.times = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            key = attrs.get("property") or attrs.get("name")
            if key and attrs.get("content"):
                self.metadata[key.lower()] = attrs["content"]
        if tag == "time" and attrs.get("datetime"):
            self.times.append(attrs["datetime"])


class WebsiteTextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = []
        self.text = []
        self._title = False
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._title = True
        if tag in {"script", "style", "noscript", "svg", "nav", "footer", "header"}:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._title = False
        if tag in {"script", "style", "noscript", "svg", "nav", "footer", "header"} and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        value = " ".join(data.split())
        if not value:
            return
        if self._title:
            self.title.append(value)
        elif not self._skip:
            self.text.append(value)


def canonical_x_status(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Expected an HTTPS public X status URL")
    if (parsed.hostname or "").lower() not in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}:
        raise ValueError("Only public X status URLs are supported")
    match = re.fullmatch(r"/([A-Za-z0-9_]{1,15})/status/([0-9]+)(?:/video/[0-9]+)?/?", parsed.path)
    if not match:
        raise ValueError("Expected /{handle}/status/{id}")
    handle, status_id = match.groups()
    return f"https://x.com/{handle}/status/{status_id}", handle, status_id


def safe_https_get(url, allowed_hosts, limit=MAX_PAGE_BYTES, timeout=HTTP_TIMEOUT, headers=None):
    def validate_host(candidate):
        parsed_url = urllib.parse.urlsplit(candidate)
        hostname = (parsed_url.hostname or "").lower()
        if parsed_url.scheme != "https" or parsed_url.username or parsed_url.password or not hostname:
            raise ValueError("HTTPS URL without credentials is required")
        if not any(hostname == host or hostname.endswith("." + host) for host in allowed_hosts):
            raise ValueError("URL host is not permitted")
        if parsed_url.port not in (None, 443):
            raise ValueError("Only the standard HTTPS port is permitted")
        try:
            addresses = {entry[4][0] for entry in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)}
        except OSError as exc:
            raise ValueError("Host could not be resolved") from exc
        if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
            raise ValueError("Host resolves to a non-public network address")
        return hostname

    validate_host(url)

    class PublicRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, response, code, message, response_headers, new_url):
            validate_host(new_url)
            return super().redirect_request(request, response, code, message, response_headers, new_url)

    request_headers = {"User-Agent": "SignalResearch/1.0"}
    request_headers.update(headers or {})
    request = urllib.request.Request(url, headers=request_headers)
    opener = urllib.request.build_opener(PublicRedirectHandler)
    with opener.open(request, timeout=timeout) as response:
        final = urllib.parse.urlsplit(response.geturl())
        final_host = (final.hostname or "").lower()
        if final.scheme != "https" or not any(
            final_host == host or final_host.endswith("." + host) for host in allowed_hosts
        ):
            raise ValueError("Redirect left the permitted host set")
        try:
            final_addresses = {entry[4][0] for entry in socket.getaddrinfo(final_host, 443, type=socket.SOCK_STREAM)}
        except OSError as exc:
            raise ValueError("Redirect host could not be resolved") from exc
        if not final_addresses or any(not ipaddress.ip_address(address).is_global for address in final_addresses):
            raise ValueError("Redirect host resolves to a non-public network address")
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("Response exceeds bounded size")
        return raw, response.headers.get("content-type", ""), response.geturl()


def parse_embed(payload, status_id):
    try:
        obj = json.loads(payload)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("X embed response was not valid JSON") from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("html"), str):
        raise ValueError("X embed response did not contain a post")
    parser = EmbedParser()
    parser.feed(obj["html"])
    text = " ".join(parser.text)
    marker = re.search(r"\s+[—–-]\s+", text)
    if marker:
        text = text[:marker.start()].strip()
    video = any(re.search(rf"/status/{re.escape(status_id)}/video/\d+", link) for link in parser.links)
    created_at = next((v for v in parser.times if v), None)
    if not created_at:
        date_match = re.search(
            r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},\s+\d{4}\b",
            " ".join(parser.text),
        )
        created_at = date_match.group(0) if date_match else None
    return {
        "text": text,
        "author": obj.get("author_name") if isinstance(obj.get("author_name"), str) else None,
        "authorUrl": obj.get("author_url") if isinstance(obj.get("author_url"), str) else None,
        "createdAt": created_at,
        "video": video,
        "links": parser.links,
    }


def parse_public_x_page(payload):
    text = payload.decode("utf-8", "replace")
    parser = PageParser()
    parser.feed(text)
    created = re.search(r'"created_at"\s*:\s*"([^"]+)"', text)
    duration = re.search(r'"duration_millis"\s*:\s*(\d+)', text)
    urls = []
    for match in VIDEO_URL.findall(html.unescape(text)):
        if match not in urls:
            urls.append(match)
    tracks = []
    caption_pattern = r"https://(?:video\.twimg\.com|x\.com)/[A-Za-z0-9_./?=&%-]+\.vtt(?:\?[A-Za-z0-9_=&%-]+)?"
    for match in re.findall(caption_pattern, html.unescape(text)):
        if match not in tracks:
            tracks.append(match)
    return {
        "text": parser.metadata.get("og:description") or parser.metadata.get("description"),
        "createdAt": created.group(1) if created else next(iter(parser.times), None),
        "durationMs": int(duration.group(1)) if duration else None,
        "videoUrls": urls,
        "captionUrls": tracks,
        "title": parser.metadata.get("og:title"),
    }


def parse_syndication_post(payload, expected_id, expected_handle):
    try:
        post = json.loads(payload)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Public X syndication response was not valid JSON") from exc
    if not isinstance(post, dict) or str(post.get("id_str")) != str(expected_id):
        raise ValueError("Public X syndication response did not match the requested post")
    user = post.get("user") if isinstance(post.get("user"), dict) else {}
    handle = user.get("screen_name")
    if not isinstance(handle, str) or handle.lower() != expected_handle.lower():
        raise ValueError("Public X syndication author did not match the registered source")
    media_rows = post.get("mediaDetails")
    media_rows = media_rows if isinstance(media_rows, list) else []
    videos = [row for row in media_rows if isinstance(row, dict) and row.get("type") == "video"]
    video_urls = []
    captions = []
    duration_ms = None
    for video in videos:
        info = video.get("video_info") if isinstance(video.get("video_info"), dict) else {}
        duration_ms = info.get("duration_millis", duration_ms)
        variants = info.get("variants") if isinstance(info.get("variants"), list) else []
        mp4 = [
            item for item in variants
            if isinstance(item, dict)
            and item.get("content_type") == "video/mp4"
            and isinstance(item.get("url"), str)
        ]
        mp4.sort(key=lambda item: int(item.get("bitrate", 0)))
        for item in mp4:
            if item["url"] not in video_urls:
                video_urls.append(item["url"])
        tracks = info.get("captions") if isinstance(info.get("captions"), list) else []
        for track in tracks:
            if isinstance(track, dict) and isinstance(track.get("url"), str):
                captions.append(track["url"])
    return {
        "text": post.get("text") if isinstance(post.get("text"), str) else "",
        "author": user.get("name") if isinstance(user.get("name"), str) else None,
        "authorUrl": "https://x.com/" + handle,
        "createdAt": post.get("created_at") if isinstance(post.get("created_at"), str) else None,
        "video": bool(videos),
        "durationMs": duration_ms,
        "videoUrls": video_urls,
        "captionUrls": captions,
    }


def parse_vtt(raw):
    content = raw.decode("utf-8-sig", "replace")
    cues = []

    def seconds(value):
        parts = value.replace(",", ".").split(":")
        return sum(float(part) * 60 ** i for i, part in enumerate(reversed(parts)))

    pattern = (
        r"(?m)^((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})\s+-->\s+"
        r"((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})[^\n]*\n([^\n]+(?:\n(?!\s*\n)[^\n]+)*)"
    )
    for start, end, text in re.findall(pattern, content):
        clean = re.sub(r"<[^>]+>", "", " ".join(text.split())).strip()
        if clean:
            cues.append({"start": seconds(start), "end": seconds(end), "text": clean})
    return cues


def parse_timestamp(value):
    if not value:
        raise ValueError("Original post timestamp was not available")
    try:
        stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            stamp = dt.datetime.strptime(value, "%B %d, %Y").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            stamp = dt.datetime.strptime(value, "%b %d, %Y").replace(tzinfo=dt.timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    return stamp.astimezone(dt.timezone.utc)


def transcribe_video(url):
    import imageio_ffmpeg

    audio_started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="signal-x-") as directory:
        media = pathlib.Path(directory) / "post.mp4"
        audio = pathlib.Path(directory) / "audio.f32"
        raw, _, _ = safe_https_get(
            url, {"video.twimg.com"}, limit=MAX_MEDIA_BYTES, timeout=30
        )
        media.write_bytes(raw)
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg, "-nostdin", "-v", "error", "-i", str(media),
                "-map", "0:a:0", "-ac", "1", "-ar", "16000",
                "-t", str(MAX_VIDEO_SECONDS), "-f", "f32le", str(audio),
            ],
            check=True,
            capture_output=True,
            timeout=90,
        )
        if not audio.stat().st_size:
            raise ValueError("Accessible video contains no audio stream")
        child = subprocess.run(
            [
                sys.executable, str(pathlib.Path(__file__).resolve()),
                "--transcribe-audio", str(audio), "--model", "base.en",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=180,
        )
        if time.monotonic() - audio_started > 240:
            raise TimeoutError("Local transcription exceeded its 240-second budget")
        return json.loads(child.stdout)


def transcribe_audio_file(path, model_name):
    import numpy as np
    from faster_whisper import WhisperModel

    samples = np.fromfile(path, dtype="<f4")
    if not samples.size:
        raise ValueError("Accessible video contains no audio stream")
    if model_name not in {"small.en", "base.en"}:
        raise ValueError("Unsupported local transcription model")
    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=1)
    output, _ = model.transcribe(
        samples,
        language="en",
        beam_size=3,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    segments = [
        {"start": round(part.start, 2), "end": round(part.end, 2), "text": part.text.strip()}
        for part in output if part.text.strip()
    ]
    if not segments:
        raise ValueError("Local transcription returned no speech segments")
    print(json.dumps(segments, ensure_ascii=False))


def canonical_x_profile(url, handle):
    parsed = urllib.parse.urlsplit(url)
    if (
        parsed.scheme != "https"
        or (parsed.hostname or "").lower() not in {"x.com", "www.x.com"}
        or parsed.username
        or parsed.password
        or not re.fullmatch(r"[A-Za-z0-9_]{1,15}", str(handle))
        or parsed.path.rstrip("/").lower() != ("/" + handle).lower()
    ):
        raise ValueError("X source requires a matching public profile URL and handle")
    return "https://x.com/" + handle


def registered_source(source):
    if not isinstance(source, dict) or source.get("platform") not in SUPPORTED_PLATFORMS:
        raise ValueError("Source registration has an unsupported platform")
    if not isinstance(source.get("id"), str) or not source["id"].strip():
        raise ValueError("Source registration requires a stable id")
    if not isinstance(source.get("display_name"), str) or not source["display_name"].strip():
        raise ValueError("Source registration requires a display name")
    if source["platform"] == "X":
        canonical_x_profile(source.get("profile_url", ""), source.get("handle", ""))
    return source


def status_from_embed(url, source, prior=None, force_pending=False):
    canonical, handle, status_id = canonical_x_status(url)
    if handle.lower() != source["handle"].lower():
        raise ValueError("Post author handle does not match registered source")
    embed_url = "https://publish.x.com/oembed?" + urllib.parse.urlencode(
        {"url": canonical, "omit_script": "true"}
    )
    raw, _, _ = safe_https_get(embed_url, {"publish.x.com"}, limit=256 * 1024)
    embedded = parse_embed(raw, status_id)
    if embedded.get("authorUrl"):
        canonical_x_profile(embedded["authorUrl"], source["handle"])
    if not embedded["text"] and not embedded["video"]:
        raise ValueError("Public X embed contained no post text or media")

    syndication = {}
    try:
        syndication_url = "https://cdn.syndication.twimg.com/tweet-result?" + urllib.parse.urlencode(
            {"id": status_id, "lang": "en", "token": "0"}
        )
        raw_post, _, _ = safe_https_get(
            syndication_url, {"cdn.syndication.twimg.com"}, limit=512 * 1024
        )
        syndication = parse_syndication_post(raw_post, status_id, source["handle"])
    except (OSError, ValueError, TimeoutError):
        syndication = {}

    page_data = {}
    try:
        page_raw, _, _ = safe_https_get(canonical, {"x.com"}, limit=MAX_PAGE_BYTES)
        page_data = parse_public_x_page(page_raw)
    except (OSError, ValueError, TimeoutError):
        if embedded["video"] and not syndication.get("videoUrls"):
            page_raw, _, _ = safe_https_get(
                canonical + "/video/1", {"x.com"}, limit=MAX_PAGE_BYTES
            )
            page_data = parse_public_x_page(page_raw)
    text = syndication.get("text") or embedded["text"]
    video_urls = syndication.get("videoUrls") or page_data.get("videoUrls") or []
    caption_urls = syndication.get("captionUrls") or page_data.get("captionUrls") or []
    video_detected = bool(
        embedded["video"] or syndication.get("video") or video_urls or page_data.get("durationMs")
    )
    if not page_data.get("text"):
        page_data["text"] = text
    page_data["videoUrls"] = video_urls
    page_data["captionUrls"] = caption_urls
    page_data["durationMs"] = syndication.get("durationMs") or page_data.get("durationMs")
    created = parse_timestamp(
        syndication.get("createdAt") or page_data.get("createdAt") or embedded.get("createdAt")
    )
    content_hash = hashlib.sha256(
        (text + "\n" + "\n".join(video_urls)).encode()
    ).hexdigest()
    status_key = "x-status:" + status_id
    known = prior or {}
    if (
        known.get("contentHash") == content_hash
        and known.get("complete") is True
        and not force_pending
    ):
        return None, {"status": "already_processed", "statusId": status_id}

    segments = [{"start": 0, "end": 0, "text": text}] if text else []
    transcript_status = "machine_transcript_unreviewed"
    complete = not video_detected
    transcript_error = None
    transcript_origin = "public X post text"
    captions = []
    for caption_url in caption_urls:
        try:
            raw_caption, _, _ = safe_https_get(
                caption_url, {"video.twimg.com", "x.com"}, limit=2 * 1024 * 1024
            )
            captions = parse_vtt(raw_caption)
            if captions:
                break
        except Exception as exc:
            transcript_error = "caption retrieval failed: " + type(exc).__name__
    if captions:
        segments.extend(captions)
        complete = True
        transcript_origin = "public X captions"
    elif video_detected and page_data.get("videoUrls"):
        duration_ms = page_data.get("durationMs")
        if duration_ms is not None and duration_ms > MAX_VIDEO_SECONDS * 1000:
            transcript_error = "video exceeds the 120-second local media limit"
        else:
            try:
                audio = transcribe_video(page_data["videoUrls"][0])
                segments.extend(audio)
                complete = True
                transcript_origin = "local faster-whisper base.en int8"
            except Exception as exc:
                transcript_error = type(exc).__name__ + ": " + str(exc)[:180]
    elif video_detected:
        transcript_error = transcript_error or "public video page exposed no accessible MP4 stream"

    if video_detected and not complete:
        transcript_status = "retrieval_pending_transcription"
    elif complete:
        transcript_status = "machine_transcript_unreviewed"

    prior_content = bool(known.get("contentHash") and known["contentHash"] != content_hash)
    row = {
        "source": source["display_name"],
        "sourceId": source["id"],
        "sourcePlatform": source["platform"],
        "registeredSource": True,
        "personality": source.get("config", {}).get("personality") if isinstance(source.get("config"), dict) else None,
        "handle": source["handle"],
        "platform": source["platform"],
        "guid": status_key,
        "postId": status_id,
        "sourceUrl": canonical,
        "publishedAt": created.isoformat(),
        "date": created.astimezone(ET_ZONE).date().isoformat(),
        "title": text[:160] or f"X post {status_id}",
        "text": text,
        "videoDetected": video_detected,
        "videoDurationMs": page_data.get("durationMs"),
        "videoUrl": (page_data.get("videoUrls") or [None])[0],
        "transcriptOrigin": transcript_origin,
        "contentHash": content_hash,
        "updatedSourceContent": prior_content,
        "model": transcript_origin,
        "transcribedAt": dt.datetime.now(dt.timezone.utc).isoformat() if complete else None,
        "status": transcript_status,
        "complete": complete,
        "nextOffset": 0,
        "segments": segments,
        "retrievalError": transcript_error,
    }
    return row, {
        "status": "post_retrieved" if complete else "post_retrieved_transcription_pending",
        "statusId": status_id,
        "videoDetected": video_detected,
        "captionCount": len(captions),
        "transcriptOrigin": transcript_origin,
        "transcriptError": transcript_error,
        "updatedSourceContent": prior_content,
    }


def safe_database_host(base):
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Signal database URL must use HTTPS")
    return parsed.hostname.lower()


def read_database_sources():
    base = os.environ.get("SIGNAL_SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SIGNAL_SUPABASE_SERVICE_ROLE_KEY", "")
    if not base.startswith("https://") or not key:
        raise RuntimeError("Signal database credentials missing for source discovery")
    url = base + "/rest/v1/signal_retrieval_sources?" + urllib.parse.urlencode(
        {"select": "id,display_name,platform,handle,profile_url,feed_url,enabled,config", "enabled": "eq.true"}
    )
    raw, _, _ = safe_https_get(
        url, {safe_database_host(base)}, limit=1024 * 1024,
        headers={"apikey": key, "Authorization": "Bearer " + key, "Accept": "application/json"},
    )
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("Source registry response must be a list")
    return [registered_source(source) for source in data[:MAX_SOURCES]]


def update_database_source_health(source, health):
    base = os.environ.get("SIGNAL_SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SIGNAL_SUPABASE_SERVICE_ROLE_KEY", "")
    if not base or not key:
        return
    host = safe_database_host(base)
    if not host:
        raise ValueError("Signal database hostname is invalid")
    status = health.get(source["id"], {})
    payload = {
        "last_successful_retrieval_at": status.get("lastSuccessfulRetrievalAt"),
        "last_failure": status.get("lastFailure"),
        "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    query = urllib.parse.urlencode({"id": "eq." + source["id"]})
    endpoint = base + "/rest/v1/signal_retrieval_sources?" + query
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode(),
        headers={
            "apikey": key,
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
        method="PATCH",
    )
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
        final = urllib.parse.urlsplit(response.geturl())
        if final.scheme != "https" or (final.hostname or "").lower() != host:
            raise ValueError("Source health update redirected outside the database host")


def discover_x_profile(source):
    url = canonical_x_profile(source["profile_url"], source["handle"])
    try:
        raw, _, _ = safe_https_get(url, {"x.com"}, limit=MAX_PAGE_BYTES)
        text = raw.decode("utf-8", "replace")
    except Exception as lightweight_error:
        if isinstance(lightweight_error, urllib.error.HTTPError) and 400 <= lightweight_error.code < 500:
            raise RuntimeError(
                f"public X profile request rejected (HTTP {lightweight_error.code}); "
                "browser fallback not attempted"
            ) from None
        try:
            return browser_discover_x_profile(source)
        except Exception as browser_error:
            raise RuntimeError(
                f"lightweight profile retrieval failed ({type(lightweight_error).__name__}); "
                f"browser fallback failed ({type(browser_error).__name__}: {browser_error})"
            ) from None
    pattern = re.compile(
        r"https://(?:www\.)?x\.com/" + re.escape(source["handle"]) + r"/status/(\d+)",
        re.I,
    )
    ids = list(dict.fromkeys(pattern.findall(html.unescape(text))))[:MAX_POSTS_PER_SOURCE]
    if not ids:
        return browser_discover_x_profile(source)
    return [f"https://x.com/{source['handle']}/status/{status_id}" for status_id in ids]


def browser_discover_x_profile(source):
    from playwright.sync_api import sync_playwright

    url = canonical_x_profile(source["profile_url"], source["handle"])
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            context = browser.new_context(accept_downloads=False)
            page = context.new_page()
            page.set_default_navigation_timeout(20_000)
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(2_000)
            links = page.locator("a[href*='/" + source["handle"] + "/status/']").evaluate_all(
                "(nodes) => nodes.map(node => node.href)"
            )
            urls = []
            for link in links:
                try:
                    canonical, handle, _ = canonical_x_status(link)
                except ValueError:
                    continue
                if handle.lower() == source["handle"].lower() and canonical not in urls:
                    urls.append(canonical)
            if not urls:
                raise RuntimeError("Public browser page exposed no status links")
            return urls[:MAX_POSTS_PER_SOURCE]
        finally:
            browser.close()


def safe_feed_url(source):
    value = source.get("feed_url")
    if not isinstance(value, str):
        raise ValueError("Source registration has no configured public feed URL")
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise ValueError("Configured feed URL must use HTTPS and no embedded credentials")
    allowed = {
        "YouTube": {"youtube.com", "www.youtube.com"},
        "Reddit": {"reddit.com", "www.reddit.com"},
        "Podcast": {"omny.fm", "omnycontent.com", "amperwave.net", "audacy.com"},
        "Website": {(parsed.hostname or "").lower()},
    }.get(source["platform"], set())
    if not any((parsed.hostname or "").lower() == host for host in allowed):
        raise ValueError("Configured feed host is not allowed for this platform")
    return value, allowed


def feed_items(source):
    url, allowed = safe_feed_url(source)
    raw, _, _ = safe_https_get(url, allowed, limit=MAX_PAGE_BYTES)
    root = ET.fromstring(raw)
    rows = []
    entries = root.findall(".//item")
    atom = root.tag.startswith("{http://www.w3.org/2005/Atom}")
    if atom:
        entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for item in entries[:MAX_POSTS_PER_SOURCE]:
        title_node = item.find("{http://www.w3.org/2005/Atom}title") if atom else item.find("title")
        title = ((title_node.text if title_node is not None else None) or item.findtext("title") or "").strip()
        link_node = item.find("{http://www.w3.org/2005/Atom}link") if atom else item.find("link")
        link = (link_node.get("href") if link_node is not None and link_node.get("href") else (
            item.findtext("{http://www.w3.org/2005/Atom}link") if atom else item.findtext("link")
        )) or url
        link = link.strip()
        body = (item.findtext("description") or item.findtext("{http://www.w3.org/2005/Atom}content") or item.findtext("{http://www.w3.org/2005/Atom}summary") or "").strip()
        published = item.findtext("pubDate") or item.findtext("{http://www.w3.org/2005/Atom}published") or item.findtext("{http://www.w3.org/2005/Atom}updated")
        if not title and not body:
            continue
        try:
            if atom and published:
                timestamp = dt.datetime.fromisoformat(published.replace("Z", "+00:00"))
            else:
                timestamp = email.utils.parsedate_to_datetime(published) if published else dt.datetime.now(dt.timezone.utc)
        except (TypeError, ValueError):
            continue
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=dt.timezone.utc)
        identifier = (item.findtext("guid") or item.findtext("{http://www.w3.org/2005/Atom}id") or link).strip()
        enclosure = item.find("enclosure")
        enclosure_url = enclosure.get("url") if enclosure is not None else None
        if source["platform"] == "Podcast":
            # Podcast audio remains with transcribe-podcasts.py and its bounded
            # checkpointed transcription path; feed descriptions are not transcripts.
            rows.append({
                "guid": "podcast:" + hashlib.sha256(identifier.encode()).hexdigest()[:24],
                "source": source["display_name"],
                "sourceId": source["id"],
                "sourcePlatform": source["platform"],
                "registeredSource": True,
                "platform": source["platform"],
                "sourceUrl": link,
                "publishedAt": timestamp.isoformat(),
                "date": timestamp.astimezone(ET_ZONE).date().isoformat(),
                "title": title[:160],
                "audioUrl": enclosure_url if enclosure_url and urllib.parse.urlsplit(enclosure_url).scheme == "https" else None,
                "transcriptOrigin": "public podcast feed metadata",
                "status": "audio_queued_for_existing_transcriber",
                "complete": False,
                "segments": [],
            })
            continue
        rows.append({
            "guid": source["platform"].lower() + ":" + hashlib.sha256(identifier.encode()).hexdigest()[:24],
            "source": source["display_name"],
            "sourceId": source["id"],
            "sourcePlatform": source["platform"],
            "registeredSource": True,
            "platform": source["platform"],
            "sourceUrl": link,
            "publishedAt": timestamp.isoformat(),
            "date": timestamp.astimezone(ET_ZONE).date().isoformat(),
            "title": title[:160],
            "text": body or title,
            "model": "public RSS content",
            "transcriptOrigin": "public RSS content",
            "transcribedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
            "status": "machine_transcript_unreviewed",
            "complete": True,
            "segments": [{"start": 0, "end": 0, "text": (title + ". " + body)[:12000]}],
        })
    return rows


def website_item(source):
    url, allowed = safe_feed_url(source)
    raw, _, final_url = safe_https_get(url, allowed, limit=MAX_PAGE_BYTES)
    parser = WebsiteTextParser()
    parser.feed(raw.decode("utf-8", "replace"))
    title = " ".join(parser.title).strip()
    content = " ".join(parser.text).strip()
    if not content:
        raise ValueError("Public website contained no extractable text")
    now = dt.datetime.now(dt.timezone.utc)
    content = content[:12000]
    return {
        "guid": "website:" + hashlib.sha256(final_url.encode()).hexdigest()[:24],
        "source": source["display_name"],
        "sourceId": source["id"],
        "sourcePlatform": source["platform"],
        "registeredSource": True,
        "platform": source["platform"],
        "sourceUrl": final_url,
        "publishedAt": now.isoformat(),
        "date": now.astimezone(ET_ZONE).date().isoformat(),
        "title": title[:160] or final_url,
        "text": content,
        "model": "public website text",
        "transcriptOrigin": "public website text",
        "transcribedAt": now.isoformat(),
        "status": "machine_transcript_unreviewed",
        "complete": True,
        "segments": [{"start": 0, "end": 0, "text": content}],
    }


def discord_items(source):
    config = source.get("config")
    channel_id = config.get("channel_id") if isinstance(config, dict) else None
    token = os.environ.get("SIGNAL_DISCORD_BOT_TOKEN", "")
    if not token or not isinstance(config, dict) or config.get("authorized") is not True:
        raise RuntimeError("Discord source is not configured with explicit channel authorization")
    if not isinstance(channel_id, str) or not re.fullmatch(r"\d{17,20}", channel_id):
        raise ValueError("Discord registration requires a numeric authorized channel id")
    endpoint = f"https://discord.com/api/v10/channels/{channel_id}/messages?limit=20"
    raw, _, _ = safe_https_get(
        endpoint, {"discord.com"}, limit=1024 * 1024,
        headers={"Authorization": "Bot " + token, "Accept": "application/json"},
    )
    messages = json.loads(raw)
    if not isinstance(messages, list):
        raise ValueError("Discord channel returned an invalid message collection")
    rows = []
    for message in messages[:MAX_POSTS_PER_SOURCE]:
        if not isinstance(message, dict) or not isinstance(message.get("id"), str):
            continue
        text = str(message.get("content") or "").strip()
        if not text:
            continue
        timestamp = dt.datetime.fromisoformat(message["timestamp"].replace("Z", "+00:00"))
        rows.append({
            "guid": "discord:" + message["id"],
            "source": source["display_name"],
            "sourceId": source["id"],
            "sourcePlatform": source["platform"],
            "registeredSource": True,
            "platform": source["platform"],
            "sourceUrl": f"https://discord.com/channels/{config.get('guild_id', '@me')}/{channel_id}/{message['id']}",
            "publishedAt": timestamp.isoformat(),
            "date": timestamp.astimezone(ET_ZONE).date().isoformat(),
            "title": text[:160],
            "text": text,
            "model": "authorized Discord channel text",
            "transcriptOrigin": "authorized Discord channel text",
            "transcribedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
            "status": "machine_transcript_unreviewed",
            "complete": True,
            "segments": [{"start": 0, "end": 0, "text": text[:12000]}],
        })
    return rows


def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def transcript_path(row):
    key = row.get("postId") or row["guid"]
    return TRANSCRIPTS / (hashlib.sha256(key.encode()).hexdigest()[:24] + ".json")


def persist_row(row, inventory):
    old = inventory.setdefault("episodes", {}).get(row["guid"], {})
    inventory["episodes"][row["guid"]] = {**old, **row}
    path = transcript_path(row)
    prior = load_json(path, {})
    if prior.get("complete") is True and row.get("complete") is not True and prior.get("contentHash") == row.get("contentHash"):
        return False
    save_json(path, row)
    return True


def retry_record(queue, key, reason, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    previous = queue.get(key, {})
    attempts = min(int(previous.get("attempts", 0)) + 1, 8)
    minutes = min(15 * (2 ** (attempts - 1)), 24 * 60)
    item = {
        "attempts": attempts,
        "lastAttempt": now.isoformat(),
        "retryAfter": (now + dt.timedelta(minutes=minutes)).isoformat(),
        "reason": str(reason)[:240],
        "status": "retry_pending",
    }
    queue[key] = item
    return item


def source_attempt(source, inventory, queue, health, explicit_url=None, force_pending=False):
    source_id = source["id"]
    now = dt.datetime.now(dt.timezone.utc)
    key = source_id if explicit_url is None else explicit_url
    prior_queue = queue.get(key, {})
    if prior_queue.get("retryAfter") and prior_queue["retryAfter"] > now.isoformat():
        return {"source": source_id, "status": "retry_backoff", "retryAfter": prior_queue["retryAfter"]}
    try:
        if source["platform"] == "X":
            urls = [explicit_url] if explicit_url else discover_x_profile(source)
            output = []
            for url in urls[:MAX_POSTS_PER_SOURCE]:
                _, _, status_id = canonical_x_status(url)
                guid = "x-status:" + status_id
                known = inventory.get("episodes", {}).get(guid, {})
                pending = queue.get(guid, {})
                if not force_pending and pending.get("retryAfter") and pending["retryAfter"] > now.isoformat():
                    output.append({
                        "source": source_id, "status": "transcription_retry_backoff",
                        "statusId": status_id, "retryAfter": pending["retryAfter"],
                    })
                    continue
                row, result = status_from_embed(
                    url, source, known, force_pending=force_pending
                )
                if row:
                    persist_row(row, inventory)
                    if row["complete"]:
                        queue.pop(guid, None)
                    else:
                        retry_record(
                            queue, guid,
                            row.get("retrievalError") or "Accessible video still requires transcription",
                            now,
                        )
                    result["persisted"] = True
                    result["source"] = source_id
                    output.append(result)
                else:
                    output.append({**result, "source": source_id})
            health[source_id] = {
                "status": "ok",
                "platform": source["platform"],
                "checkedAt": now.isoformat(),
                "lastSuccessfulRetrievalAt": now.isoformat(),
                "retrieved": sum(r.get("status") in ("post_retrieved", "post_retrieved_transcription_pending") for r in output),
            }
            queue.pop(key, None)
            return {"source": source_id, "status": "ok", "posts": output}
        if source["platform"] in {"YouTube", "Reddit", "Podcast", "Website", "Discord"}:
            if source["platform"] == "Discord":
                rows = discord_items(source)
            elif source["platform"] == "Website":
                rows = [website_item(source)]
            else:
                rows = feed_items(source)
            count = 0
            for row in rows:
                if not inventory.get("episodes", {}).get(row["guid"]):
                    persist_row(row, inventory)
                    count += 1
            health[source_id] = {
                "status": "ok", "platform": source["platform"], "checkedAt": now.isoformat(),
                "lastSuccessfulRetrievalAt": now.isoformat(), "retrieved": count,
            }
            queue.pop(key, None)
            return {"source": source_id, "status": "ok", "retrieved": count}
        raise ValueError("No retrieval adapter is available for this platform")
    except Exception as exc:
        failure = retry_record(queue, key, type(exc).__name__ + ": " + str(exc), now)
        health[source_id] = {
            "status": "unavailable",
            "platform": source["platform"],
            "checkedAt": now.isoformat(),
            "lastSuccessfulRetrievalAt": health.get(source_id, {}).get("lastSuccessfulRetrievalAt"),
            "lastFailure": failure["reason"],
            "retryAfter": failure["retryAfter"],
        }
        return {"source": source_id, "status": "unavailable", "reason": failure["reason"], "retryAfter": failure["retryAfter"]}


def registered_source_attempt(source, inventory, queue, health, retry_pending=False):
    """Recover known public post URLs independently of profile discovery."""
    if source["platform"] != "X":
        return source_attempt(source, inventory, queue, health)
    source_id = source["id"]
    # Discovery and post retrieval have distinct failure/backoff state.
    discovery = None if retry_pending else source_attempt(source, inventory, queue, health)
    discovery_health = dict(health.get(source_id, {}))
    pending_urls = []
    config = source.get("config") or {}
    for url in config.get("seed_post_urls", []):
        try:
            canonical, handle, status_id = canonical_x_status(url)
            if handle.lower() == source["handle"].lower() and not inventory.get("episodes", {}).get("x-status:" + status_id, {}).get("complete"):
                pending_urls.append(canonical)
        except (TypeError, ValueError):
            continue
    for row in list(inventory.get("episodes", {}).values()):
        if row.get("sourceId") == source_id and not row.get("complete") and row.get("sourceUrl"):
            pending_urls.append(row["sourceUrl"])
    recovered = []
    for url in list(dict.fromkeys(pending_urls))[:MAX_POSTS_PER_SOURCE]:
        recovered.append(source_attempt(source, inventory, queue, health, url, force_pending=retry_pending))
    # A successful known link must not present blocked profile discovery as healthy.
    if discovery_health.get("status") == "unavailable":
        post_health = health.get(source_id, {})
        health[source_id] = discovery_health
        if post_health.get("lastSuccessfulRetrievalAt"):
            health[source_id]["lastSuccessfulRetrievalAt"] = post_health["lastSuccessfulRetrievalAt"]
    return {"source": source_id, "status": (discovery or {}).get("status", "retry_pending"),
            "discovery": discovery, "knownPosts": recovered}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--discover", action="store_true")
    parser.add_argument("--retry-pending", action="store_true")
    parser.add_argument("--transcribe-audio")
    parser.add_argument("--model", default="small.en")
    parser.add_argument("--url")
    parser.add_argument("--source-name")
    parser.add_argument("--handle")
    parser.add_argument("--profile-url")
    args = parser.parse_args()
    if args.transcribe_audio:
        transcribe_audio_file(args.transcribe_audio, args.model)
        return
    if not args.discover and not args.retry_pending and not args.url:
        parser.error("Use --discover, --retry-pending, or provide a public status URL with --url")

    inventory = load_json(INVENTORY, {"episodes": {}, "sources": {}, "lastAttempt": {}})
    queue = load_json(QUEUE, {})
    health = load_json(HEALTH, {})
    if args.url:
        canonical, handle, _ = canonical_x_status(args.url)
        name = args.source_name or handle
        source = registered_source({
            "id": name, "display_name": name, "platform": "X",
            "handle": args.handle or handle,
            "profile_url": args.profile_url or f"https://x.com/{args.handle or handle}",
            "config": {"personality": name},
        })
        if handle.lower() != source["handle"].lower():
            raise ValueError("Post handle differs from the configured source")
        results = [source_attempt(source, inventory, queue, health, canonical)]
    else:
        sources = read_database_sources()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda source: registered_source_attempt(
                    source, inventory, queue, health, retry_pending=args.retry_pending
                ),
                sources[:MAX_SOURCES],
            ))
        for source in sources[:MAX_SOURCES]:
            update_database_source_health(source, health)
    save_json(INVENTORY, inventory)
    save_json(QUEUE, queue)
    save_json(HEALTH, health)
    print(json.dumps(results, ensure_ascii=False))
    if any(row.get("status") == "unavailable" for row in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
