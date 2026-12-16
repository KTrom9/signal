"""Read-only 60-day candidate inventory; no audio downloads or publishing."""
import datetime as dt
import importlib.util
import json
import pathlib
import re
import urllib.parse

ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("probe",ROOT/"scripts/probe-candidates.py")
probe=importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
# Explicit publisher hosting allowlist. Unknown hosts stay pending review.
HOSTS=("amperwave.net","audacy.com","omny.fm","omnycontent.com","megaphone.fm","simplecast.com","simplecastaudio.com","libsyn.com","buzzsprout.com","soundcloud.com","feeds.acast.com","rss.com","redcircle.com","podbean.com","art19.com","spreaker.com","anchor.fm","spotify.com","transistor.fm","captivate.fm","blubrry.com","sportsgamblingpodcast.com","actionnetwork.com","sharpfootballanalysis.com","audioboom.com","iheart.com","pinecast.com","feedburner.com","feedpress.me","substack.com")
def norm(s):
    return re.sub(r"[^a-z0-9]","",s.lower())
def run(show, now, extractor):
    result={"show":show["name"],"id":show["id"],"role":show["role"],"active":False,"status":"pending","publishedSelections":0}
    try:
        lookup="https://itunes.apple.com/lookup?id="+str(show["appleId"])+"&entity=podcast&country=US"
        data=json.loads(probe.fetch(lookup,("itunes.apple.com",)))
        found=[x for x in data.get("results",[]) if x.get("collectionId")==show["appleId"] and x.get("feedUrl")]
        if len(found)!=1: raise ValueError("Unique Apple podcast feed not found")
        info=found[0]; feed=info["feedUrl"]
        result.update(feed=feed,appleTitle=info.get("collectionName"))
        if not probe.allowed(feed,HOSTS):raise ValueError("Publisher origin requires approval")
        title, rows=probe.parse_feed(probe.fetch(feed,HOSTS),now)
        if not title:raise ValueError("Missing RSS channel title")
        a,b=norm(title),norm(info.get("collectionName",""))
        if not a or not b or not(a in b or b in a):raise ValueError("Feed title requires identity review")
        days={r["published"][:10] for r in rows}
        result.update(status="accessible",title=title,episodes=len(rows),publicationDays=len(days),latest=rows[0]["published"] if rows else None,transcriptTags=sum(bool(r["transcripts"]) for r in rows),descriptionEpisodes=sum(bool(r["description"].strip()) for r in rows),audioLinks=sum(r["audio"].startswith("https://") for r in rows))
        result["sample"]=[{"title":r["title"],"published":r["published"],"sourceUrl":r["link"],"descriptionLeads":probe.review_counts(r["description"],extractor)} for r in rows[:5]]
    except Exception as exc:
        result["error"]=type(exc).__name__+": "+str(exc)[:160]
    return result
if __name__=="__main__":
    shows=json.loads((ROOT/"research/candidate-shows.json").read_text())["shows"]
    extractor=probe.module("publish-transcript.py","publisher")
    now=dt.datetime.now(probe.UTC)
    for show in shows:
        print("CANDIDATE_INVENTORY "+json.dumps(run(show,now,extractor),ensure_ascii=False),flush=True)
