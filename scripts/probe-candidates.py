"""Read-only candidate qualification; no database, odds, audio transcription or publishing."""
import datetime as dt
import email.utils
import html
import importlib.util
import json
import pathlib
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

SOURCES = {
    "Eric Wright": ("Free NFL Bets", "https://feeds.redcircle.com/b8615bec-e6da-45b6-af4a-19f9aaa5bba7", ("redcircle.com",)),
    "Matt Watson": ("Bettor's Last Stand", "https://media.rss.com/bettors-last-stand/feed.xml", ("rss.com",)),
}
UTC = dt.timezone.utc
ZONE = ZoneInfo("America/Detroit")
LIMIT = 12 * 1024 * 1024

def allowed(url, domains):
    p = urllib.parse.urlsplit(url)
    host = p.hostname or ""
    return p.scheme == "https" and p.username is None and p.password is None and p.port in (None, 443) and any(host == d or host.endswith("." + d) for d in domains)

def fetch(url, domains):
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not allowed(newurl, domains):
                raise ValueError("Redirect outside publisher allowlist")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    if not allowed(url, domains):
        raise ValueError("URL outside publisher allowlist")
    req = urllib.request.Request(url, headers={"User-Agent": "SignalResearch/1.0 (public feed qualification)"})
    with urllib.request.build_opener(Redirect()).open(req, timeout=20) as resp:
        if not allowed(resp.geturl(), domains):
            raise ValueError("Unexpected final origin")
        raw = resp.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Response exceeds limit")
        return raw

class Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []
    def handle_data(self, data):
        self.parts.append(data)
    def handle_starttag(self, tag, attrs):
        if tag == "a" and dict(attrs).get("href"):
            self.links.append(dict(attrs)["href"])
        if tag in ("p", "br", "li", "div"):
            self.parts.append("\n")

def plain(value):
    p = Plain()
    p.feed(value or "")
    return "".join(p.parts)

def parse_feed(raw, now):
    root = ET.fromstring(raw)
    floor = now.astimezone(ZONE).date() - dt.timedelta(days=59)
    rows = {}
    for item in root.findall("./channel/item"):
        try:
            date = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
            if date.tzinfo is None:
                date = date.replace(tzinfo=UTC)
        except (ValueError, TypeError, OverflowError):
            continue
        if date > now or date.astimezone(ZONE).date() < floor:
            continue
        guid = (item.findtext("guid") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not guid and not link:
            continue
        enc = item.find("enclosure")
        links = [{"url": n.get("url", ""), "type": n.get("type", "")} for n in item if n.tag.rsplit("}",1)[-1] == "transcript"]
        desc=Plain();desc.feed(item.findtext("description") or "")
        rows[guid or link] = {"articleLinks": list(dict.fromkeys(desc.links))[:100], "id": guid or link, "published": date.isoformat(), "title": item.findtext("title") or "", "link": link, "description": plain(item.findtext("description")), "audio": enc.get("url","") if enc is not None else "", "transcripts": links}
    return root.findtext("./channel/title"), sorted(rows.values(), key=lambda x: x["published"], reverse=True)

def module(filename, name):
    spec = importlib.util.spec_from_file_location(name, pathlib.Path(__file__).with_name(filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def review_counts(text, extractor):
    # Description text is not a timed or attributed transcript. Counts are leads only.
    segments = [{"start":0, "text":line.strip()} for line in text.splitlines() if line.strip()]
    return len(extractor.declarations({"complete":True,"segments":segments}))

def probe(person, config, now, extractor, transcriber):
    show, url, domains = config
    report = {"person":person,"feed":url,"status":"unavailable","active":False,"publishedSelections":0}
    try:
        title, rows = parse_feed(fetch(url, domains), now)
        if not title or re.sub(r"[^a-z0-9]", "", show.lower()) != re.sub(r"[^a-z0-9]", "", title.lower()):
            raise ValueError("Publisher identity mismatch")
        report.update(status="accessible", episodes=len(rows), latest=rows[0]["published"] if rows else None,
                      descriptions=sum(bool(r["description"].strip()) for r in rows), audioLinks=sum(r["audio"].startswith("https://") for r in rows),
                      transcriptTags=sum(bool(r["transcripts"]) for r in rows), samples=[])
        # Only inspect the three most recent episodes; no audio requests.
        for r in rows[:3]:
            sample = {"title":r["title"],"published":r["published"],"sourceUrl":r["link"],"descriptionLeads":review_counts(r["description"], extractor), "transcriptStatus":"not advertised", "transcriptLeads":0}
            for link in r["transcripts"][:2]:
                u = link["url"]
                if not allowed(u, domains):
                    sample["transcriptStatus"] = "origin requires review"
                    continue
                try:
                    segments = transcriber.published_segments(fetch(u, domains))
                    if len(segments) < 3 or not all(s["end"] >= s["start"] >= 0 and s["text"].strip() for s in segments):
                        sample["transcriptStatus"] = "unsupported or incomplete"
                        continue
                    sample.update(transcriptStatus="parsed", transcriptSource=u, transcriptLeads=len(extractor.declarations({"complete":True,"segments":segments})))
                    break
                except Exception as exc:
                    sample["transcriptStatus"] = type(exc).__name__
            report["samples"].append(sample)
    except Exception as exc:
        report.update(error=type(exc).__name__+": "+str(exc)[:160])
    return report

def test():
    now = dt.datetime(2026,12,16,12,tzinfo=UTC)
    raw = b'''<rss xmlns:podcast="https://podcastindex.org/namespace/1.0"><channel><title>Test</title>
    <item><guid>a</guid><pubDate>Tue, 15 Dec 2026 12:00:00 GMT</pubDate><title>Test</title><description>&lt;p&gt;A recap&lt;/p&gt;</description><enclosure url="https://media.rss.com/a.mp3"/><podcast:transcript url="https://media.rss.com/a.vtt"/></item>
    <item><guid>a</guid><pubDate>Tue, 15 Dec 2026 12:00:00 GMT</pubDate></item>
    <item><guid>old</guid><pubDate>Sat, 17 Oct 2026 12:00:00 GMT</pubDate></item>
    <item><guid>future</guid><pubDate>Thu, 17 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>'''
    title, rows = parse_feed(raw,now)
    assert title=="Test" and len(rows)==1 and rows[0]["id"]=="a"
    assert allowed("https://media.rss.com/foo",("rss.com",))
    assert not allowed("https://rss.com.evil.test/foo",("rss.com",))
    assert not allowed("http://media.rss.com/foo",("rss.com",))
    assert not allowed("https://user@media.rss.com/foo",("rss.com",))
    assert "recap" in plain("<p>recap</p>")
    extractor = module("publish-transcript.py","publisher")
    assert review_counts("I went 3-2 last week. Down 4 units.",extractor)==0
    assert review_counts("I might take Detroit -3.",extractor)==0
    assert review_counts("My official bet is Detroit -3 at -110.",extractor)==1
    print("Candidate probe fixture tests passed")

if __name__=="__main__":
    if "--test" in sys.argv:
        test()
    else:
        extractor=module("publish-transcript.py","publisher")
        transcriber=module("transcribe-podcasts.py","transcriber")
        now=dt.datetime.now(UTC)
        for person, config in SOURCES.items():
            print("CANDIDATE_PROBE "+json.dumps(probe(person,config,now,extractor,transcriber),ensure_ascii=False),flush=True)
