"""Register verified sources using the existing Signal worker."""

import datetime as dt
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

MAX_FEED_BYTES = 5_000_000

ALLOWED_FEED_HOSTS = {
    "feeds.simplecast.com",
    "www.podserve.fm",
    "feeds.megaphone.fm",
    "rss.art19.com",
    "feeds.buzzsprout.com",
    "feeds.libsyn.com",
    "anchor.fm",
    "www.omnycontent.com",
}

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code,
                         msg, headers, newurl):
        validate_feed_url(newurl)
        return super().redirect_request(
            req, fp, code, msg, headers, newurl
        )

def validate_feed_url(url):
    parsed = urllib.parse.urlparse(url)

    if (
        parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_FEED_HOSTS
        or parsed.username
        or parsed.password
        or parsed.port
    ):
        raise ValueError("Unapproved publisher feed URL")

def validate_feed(feed):
    url = feed["feed_url"]
    validate_feed_url(url)

    opener = urllib.request.build_opener(SafeRedirect())

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SignalResearch/1.0"}
    )

    with opener.open(req, timeout=8) as response:
        validate_feed_url(response.geturl())
        raw = response.read(MAX_FEED_BYTES + 1)

    if len(raw) > MAX_FEED_BYTES:
        raise ValueError("RSS feed exceeds size limit")

    root = ET.fromstring(raw)
    channel = root.find("channel")

    if channel is None:
        raise ValueError("RSS channel missing")

    items = channel.findall("item")

    if not items:
        raise ValueError("RSS feed contains no episodes")

    if not any(
        item.find("enclosure") is not None
        and item.find("enclosure").get("url")
        for item in items
    ):
        raise ValueError("No podcast audio enclosures")

    return {
        **feed,
        "publisher_title": channel.findtext("title"),
        "available_episodes": len(items),
    }

def run(db, discovery, state):
    job = db.get_json(
        "rpc/signal_onboarding_claim",
        payload={}
    )

    if not job:
        return

    job_id = job["id"]
    claimed_at = job["updated_at"]

    stages = {
        key: {
            "status": "pending",
            "updated_at": None,
            "error": None,
        }
        for key in state.STAGES
    }

    def stage(key, status, error=None):
        stages[key] = {
            "status": status,
            "updated_at":
                dt.datetime.now(dt.timezone.utc).isoformat(),
            "error": error,
        }

    current = "official_channel"

    try:
        resolved = discovery.resolve_source(job["source"])

        if resolved.get("resolution") == "unresolved":
            raise ValueError(
                resolved.get("error", "Publisher discovery failed")
            )

        stage(current, "complete")

        current = "discovery_configured"

        if job.get("history_days") != 7:
            raise ValueError(
                "Only seven-day import is supported "
                "by the current worker"
            )

        verified = [
            feed
            if feed.get("config", {}).get(
                "retrieval_type"
            ) == "youtube_playlist"
            else validate_feed(feed)
            for feed in resolved["feeds"]
        ]

        if resolved.get("resolution") == "linked_publisher":
            for feed in verified:
                title = feed.get("publisher_title")
                if not title or not title.strip():
                    raise ValueError("Publisher title missing")
                feed["display_name"] = title.strip()[:200]

        resolved = {**resolved, "feeds": verified}

        stage(current, "complete")

        registered = db.get_json(
            "rpc/signal_onboarding_register",
            payload={
                "p_id": job_id,
                "p_claimed_at": claimed_at,
                "p_resolved": resolved,
                "p_stages": stages,
            }
        )

        if not registered:
            raise RuntimeError("Registration claim expired")

        print("Onboarding registered:", resolved["name"])

    except Exception as exc:
        error = str(exc)[:500]
        stage(current, "failed", error)

        db.get_json(
            "rpc/signal_onboarding_fail",
            payload={
                "p_id": job_id,
                "p_claimed_at": claimed_at,
                "p_error": error,
                "p_stages": stages,
            }
        )

        print("Onboarding requires attention:", error)
