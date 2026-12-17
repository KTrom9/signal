import datetime as dt
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "social", Path(__file__).with_name("social-retrieval.py")
)
social = importlib.util.module_from_spec(spec)
spec.loader.exec_module(social)


class SocialRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.source = {
            "id": "person:lucy",
            "display_name": "Lucy Burdge",
            "platform": "X",
            "handle": "LucilleBurdge",
            "profile_url": "https://x.com/LucilleBurdge",
            "config": {"personality": "Lucy Burdge"},
        }

    def test_known_post_recovery_does_not_depend_on_profile_discovery(self):
        url = "https://x.com/LucilleBurdge/status/2133233218803351898"
        self.source["config"]["seed_post_urls"] = [url]
        health = {}
        calls = []
        def attempt(source, inventory, queue, health, explicit_url=None, force_pending=False):
            calls.append((explicit_url, force_pending))
            if explicit_url is None:
                health[source["id"]] = {"status": "unavailable", "lastFailure": "HTTP 403"}
                return {"status": "unavailable"}
            health[source["id"]] = {"status": "ok", "lastSuccessfulRetrievalAt": "2026-12-16"}
            return {"status": "ok"}
        with patch.object(social, "source_attempt", side_effect=attempt):
            result = social.registered_source_attempt(self.source, {"episodes": {}}, {}, health)
            self.assertEqual(calls, [(None, False), (url, False)])
            self.assertEqual(result["status"], "unavailable")
            self.assertEqual(health[self.source["id"]]["lastFailure"], "HTTP 403")
            calls.clear()
            social.registered_source_attempt(self.source, {"episodes": {}}, {}, health, retry_pending=True)
            self.assertEqual(calls, [(url, True)])

    def test_canonical_public_status_and_rejects_untrusted_urls(self):
        self.assertEqual(
            social.canonical_x_status(
                "https://x.com/LucilleBurdge/status/2133233218803351898/video/1"
            ),
            ("https://x.com/LucilleBurdge/status/2133233218803351898",
             "LucilleBurdge", "2133233218803351898"),
        )
        for value in (
            "http://x.com/LucilleBurdge/status/123",
            "https://x.com.evil.example/LucilleBurdge/status/123",
            "https://user@x.com/LucilleBurdge/status/123",
            "https://x.com/LucilleBurdge/status/123?url=https://evil.example",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                social.canonical_x_status(value)

    def test_embed_text_author_timestamp_and_video_route(self):
        embed = {
            "author_name": "Lucy Burdge",
            "author_url": "https://x.com/LucilleBurdge",
            "html": (
                '<blockquote><p>Wednesday Bets! #DKPartner '
                '<a href="https://t.co/example">video</a></p>— Lucy Burdge '
                '<a href="https://x.com/LucilleBurdge/status/42/video/1">Dec 16, 2026</a>'
                "</blockquote>"
            ),
        }
        result = social.parse_embed(json.dumps(embed).encode(), "42")
        self.assertEqual(result["text"], "Wednesday Bets! #DKPartner video")
        self.assertEqual(result["author"], "Lucy Burdge")
        self.assertTrue(result["video"])
        self.assertEqual(result["createdAt"], "Dec 16, 2026")

    def test_public_page_extracts_video_and_timestamp_without_media_download(self):
        page = (
            b'<meta property="og:description" content="Wednesday Bets!">'
            b'"created_at":"2026-12-16T16:10:07.000Z"'
            b'"duration_millis":33666'
            b'"url":"https://video.twimg.com/amplify_video/id/vid/avc1/320x568/a.mp4?tag=29"'
        )
        result = social.parse_public_x_page(page)
        self.assertEqual(result["text"], "Wednesday Bets!")
        self.assertEqual(result["createdAt"], "2026-12-16T16:10:07.000Z")
        self.assertEqual(result["durationMs"], 33666)
        self.assertEqual(len(result["videoUrls"]), 1)

    def test_syndication_provides_exact_time_identity_video_and_lowest_bitrate(self):
        body = {
            "id_str": "42",
            "created_at": "2026-12-16T16:10:07.000Z",
            "text": "Wednesday Bets!",
            "user": {"screen_name": "LucilleBurdge", "name": "Lucy Burdge"},
            "mediaDetails": [{
                "type": "video",
                "video_info": {
                    "duration_millis": 33666,
                    "variants": [
                        {"content_type": "video/mp4", "bitrate": 2176000, "url": "https://video.twimg.com/high.mp4"},
                        {"content_type": "video/mp4", "bitrate": 632000, "url": "https://video.twimg.com/low.mp4"},
                        {"content_type": "application/x-mpegURL", "url": "https://video.twimg.com/playlist.m3u8"},
                    ],
                    "captions": [],
                },
            }],
        }
        result = social.parse_syndication_post(
            json.dumps(body).encode(), "42", "LucilleBurdge"
        )
        self.assertEqual(result["createdAt"], "2026-12-16T16:10:07.000Z")
        self.assertEqual(result["durationMs"], 33666)
        self.assertTrue(result["video"])
        self.assertEqual(result["videoUrls"], [
            "https://video.twimg.com/low.mp4", "https://video.twimg.com/high.mp4"
        ])
        with self.assertRaises(ValueError):
            social.parse_syndication_post(json.dumps(body).encode(), "43", "LucilleBurdge")

    def test_source_registration_requires_matching_public_handle(self):
        with self.assertRaises(ValueError):
            social.registered_source({**self.source, "profile_url": "https://example.com/LucilleBurdge"})
        with self.assertRaises(ValueError):
            social.registered_source({**self.source, "handle": "other_handle"})
        self.assertIs(social.registered_source(self.source), self.source)

    def test_explicit_profile_access_denial_does_not_trigger_browser_fallback(self):
        error = social.urllib.error.HTTPError(
            "https://x.com/LucilleBurdge", 403, "Forbidden", {}, None
        )
        with patch.object(social, "safe_https_get", side_effect=error), patch.object(
            social, "browser_discover_x_profile"
        ) as browser:
            with self.assertRaisesRegex(RuntimeError, "HTTP 403.*browser fallback not attempted"):
                social.discover_x_profile(self.source)
        browser.assert_not_called()

    def test_retry_uses_bounded_exponential_backoff(self):
        now = dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc)
        queue = {}
        first = social.retry_record(queue, "source", "network", now)
        second = social.retry_record(queue, "source", "network", now)
        self.assertEqual(dt.datetime.fromisoformat(first["retryAfter"]), now + dt.timedelta(minutes=15))
        self.assertEqual(dt.datetime.fromisoformat(second["retryAfter"]), now + dt.timedelta(minutes=30))
        queue["source"]["attempts"] = 8
        last = social.retry_record(queue, "source", "network", now)
        self.assertEqual(dt.datetime.fromisoformat(last["retryAfter"]), now + dt.timedelta(hours=24))

    def test_public_feed_requires_platform_host_and_https(self):
        with self.assertRaises(ValueError):
            social.safe_feed_url({"platform": "Reddit", "feed_url": "https://evil.example/r/test.rss"})
        with self.assertRaises(ValueError):
            social.safe_feed_url({"platform": "YouTube", "feed_url": "http://youtube.com/feed"})

    def test_atom_feed_extracts_youtube_post(self):
        body = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
          <entry><id>yt:video:abc</id><title>Wednesday picks</title>
          <link rel="alternate" href="https://www.youtube.com/watch?v=abc"/>
          <published>2026-12-16T18:00:00+00:00</published>
          <summary>Official selection text.</summary></entry></feed>"""

        def fake_get(*args, **kwargs):
            return body, "application/atom+xml", "https://www.youtube.com/feeds/videos.xml"

        source = {
            "id": "channel:test",
            "display_name": "Test Channel",
            "platform": "YouTube",
            "feed_url": "https://www.youtube.com/feeds/videos.xml",
        }
        with patch.object(social, "safe_https_get", side_effect=fake_get):
            rows = social.feed_items(source)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], "Official selection text.")
        self.assertEqual(rows[0]["sourceUrl"], "https://www.youtube.com/watch?v=abc")
        self.assertTrue(rows[0]["complete"])

    def test_public_website_extracts_text_without_script_or_navigation(self):
        body = (
            b"<html><head><title>Selections</title><script>hidden selection</script></head>"
            b"<body><nav>ignore menu</nav><main>Official pick: Team A -2.5.</main></body></html>"
        )

        def fake_get(*args, **kwargs):
            return body, "text/html", "https://example.org/picks"

        source = {
            "id": "site:test",
            "display_name": "Test Site",
            "platform": "Website",
            "feed_url": "https://example.org/picks",
        }
        with patch.object(social, "safe_https_get", side_effect=fake_get):
            row = social.website_item(source)
        self.assertEqual(row["title"], "Selections")
        self.assertEqual(row["text"], "Official pick: Team A -2.5.")

    def test_duplicate_status_is_skipped_when_content_is_unchanged(self):
        embed_body = json.dumps({
            "author_name": "Lucy Burdge",
            "author_url": "https://x.com/LucilleBurdge",
            "html": (
                '<blockquote><p>Wednesday Bets!</p>— Lucy Burdge '
                '<a href="https://x.com/LucilleBurdge/status/123">December 16, 2026</a>'
                "</blockquote>"
            ),
        }).encode()
        syndication_body = json.dumps({
            "id_str": "123",
            "created_at": "2026-12-16T16:10:07Z",
            "text": "Wednesday Bets!",
            "user": {"screen_name": "LucilleBurdge", "name": "Lucy Burdge"},
            "mediaDetails": [],
        }).encode()
        calls = []

        def fake_get(url, allowed, **kwargs):
            calls.append(url)
            if "publish.x.com" in url:
                return embed_body, "application/json", url
            if "syndication.twimg.com" in url:
                return syndication_body, "application/json", url
            return b"", "text/html", url

        with patch.object(social, "safe_https_get", side_effect=fake_get):
            first, report = social.status_from_embed("https://x.com/LucilleBurdge/status/123", self.source)
            self.assertEqual(report["status"], "post_retrieved")
            second, report = social.status_from_embed("https://x.com/LucilleBurdge/status/123", self.source, first)
        self.assertIsNone(second)
        self.assertEqual(report["status"], "already_processed")
        self.assertEqual(len(calls), 6)

    def test_video_retrieval_remains_incomplete_without_transcript(self):
        embed_body = json.dumps({
            "author_name": "Lucy Burdge",
            "author_url": "https://x.com/LucilleBurdge",
            "html": (
                '<blockquote><p>Wednesday Bets!</p>— Lucy Burdge '
                '<a href="https://x.com/LucilleBurdge/status/123/video/1">December 16, 2026</a>'
                "</blockquote>"
            ),
        }).encode()
        page_body = (
            b'"created_at":"2026-12-16T16:10:07.000Z"'
            b'"duration_millis":33666'
            b'"url":"https://video.twimg.com/amplify_video/id/vid/a.mp4?tag=29"'
        )

        def fake_get(url, allowed, **kwargs):
            return (embed_body, "application/json", url) if "publish.x.com" in url else (page_body, "text/html", url)

        with patch.object(social, "safe_https_get", side_effect=fake_get):
            with patch.object(social, "transcribe_video", side_effect=RuntimeError("model unavailable")):
                row, result = social.status_from_embed("https://x.com/LucilleBurdge/status/123", self.source)
        self.assertTrue(row["videoDetected"])
        self.assertFalse(row["complete"])
        self.assertEqual(row["status"], "retrieval_pending_transcription")
        self.assertEqual(result["status"], "post_retrieved_transcription_pending")

    def test_audio_transcriber_uses_a_supported_explicit_local_model(self):
        source = Path(social.__file__).read_text()
        self.assertIn('"--model", "base.en"', source)
        self.assertIn('if model_name not in {"small.en", "base.en"}', source)


if __name__ == "__main__":
    unittest.main()
