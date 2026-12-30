"""Signal source resolution using known publisher feeds."""

import urllib.parse

NETWORKS = {
    "vsin": {
        "name": "VSiN",
        "channel": "https://www.youtube.com/@VSiNLive",
        "aliases": [
            "vsin",
            "vsinlive",
            "@vsinlive",
        ],
        "feeds": [
            {
                "id": "feed:vsin-daily-morning-bets",
                "display_name": "VSiN Daily Morning Bets",
                "platform": "Podcast",
                "feed_url":
                    "https://feeds.simplecast.com/8yj4Zsok",
                "config": {
                    "network": "VSiN",
                    "personalities": ["Dustin Swedelson"],
                    "youtube_url":
                        "https://www.youtube.com/@VSiNLive",
                },
            },
            {
                "id": "feed:vsin-best-bets",
                "display_name": "VSiN Best Bets",
                "platform": "Podcast",
                "feed_url":
                    "https://feeds.simplecast.com/iXBZFZCf",
                "config": {
                    "network": "VSiN",
                    "personalities": [],
                    "youtube_url":
                        "https://www.youtube.com/@VSiNLive",
                },
            },
        ],
    },
}

def normalize_source(source):
    value = str(source).strip()

    if "://" in value:
        u = urllib.parse.urlparse(value)

        if (
            u.scheme != "https"
            or u.hostname not in (
                "youtube.com",
                "www.youtube.com",
                "m.youtube.com",
            )
            or u.username
            or u.password
            or u.port
        ):
            raise ValueError("Invalid YouTube URL")

        value = u.path.strip("/").split("/")[0]

    return value.lower().lstrip("@").strip()

def resolve_source(source):
    key = normalize_source(source)

    for network in NETWORKS.values():
        aliases = [
            a.lower().lstrip("@")
            for a in network["aliases"]
        ]

        if key in aliases:
            return {
                "name": network["name"],
                "channel": network["channel"],
                "feeds": network["feeds"],
                "resolution": "known_publisher",
            }

    return {
        "resolution": "unresolved",
        "source": source,
        "feeds": [],
        "error": "Automatic publisher discovery required",
    }


# Bounded publisher discovery. No paid APIs.
import hashlib
import html
import re
import urllib.request

FEED_HOSTS = {
    "feeds.simplecast.com",
    "www.podserve.fm",
    "feeds.megaphone.fm",
    "rss.art19.com",
    "feeds.buzzsprout.com",
    "feeds.libsyn.com",
    "anchor.fm",
    "www.omnycontent.com",
}

YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
}

_known_resolve_source = resolve_source


class ChannelRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code,
                         msg, headers, newurl):
        u = urllib.parse.urlparse(newurl)
        if (
            u.scheme != "https"
            or u.hostname not in YOUTUBE_HOSTS
            or u.username or u.password or u.port
        ):
            raise ValueError("Unsafe channel redirect")
        return super().redirect_request(
            req, fp, code, msg, headers, newurl
        )


def channel_url(source):
    value = str(source).strip()

    if value.startswith("@"):
        value = "https://www.youtube.com/" + value

    u = urllib.parse.urlparse(value)

    if (
        u.scheme != "https"
        or u.hostname not in YOUTUBE_HOSTS
        or u.username or u.password or u.port
    ):
        raise ValueError("Enter an official YouTube channel URL")

    parts = u.path.strip("/").split("/")

    if re.fullmatch(r"@[A-Za-z0-9_.-]+", parts[0]):
        path = parts[0]
    elif (
        len(parts) >= 2
        and parts[0] in ("channel", "c", "user")
        and re.fullmatch(r"[A-Za-z0-9_.-]+", parts[1])
    ):
        path = "/".join(parts[:2])
    else:
        raise ValueError("Channel URL required, not a video")

    return "https://www.youtube.com/" + path



