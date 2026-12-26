"""Bounded YouTube discovery and public caption retrieval."""

import datetime as dt
import hashlib
import html
import json
import re
import urllib.parse
import urllib.request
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


def fetch(url, limit=8_000_000):
    validate_url(url)
    opener = urllib.request.build_opener(SafeRedirect())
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
    match = re.search(
        r'(?:var\s+)?' + re.escape(name) + r'\s*=\s*',
        page
    )
    if not match:
        return {}

    try:
        return json.JSONDecoder().raw_decode(
            page[match.end():].lstrip()
        )[0]
    except ValueError:
        return {}


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def video_metadata(video_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Invalid video ID")

    url = "https://www.youtube.com/watch?v=" + video_id
    page = fetch(url).decode("utf-8", "replace")
    player = embedded_json(page, "ytInitialPlayerResponse")

    details = player.get("videoDetails", {})
    metadata = player.get("microformat", {}).get(
        "playerMicroformatRenderer", {}
    )

    if details.get("videoId") != video_id:
        raise ValueError("Video metadata unavailable")

    return url, player, details, metadata


def discover(source, url, now, floor, config):
    validate_url(url)
    page = fetch(url).decode("utf-8", "replace")
    data = embedded_json(page, "ytInitialData")

    ids = []

    for node in walk(data):
        item = node.get("playlistVideoRenderer")
        if not isinstance(item, dict):
            continue

        video_id = item.get("videoId", "")

        if (
            re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id)
            and video_id not in ids
        ):
            ids.append(video_id)

    if not ids:
        raise ValueError("Playlist videos unavailable")

    rows = []

    # Bounded retrieval per scheduled execution.
    for video_id in ids[:12]:
        try:
            video_url, player, details, metadata = (
                video_metadata(video_id)
            )

            published = (
                metadata.get("publishDate")
                or metadata.get("uploadDate")
            )

            if not published:
                continue

            stamp = dt.datetime.fromisoformat(
                published.replace("Z", "+00:00")
            )

            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=EASTERN)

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
                "transcriptLinks": [{
                    "url": video_url,
                    "type": "youtube/captions"
                }]
            })

        except Exception as exc:
            print(
                "YouTube metadata unavailable:",
                video_id, str(exc)[:160],
                flush=True
            )

    return rows


def transcript(row):
    url, player, _, _ = video_metadata(
        row["youtubeVideoId"]
    )

    tracks = player.get("captions", {}).get(
        "playerCaptionsTracklistRenderer", {}
    ).get("captionTracks", [])

    tracks = [
        t for t in tracks
        if t.get("languageCode", "").startswith("en")
        and t.get("baseUrl")
    ]

    tracks.sort(key=lambda t: t.get("kind") == "asr")

    for track in tracks:
        try:
            caption_url = track["baseUrl"]
            validate_url(caption_url)

            raw = fetch(caption_url)
            root = ET.fromstring(raw)
            segments = []

            for node in root.iter("text"):
                start = float(node.get("start", "0"))
                duration = float(node.get("dur", "0"))
                text = html.unescape(
                    "".join(node.itertext())
                ).strip()

                if text:
                    segments.append({
                        "start": start,
                        "end": start + duration,
                        "text": text
                    })

            if segments:
                return url, segments

        except Exception as exc:
            print(
                "YouTube caption retrieval:",
                str(exc)[:160],
                flush=True
            )

    row["publisherAttemptErrors"] = [{
        "host": "youtube.com",
        "reason": "No accessible English caption track"
    }]

    return None
