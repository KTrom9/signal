"""Bounded YouTube discovery and public caption retrieval."""

import datetime as dt
import hashlib
import http.cookiejar
import contextvars
import time
import functools
import html
import json
import re
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

from zoneinfo import ZoneInfo

HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
}

UTC = dt.timezone.utc
EASTERN = ZoneInfo("America/Detroit")


def validate_url(url):
    u = urllib.parse.urlparse(url)
    if (
        u.scheme != "https"
        or u.hostname not in HOSTS
        or u.username
        or u.password
        or u.port
    ):
        raise ValueError("Invalid YouTube URL")


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req, fp, code, msg, headers, newurl
    ):
        validate_url(newurl)
        return super().redirect_request(
            req, fp, code, msg, headers, newurl
        )


_session = contextvars.ContextVar("youtube_session", default=None)


def public_session(fn):
    """Keep the watch page and anonymous cookies local to one video attempt."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        opener = urllib.request.build_opener(
            SafeRedirect(), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        token = _session.set((opener, {}))
        try:
            return fn(*args, **kwargs)
        finally:
            _session.reset(token)
    return run


def fetch(url, limit=8_000_000):
    session = _session.get()
    if session and url in session[1]:
        return session[1][url]
    raw = _fetch(url, limit)
    if session and "/watch?" in url:
        session[1][url] = raw
    return raw


def _fetch(url, limit):
    validate_url(url)
    opener = _session.get()[0] if _session.get() else urllib.request.build_opener(SafeRedirect())
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    with opener.open(request, timeout=8) as response:
        validate_url(response.geturl())
        raw = response.read(limit + 1)

    if len(raw) > limit:
        raise ValueError("YouTube response too large")

    return raw



def embedded_json(page, name):
    patterns = [
        r'(?:var\s+)?' + re.escape(name) + r'\s*=\s*',
        r'window\[\s*["\']' + re.escape(name)
        + r'["\']\s*\]\s*=\s*',
    ]

    for pattern in patterns:
        for match in re.finditer(pattern, page):
            try:
                value = json.JSONDecoder().raw_decode(
                    page[match.end():].lstrip()
                )[0]
                if isinstance(value, dict):
                    return value
            except ValueError:
                continue

    return {}


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


class RestrictedVideo(ValueError):
    pass


def access_restriction(player):
    """Only explicit player evidence can exclude a video. Login challenges are transient."""
    status = player.get("playabilityStatus") or {}
    if status.get("status") not in ("LOGIN_REQUIRED","UNPLAYABLE","ERROR"):
        return None
    reason = str(status.get("reason","")).lower()
    if "members-only" in reason or "join this channel to get access" in reason:
        return "members_only"
    if "private video" in reason or "this video is private" in reason:
        return "private"
    if "removed by the uploader" in reason or "deleted by the uploader" in reason:
        return "deleted"
    return None


def video_metadata(video_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Invalid video ID")

    url = "https://www.youtube.com/watch?v=" + video_id
    page = fetch(url).decode("utf-8", "replace")
    player = embedded_json(page, "ytInitialPlayerResponse")

    restriction = access_restriction(player)
    if restriction:
        raise RestrictedVideo(restriction)
    details = player.get("videoDetails", {})
    metadata = player.get("microformat", {}).get(
        "playerMicroformatRenderer", {}
    )

    if details.get("videoId") != video_id:
        status = player.get("playabilityStatus", {}).get("status")
        if status == "LOGIN_REQUIRED":
            raise ValueError("Player login required")
        if not player:
            raise ValueError("Missing player data")
        if details.get("videoId"):
            raise ValueError("Video ID mismatch")
        raise ValueError("Video metadata unavailable")

    return url, player, details, metadata



def playlist_ids(page, playlist_id):
    data = embedded_json(page, "ytInitialData")
    ids = []

    def add(video_id):
        if (
            isinstance(video_id, str)
            and re.fullmatch(
                r"[A-Za-z0-9_-]{11}", video_id
            )
            and video_id not in ids
        ):
            ids.append(video_id)

    # Standard and newer playlist renderer formats.
    for node in walk(data):
        for key in (
            "playlistVideoRenderer",
            "playlistPanelVideoRenderer",
            "playlistVideoListRenderer",
        ):
            item = node.get(key)
            if not isinstance(item, dict):
                continue

            add(item.get("videoId"))

            for child in walk(item):
                endpoint = child.get("watchEndpoint", {})
                if (
                    isinstance(endpoint, dict)
                    and endpoint.get("playlistId")
                    == playlist_id
                ):
                    add(endpoint.get("videoId"))

        endpoint = node.get("watchEndpoint", {})
        if (
            isinstance(endpoint, dict)
            and endpoint.get("playlistId") == playlist_id
        ):
            add(endpoint.get("videoId"))

    # Public links explicitly belonging to this playlist.
    if not ids:
        clean = html.unescape(page)
        clean = clean.replace(r"\u0026", "&")
        clean = clean.replace(r"\u003d", "=")

        for match in re.findall(
            r'/watch\?[^"\'<>\s\\]+', clean
        ):
            query = urllib.parse.parse_qs(
                urllib.parse.urlparse(match).query
            )
            if query.get("list", [""])[0] == playlist_id:
                add(query.get("v", [""])[0])

    return ids


def discover(source, url, now, floor, config):
    validate_url(url)

    playlist_id = urllib.parse.parse_qs(
        urllib.parse.urlparse(url).query
    ).get("list", [""])[0]

    if not re.fullmatch(
        r"[A-Za-z0-9_-]{10,100}", playlist_id
    ):
        raise ValueError("Invalid playlist ID")

    ids = []
    errors = []

    # Method 1: public playlist page.
    try:
        page = fetch(url).decode("utf-8", "replace")
        ids = playlist_ids(page, playlist_id)
        print(
            "YouTube playlist discovery:",
            source, "videos", len(ids), flush=True
        )
    except Exception as exc:
        errors.append("playlist page: " + diagnostic(exc))

    # The public feed carries timestamps even when the watch page is sparse.
    dated = {}
    notes = {}
    try:
        root = ET.fromstring(fetch("https://www.youtube.com/feeds/videos.xml?" +
                                   urllib.parse.urlencode({"playlist_id": playlist_id})))
        ns = {"a":"http://www.w3.org/2005/Atom","yt":"http://www.youtube.com/xml/schemas/2015"}
        for entry in root.findall("a:entry", ns):
            vid = entry.findtext("yt:videoId", "", ns)
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
                continue
            if vid not in ids:
                ids.append(vid)
            try:
                date = dt.datetime.fromisoformat(entry.findtext("a:published", "", ns).replace("Z","+00:00"))
            except ValueError:
                continue
            if date.tzinfo and date <= now:
                dated[vid] = (date, entry.findtext("a:title", "", ns))
                notes[vid] = entry.findtext(".//{http://search.yahoo.com/mrss/}description", "")[:12000]
    except Exception as exc:
        errors.append("Atom feed: " + diagnostic(exc))

    if not ids:
        message = (
            "YouTube playlist contents unavailable: "
            + source + "; " + "; ".join(errors)
        )
        print(message, flush=True)
        raise ValueError(message)

    rows = []

    # Bounded retrieval per scheduled execution.
    metadata_count = 0
    missing = [vid for vid in ids if vid not in dated]
    # Rotate through long playlists instead of polling the same first page.
    offset = (int(now.timestamp()) // 900 * 12) % max(1, len(missing))
    batch = (missing[offset:] + missing[:offset])[:12]
    for video_id in list(dated) + batch:
        try:
            if video_id in dated:
                stamp, title = dated[video_id]
                details = {"title":title}
                video_url = "https://www.youtube.com/watch?v=" + video_id
            else:
                video_url, _, details, metadata = video_metadata(video_id)
                published = metadata.get("publishDate") or metadata.get("uploadDate")
                if not published:
                    continue
                stamp = dt.datetime.fromisoformat(published.replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=EASTERN)
            metadata_count += 1
            day = stamp.astimezone(EASTERN).date().isoformat()

            if day < floor or stamp > now:
                continue

            guid = "youtube:" + video_id
            key = hashlib.sha256(
                guid.encode()
            ).hexdigest()[:24]

            rows.append({
                "id": key,
                "guid": guid,
                "source": source,
                "sourceUrl": video_url,
                "title": details.get("title") or video_id,
                "publishedAt": stamp.isoformat(),
                "date": day,
                "audioUrl": "",
                "eligible": True,
                "priority": 0,
                "publisherOnly": True,
                "registeredSource": True,
                "sourcePlatform": "YouTube",
                "registeredHosts": config.get(
                    "personalities", []
                ),
                "registeredSpeakerAliases": config.get(
                    "speaker_aliases", {}
                ),
                "youtubeVideoId": video_id,
                "_publicDescription": notes.get(video_id, ""),
                "transcriptLinks": [{
                    "url": video_url,
                    "type": "youtube/captions"
                }]
            })

        except Exception as exc:
            print(
                "YouTube metadata unavailable:",
                video_id, diagnostic(exc),
                flush=True
            )

    if config.get("caption_trial"):
        recent = sorted(rows, key=lambda x:x["publishedAt"], reverse=True)
        sample = [row["youtubeVideoId"] for row in recent[:3]]
        # Undated IDs may prove accessibility, but must never be published.
        if not sample and not metadata_count:
            sample = ids[:3]
        tested = 0
        for vid in sample:
            tested += 1
            result = transcript({"youtubeVideoId":vid})
            if result and any(re.search(r"[A-Za-z]{2,}",seg.get("text","")) for seg in result[1]):
                config["_trial"] = {"tested":tested,"usable":True}
                break
        else:
            config["_trial"] = {"tested":tested,"usable":False}
            if tested:
                raise ValueError("No usable transcript or captions for %d sampled videos" % tested)

    if not metadata_count:
        raise ValueError(
            "Playlist videos found but publication metadata unavailable"
        )

    print(
        "YouTube discovery complete:",
        source,
        "video IDs", len(ids),
        "eligible episodes", len(rows),
        flush=True
    )

    return rows



def parse_captions(raw):
    segments = []

    def add(start, duration, text):
        text = html.unescape(text).strip()
        if text and start >= 0 and duration >= 0:
            segments.append({
                "start": start,
                "end": start + duration,
                "text": text
            })

    # YouTube JSON3 captions.
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            for event in data.get("events", []):
                if "tStartMs" not in event:
                    continue
                text = "".join(
                    part.get("utf8", "")
                    for part in event.get("segs", [])
                )
                add(
                    event["tStartMs"] / 1000,
                    event.get("dDurationMs", 0) / 1000,
                    text
                )
        if segments:
            return segments
    except (ValueError, TypeError, AttributeError):
        pass

    # Standard XML and timed-text XML.
    try:
        root = ET.fromstring(raw)
        for node in root.iter():
            if node.tag == "text":
                add(
                    float(node.get("start", "0")),
                    float(node.get("dur", "0")),
                    "".join(node.itertext())
                )
            elif node.tag == "p" and node.get("t"):
                add(
                    float(node.get("t", "0")) / 1000,
                    float(node.get("d", "0")) / 1000,
                    "".join(node.itertext())
                )
        if segments:
            return segments
    except (ET.ParseError, ValueError):
        pass

    # WebVTT captions.
    def seconds(value):
        return sum(
            float(part) * 60 ** i
            for i, part in enumerate(
                reversed(value.split(":"))
            )
        )

    text = raw.decode("utf-8-sig", "replace")

    pattern = (
        r"(?m)^((?:\d+:)?\d{2}:\d{2}\.\d{3})"
        r"\s+-->\s+"
        r"((?:\d+:)?\d{2}:\d{2}\.\d{3})"
        r"[^\n]*\n"
        r"([^\n]+(?:\n(?!\s*\n)[^\n]+)*)"
    )

    for match in re.finditer(pattern, text):
        start = seconds(match[1])
        end = seconds(match[2])
        body = re.sub(r"<[^>]+>", "", match[3])
        add(start, end - start, body)

    return segments


def caption_transcript(row):
    video_id = row["youtubeVideoId"]
    url, player, _, _ = video_metadata(video_id)

    tracks = []

    # Find caption tracks in the public player metadata.
    for node in walk(player):
        candidates = node.get("captionTracks", [])
        if not isinstance(candidates, list):
            continue
        for track in candidates:
            if (
                isinstance(track, dict)
                and track.get("baseUrl")
                and track.get(
                    "languageCode", ""
                ).startswith("en")
                and track not in tracks
            ):
                tracks.append(track)

    tracks.sort(key=lambda t: t.get("kind") == "asr")

    print(
        "YouTube transcript tracks:",
        video_id,
        "English tracks", len(tracks),
        flush=True
    )

    errors = []

    for track in tracks:
        try:
            caption_url = track["baseUrl"]
            validate_url(caption_url)

            # Parse the format supplied by the publisher.
            raw = fetch(caption_url)

            if not raw.strip():
                errors.append("Caption response was empty")
                continue

            segments = parse_captions(raw)

            if segments:
                print(
                    "YouTube transcript retrieved:",
                    video_id,
                    "segments", len(segments),
                    flush=True
                )
                return url, segments

            errors.append(
                "Caption response contained no valid cues"
            )

        except Exception as exc:
            errors.append(
                diagnostic(exc)
            )

    if not tracks:
        errors.append(
            "Public player metadata exposes no English tracks"
        )

    row["publisherAttemptErrors"] = [{
        "host": "youtube.com",
        "reason": "; ".join(errors)[:500]
    }]

    print(
        "YouTube transcript unavailable:",
        video_id,
        "; ".join(errors)[:500],
        flush=True
    )

    return None


def client_config(page):
    # Read the public web-client configuration.
    config = {}

    for match in re.finditer(
        r"ytcfg\.set\(\s*", page
    ):
        try:
            value = json.JSONDecoder().raw_decode(
                page[match.end():]
            )[0]

            if isinstance(value, dict):
                config.update(value)

        except ValueError:
            continue

    return config


def public_player(video_id):
    page = fetch("https://www.youtube.com/watch?v=" + video_id).decode("utf-8", "replace")
    config = client_config(page)
    context = config.get("INNERTUBE_CONTEXT")
    if not isinstance(context, dict):
        raise ValueError("No public client context")
    url = "https://www.youtube.com/youtubei/v1/player"
    if config.get("INNERTUBE_API_KEY"):
        url += "?" + urllib.parse.urlencode({"key":config["INNERTUBE_API_KEY"]})
    request = urllib.request.Request(url, data=json.dumps({
        "context":context, "videoId":video_id}).encode(),
        headers={"Content-Type":"application/json","User-Agent":"Mozilla/5.0",
                 "Origin":"https://www.youtube.com"})
    with _session.get()[0].open(request, timeout=8) as response:
        validate_url(response.geturl())
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("Player unavailable")
    player = json.loads(raw)
    if player.get("playabilityStatus",{}).get("status") == "LOGIN_REQUIRED":
        raise ValueError("Player login required")
    if player.get("videoDetails",{}).get("videoId") != video_id:
        raise ValueError("Video ID mismatch")
    return player


def transcript_panel(video_id):
    """Retrieve the public YouTube transcript panel."""

    if not re.fullmatch(
        r"[A-Za-z0-9_-]{11}", video_id
    ):
        raise ValueError("Invalid video ID")

    url = (
        "https://www.youtube.com/watch?v="
        + video_id
    )

    page = fetch(url).decode("utf-8", "replace")
    data = embedded_json(page, "ytInitialData")

    # Use the transcript endpoint advertised by YouTube
    # for this specific public video.
    params = None

    for node in walk(data):
        endpoint = node.get("getTranscriptEndpoint")

        if (
            isinstance(endpoint, dict)
            and endpoint.get("params")
        ):
            params = endpoint["params"]
            break

    if not params:
        raise ValueError(
            "Public page exposes no transcript endpoint"
        )

    config = client_config(page)
    context = config.get("INNERTUBE_CONTEXT")

    if not isinstance(context, dict):
        raise ValueError(
            "Public transcript client context unavailable"
        )

    api_url = (
        "https://www.youtube.com"
        "/youtubei/v1/get_transcript"
    )

    key = config.get("INNERTUBE_API_KEY")

    if key:
        api_url += "?" + urllib.parse.urlencode({
            "key": key
        })

    validate_url(api_url)

    payload = json.dumps({
        "context": context,
        "params": params
    }).encode("utf-8")

    request = urllib.request.Request(
        api_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
            "Origin": "https://www.youtube.com",
            "Referer": url
        },
        method="POST"
    )

    for header, field in (("X-YouTube-Client-Name", "INNERTUBE_CONTEXT_CLIENT_NAME"),
                          ("X-YouTube-Client-Version", "INNERTUBE_CONTEXT_CLIENT_VERSION"),
                          ("X-Goog-Visitor-Id", "VISITOR_DATA")):
        if config.get(field):
            request.add_header(header, str(config[field]))
    opener = _session.get()[0] if _session.get() else urllib.request.build_opener(SafeRedirect())

    with opener.open(
        request, timeout=8
    ) as response:
        validate_url(response.geturl())
        raw = response.read(8_000_001)

    if len(raw) > 8_000_000:
        raise ValueError(
            "Transcript response too large"
        )

    result = json.loads(raw)

    segments = []
    seen = set()

    for node in walk(result):
        item = node.get("transcriptSegmentRenderer") or node.get("transcriptSegmentViewModel")

        if not isinstance(item, dict):
            continue

        snippet = item.get("snippet", {})

        text = snippet.get("simpleText") or snippet.get("content", "")

        if not text:
            text = "".join(
                run.get("text", "")
                for run in snippet.get("runs", [])
            )

        text = html.unescape(text).strip()

        if not text:
            continue

        try:
            start = float(item["startMs"]) / 1000
            end = float(item["endMs"]) / 1000
        except (KeyError, ValueError, TypeError):
            continue

        if start < 0 or end < start:
            continue

        identity = (start, end, text)

        if identity in seen:
            continue

        seen.add(identity)

        segments.append({
            "start": start,
            "end": end,
            "text": text
        })

    segments.sort(key=lambda x: x["start"])

    if not segments:
        raise ValueError(
            "Transcript panel returned no usable segments"
        )

    print(
        "YouTube transcript panel retrieved:",
        video_id,
        "segments", len(segments),
        flush=True
    )

    return url, segments


def diagnostic(exc):
    """Return only fixed categories, never exception text, headers, cookies or URLs."""
    if isinstance(exc, urllib.error.HTTPError):
        status = "HTTP " + str(exc.code)
        try:
            error = json.loads(exc.read(4096)).get("error", {})
            if error.get("status") in {"INVALID_ARGUMENT", "FAILED_PRECONDITION",
                    "PERMISSION_DENIED", "UNAUTHENTICATED", "RESOURCE_EXHAUSTED",
                    "NOT_FOUND", "UNAVAILABLE", "INTERNAL"}:
                status += " " + error["status"]
            message = str(error.get("message", "")).lower()
            for token in ("invalid api key", "invalid argument", "login required",
                          "precondition check failed", "quota", "invalid json"):
                if token in message:
                    status += " " + token
                    break
        except Exception:
            pass
        return status
    if isinstance(exc, ValueError) and str(exc) in {
        "Video metadata unavailable", "Invalid YouTube URL", "Video ID mismatch",
        "Public page exposes no transcript endpoint", "No valid English cues",
        "Public transcript client context unavailable", "No public audio format",
        "Player login required", "Player unavailable", "Missing player data",
        "No public client context", "Invalid video ID", "Media redirect refused"}:
        return str(exc)
    return type(exc).__name__


def library_transcript(video_id):
    """A separate client with bounded waits and no shared watch-page cache."""
    import math
    import requests
    from youtube_transcript_api import YouTubeTranscriptApi

    class CaptionSession(requests.Session):
        def send(self, request, **kwargs):
            validate_url(request.url)
            kwargs["timeout"] = (6, 15)
            return super().send(request, **kwargs)

    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Invalid video ID")
    with CaptionSession() as session:
        result = YouTubeTranscriptApi(http_client=session).fetch(
            video_id, languages=["en", "en-US", "en-GB"])
        if result.video_id != video_id:
            raise ValueError("Video ID mismatch")
        cues = []
        for cue in result:
            start, end = cue.start, cue.start + cue.duration
            if (math.isfinite(start) and math.isfinite(end) and
                    0 <= start < end and cue.text.strip()):
                cues.append(dict(start=start, end=end, text=cue.text.strip()))
        if not cues:
            raise ValueError("No valid English cues")
        return "https://www.youtube.com/watch?v=" + video_id, sorted(cues, key=lambda c:c["start"])


@public_session
def audio_url(video_id):
    """Only direct public audio. Never store signed URLs or follow media redirects."""
    # Audio has its own session and player request even after a caption failure.
    # Never use a failed transcript page as evidence about stream availability.
    try:
        _, player, _, _ = video_metadata(video_id)
    except ValueError as exc:
        if str(exc) not in ("Missing player data", "Video metadata unavailable"):
            raise
        player = public_player(video_id)
    if player.get("playabilityStatus", {}).get("status") != "OK":
        raise ValueError("Player unavailable")
    for fmt in player.get("streamingData", {}).get("adaptiveFormats", []):
        url = fmt.get("url", "")
        u = urllib.parse.urlsplit(url)
        if (fmt.get("mimeType", "").startswith("audio/") and u.scheme == "https"
                and re.fullmatch(r"[a-z0-9.-]+[.]googlevideo[.]com", u.hostname or "")
                and not u.username and not u.password and not u.port and u.path == "/videoplayback"):
            return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Media redirect refused")


def public_audio(video_id, destination=None):
    url = audio_url(video_id)
    if not url:
        return False
    headers = {"User-Agent": "Mozilla/5.0"}
    if destination is None:
        headers["Range"] = "bytes=0-511"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=8) as response:
        if response.headers.get_content_maintype() != "audio":
            return False
        chunk = response.read(512)
        if len(chunk) < 512:
            return False
        if destination is not None:
            with destination.open("wb") as out:
                deadline = time.monotonic() + 40
                while chunk:
                    if time.monotonic() > deadline or out.tell() + len(chunk) > 256*1024*1024:
                        raise ValueError("Media exceeds temporary download budget")
                    out.write(chunk)
                    chunk = response.read(256 * 1024)
        return True


@public_session
def transcript(row):
    """Return timestamped publisher cues or independently verify an audio source."""
    video_id = row["youtubeVideoId"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Invalid video ID")
    errors = {}
    row.pop("publisherAttemptErrors", None)
    row.pop("youtubeDiagnostics", None)
    for route, reader, arg in (("library", library_transcript, video_id),
                               ("panel", transcript_panel, video_id),
                               ("tracks", caption_transcript, row)):
        try:
            result = reader(arg)
            if result and result[1]:
                row["youtubeRoute"] = route
                row.pop("publisherAttemptErrors", None)
                print("YouTube cues", video_id, route, len(result[1]), flush=True)
                return result
            errors[route] = "No valid English cues"
        except RestrictedVideo as exc:
            row["youtubeRestriction"] = exc.args[0]
            row["youtubeDiagnostics"] = {"access":exc.args[0]}
            return None
        except Exception as exc:
            errors[route] = diagnostic(exc)
            if route=="library" and errors[route] in ("RequestBlocked","IpBlocked"):
                # The entire client was challenged. Do not hammer related endpoints.
                row["youtubeDiagnostics"] = errors
                row["publisherAttemptErrors"] = [{"host":"youtube.com","reason":errors[route]}]
                return None
    for kind in ("", "&kind=asr"):
        route = "asr" if kind else "timedtext"
        try:
            raw = fetch("https://www.youtube.com/api/timedtext?lang=en&fmt=json3&v=" + video_id + kind)
            segments = parse_captions(raw) if raw.strip() else []
            if segments:
                row["youtubeRoute"] = route
                row.pop("publisherAttemptErrors", None)
                return "https://www.youtube.com/watch?v=" + video_id, segments
            errors[route] = "No cues" if raw.strip() else "Empty"
        except Exception as exc:
            errors[route] = diagnostic(exc)
    if not row.get("audioUrl") and row.get("id"):
        try:
            row["youtubeAudioReady"] = public_audio(video_id)
            if not row["youtubeAudioReady"]:
                errors["audio"] = "No verified stream"
        except Exception as exc:
            row["youtubeAudioReady"] = False
            errors["audio"] = diagnostic(exc)
    row["youtubeDiagnostics"] = errors
    row["publisherAttemptErrors"] = [{"host":"youtube.com", "reason":json.dumps(errors)}]
    print("YouTube retrieval", video_id, json.dumps(errors), flush=True)
    return None