def discover_directory_feeds(name):
    """Find an exact podcast title using the free Apple directory."""
    import json
    import unicodedata

    def normalized(value):
        value = unicodedata.normalize(
            "NFKC", str(value)
        ).casefold()
        return " ".join(re.findall(r"[a-z0-9]+", value))

    target = normalized(name)

    if not target or target in (
        "youtube", "playlist", "podcast", "videos"
    ):
        return []

    query = urllib.parse.urlencode({
        "term": name,
        "media": "podcast",
        "entity": "podcast",
        "country": "US",
        "limit": 25,
    })

    request = urllib.request.Request(
        "https://itunes.apple.com/search?" + query,
        headers={
            "User-Agent": "SignalResearch/1.0",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(
            request, timeout=8
        ) as response:
            raw = response.read(1_000_001)

        if len(raw) > 1_000_000:
            return []

        results = json.loads(raw).get("results", [])
    except Exception as exc:
        print("Directory discovery unavailable:", str(exc)[:160])
        return []

    feeds = set()

    for result in results:
        title = (
            result.get("collectionName")
            or result.get("trackName")
            or ""
        )

        if normalized(title) != target:
            continue

        url = result.get("feedUrl") or ""

        try:
            u = urllib.parse.urlparse(url)

            if (
                u.scheme == "https"
                and u.hostname in FEED_HOSTS
                and not u.username
                and not u.password
                and not u.port
                and u.path.strip("/")
            ):
                feeds.add(
                    urllib.parse.urlunparse(
                        u._replace(fragment="")
                    )
                )
        except ValueError:
            continue

    return sorted(feeds) if len(feeds) == 1 else []


def discover_linked_feeds(page):
    page = html.unescape(page)
    page = page.replace(r"\u0026", "&")
    page = page.replace(r"\u002F", "/")
    page = page.replace(r"\/", "/")

    feeds = set()

    for raw in re.findall(
        r'https://[^\s"<>\\]+', page
    ):
        try:
            u = urllib.parse.urlparse(raw)

            if (
                u.hostname == "www.youtube.com"
                and u.path == "/redirect"
            ):
                raw = urllib.parse.parse_qs(
                    u.query
                ).get("q", [""])[0]
                u = urllib.parse.urlparse(raw)

            if (
                u.scheme == "https"
                and u.hostname in FEED_HOSTS
                and not u.username
                and not u.password
                and not u.port
                and u.path.strip("/")
            ):
                feeds.add(
                    urllib.parse.urlunparse(
                        u._replace(fragment="")
                    )
                )
        except ValueError:
            continue

    return sorted(feeds)[:3]


def playlist_rss_fallbacks(name, page):
    # Discover corresponding publisher feeds without requiring
    # the user to supply a second URL.
    urls = list(dict.fromkeys(
        discover_directory_feeds(name)
        + discover_linked_feeds(page)
    ))[:2]

    print(
        "Playlist RSS fallback candidates:",
        name,
        urls,
        flush=True
    )

    return urls


def resolve_source(source):
    u = urllib.parse.urlparse(str(source).strip())
    if u.scheme == "https" and u.hostname in FEED_HOSTS and not (u.username or u.password or u.port):
        url = urllib.parse.urlunparse(u._replace(fragment=""))
        key = hashlib.sha256(url.encode()).hexdigest()[:20]
        return {"name": url, "feeds": [{"id": "feed:onboard-"+key, "display_name": url, "platform": "Podcast", "feed_url": url, "config": {}}], "resolution": "linked_publisher"}
    playlist = u.hostname in YOUTUBE_HOSTS and u.path == "/playlist"
    if playlist:
        if u.scheme != "https" or u.username or u.password or u.port:
            raise ValueError("Invalid show URL")
        pid = urllib.parse.parse_qs(u.query).get("list", [""])[0]
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,100}", pid):
            raise ValueError("Invalid show ID")
        channel = "https://www.youtube.com/playlist?list=" + pid
        known = {"resolution": "unresolved"}
    else:
        known = _known_resolve_source(source)

    if known["resolution"] != "unresolved":
        return known

    if not u.scheme and not str(source).strip().startswith("@") and "/" not in str(source):
        feeds = discover_directory_feeds(str(source).strip())
        if len(feeds) != 1:
            raise ValueError("No unique podcast title match. Enter the official RSS URL.")
        return resolve_source(feeds[0])
    if not playlist:
        channel = channel_url(source)

    opener = urllib.request.build_opener(
        ChannelRedirect()
    )

    req = urllib.request.Request(
        channel if playlist else channel + "/about",
        headers={
            "User-Agent": "SignalResearch/1.0",
            "Accept": "text/html",
        },
    )

    with opener.open(req, timeout=8) as response:
        raw = response.read(4_000_001)

    if len(raw) > 4_000_000:
        raise ValueError("Channel response too large")

    page = raw.decode("utf-8", errors="replace")
    match = re.search(
        r"<title>(.*?)</title>",
        page,
        flags=re.S,
    )

    name = (
        html.unescape(match.group(1))
        .replace(" - YouTube", "").strip()
        if match else channel.rsplit("/", 1)[-1]
    )


    if playlist:
        urls = playlist_rss_fallbacks(name, page)

        key = hashlib.sha256(
            channel.encode()
        ).hexdigest()[:20]

        return {
            "name": name,
            "channel": channel,
            "resolution": "youtube_playlist",
            "feeds": [{
                "id": "feed:youtube-" + key,
                "display_name": name,
                "platform": "Podcast",
                "feed_url": channel,
                "config": {
                    "retrieval_type": "youtube_playlist",
                    "youtube_url": channel,
                    "personalities": [],
                    **({"rss_fallback_urls": urls} if urls else {})
                }
            }]
        }

    urls = discover_linked_feeds(page)
    resolution = "linked_publisher"

    if not urls:
        print("Discovering podcast directory:", name, flush=True)
        urls = discover_directory_feeds(name)
        resolution = "directory_publisher"

    if not urls:
        ids = set(re.findall(r'"externalId"\s*:\s*"(UC[A-Za-z0-9_-]{22})"',page))
        if len(ids)==1:
            uploads="UU"+next(iter(ids))[2:]
            url="https://www.youtube.com/playlist?list="+uploads
            return {"name":name,"channel":channel,"resolution":"youtube_playlist",
                    "feeds":[{"id":"feed:youtube-"+hashlib.sha256(url.encode()).hexdigest()[:20],
                    "display_name":name,"platform":"Podcast","feed_url":url,
                    "config":{"retrieval_type":"youtube_playlist","youtube_url":channel,"personalities":[]}}]}
        return {
            "resolution": "unresolved",
            "source": source,
            "feeds": [],
            "error": "No unique supported RSS feed found for: " + name,
        }

    print("Source discovery resolved:", name, urls, flush=True)

    feeds = []

    for url in urls:
        key = hashlib.sha256(
            url.encode()
        ).hexdigest()[:20]

        feeds.append({
            "id": "feed:onboard-" + key,
            "display_name": name + " " + key[:6],
            "platform": "Podcast",
            "feed_url": url,
            "config": {
                "network": name,
                "personalities": [],
                "youtube_url": channel,
            },
        })

    return {
        "name": name,
        "channel": channel,
        "feeds": feeds,
        "resolution": resolution,
    }
