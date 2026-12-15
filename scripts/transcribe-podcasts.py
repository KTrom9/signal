"""Private Signal cloud transcription. No odds requests; no paid inference."""
import argparse, datetime as dt, email.utils, hashlib, json, pathlib, re, tempfile
import urllib.request, urllib.parse, xml.etree.ElementTree as ET

FEED = "https://rss.amperwave.net/v2/feed/audacynetwork/kickoff-with-boomer-and-valenti"
ROOT = pathlib.Path(".signal-private/transcripts")
LIMIT = 40 * 1024 * 1024
UTC = dt.timezone.utc

def read_url(url, limit):
    if urllib.parse.urlparse(url).scheme != "https":
        raise ValueError("Only HTTPS publisher URLs allowed")
    req = urllib.request.Request(url, headers={"User-Agent":"SignalResearch/1.0"})
    with urllib.request.urlopen(req, timeout=35) as response:
        if urllib.parse.urlparse(response.geturl()).scheme != "https":
            raise ValueError("Insecure redirect")
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Publisher response exceeds limit")
        return data

def discover(now=None):
    now = now or dt.datetime.now(UTC)
    root = ET.fromstring(read_url(FEED, 5 * 1024 * 1024))
    rows = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        if not re.search(r"\b(?:NFL\s+)?Week\s+\d+\s+Picks\b", title, re.I):
            continue
        enclosure = item.find("enclosure")
        if enclosure is None:
            continue
        url = enclosure.get("url", "")
        if not url.startswith("https://"):
            continue
        try:
            published = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
            if published.tzinfo is None:
                published = published.replace(tzinfo=UTC)
        except (TypeError, ValueError):
            continue
        if not now - dt.timedelta(days=30) <= published <= now:
            continue
        guid = (item.findtext("guid") or url).strip()
        key = hashlib.sha256(guid.encode()).hexdigest()[:24]
        rows.append(dict(id=key, title=title, publishedAt=published.isoformat(),
                         source="Kickoff with Boomer and Valenti", sourceUrl=item.findtext("link") or FEED,
                         audioUrl=url, guid=guid))
    return sorted(rows, key=lambda row:row["publishedAt"], reverse=True)

def next_episode():
    return next((r for r in discover() if not (ROOT / (r["id"] + ".json")).exists()), None)

def transcribe(row):
    from faster_whisper import WhisperModel
    import subprocess
    import imageio_ffmpeg
    import numpy as np
    with tempfile.TemporaryDirectory() as tmp:
        audio = pathlib.Path(tmp) / "episode.audio"
        audio.write_bytes(read_url(row["audioUrl"], LIMIT))
        # Decode independently of PyAV's changing av.open API. Limit the decoded duration.
        pcm = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", "-i", str(audio),
                              "-map", "0:a:0", "-t", "1501", "-ac", "1", "-ar", "16000",
                              "-f", "f32le", "pipe:1"], check=True, capture_output=True,
                             timeout=90).stdout
        samples = np.frombuffer(pcm, dtype="<f4").copy()
        if not 0 < samples.size <= 1500 * 16000:
            raise ValueError("Audio missing or exceeds dedicated segment duration limit")
        print("Decoded audio seconds:", round(samples.size / 16000, 1), flush=True)
        model = WhisperModel("small.en", device="cpu", compute_type="int8", cpu_threads=4)
        segments, info = model.transcribe(samples, language="en", beam_size=3, vad_filter=True,
                                           condition_on_previous_text=False)
        text = [{"start":round(s.start,2),"end":round(s.end,2),"text":s.text.strip(),
                 "avgLogprob":round(s.avg_logprob,3)} for s in segments if s.text.strip()]
        if len(text) < 3:
            raise ValueError("Insufficient transcript")
    return {**row,"transcribedAt":dt.datetime.now(UTC).isoformat(),"model":"faster-whisper small.en int8",
            "status":"machine_transcript_unreviewed","segments":text}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--discover", action="store_true")
    p.add_argument("--candidate", default="/tmp/signal-candidate.json")
    args = p.parse_args()
    candidate = pathlib.Path(args.candidate)
    if args.discover:
        row = next_episode()
        if row:
            candidate.write_text(json.dumps(row), encoding="utf-8")
            print("Pending dedicated picks episode:", row["title"])
        else:
            candidate.unlink(missing_ok=True)
            print("No new eligible episodes")
        return
    if not candidate.exists():
        print("No pending episode"); return
    row = json.loads(candidate.read_text(encoding="utf-8"))
    path = ROOT / (row["id"] + ".json")
    if path.exists():
        return
    result = transcribe(row)
    ROOT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Saved private machine transcript", row["id"], len(result["segments"]), "segments")

if __name__ == "__main__":
    main()
