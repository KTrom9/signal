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
