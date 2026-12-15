"""Signal private podcast queue: all three feeds, bounded CPU chunks, durable inventory."""
import argparse, datetime as dt, email.utils, hashlib, json, pathlib, re, tempfile
import urllib.request, urllib.parse, xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
UTC=dt.timezone.utc
ET_ZONE=ZoneInfo("America/Detroit")
BASE=pathlib.Path(".signal-private")
ROOT=BASE/"transcripts"
STATE=BASE/"inventory.json"
FEEDS={
 "The Daily Juice":"https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/58472ddd-be56-4002-8937-b2d70144b8d5/cddd4ab4-85f4-4769-9ca3-b2d70144b8ef/podcast.rss",
 "Sharp or Square":"https://omny.fm/shows/sharp-or-square/playlists/podcast.rss",
 "Kickoff with Boomer and Valenti":"https://rss.amperwave.net/v2/feed/audacynetwork/kickoff-with-boomer-and-valenti"}
CHUNK=1080
OVERLAP=10
MAX_BYTES=110*1024*1024
BACKFILL_START="2026-11-16"
def read_url(url,limit):
 if urllib.parse.urlparse(url).scheme!="https": raise ValueError("HTTPS required")
 req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"})
 with urllib.request.urlopen(req,timeout=45) as res:
  if urllib.parse.urlparse(res.geturl()).scheme!="https": raise ValueError("Insecure redirect")
  data=res.read(limit+1)
  if len(data)>limit: raise ValueError("Response exceeds bounded size")
  return data
def load(path,default):
 return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
def save(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix(".tmp")
 tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 tmp.replace(path)
def nowiso(): return dt.datetime.now(UTC).isoformat()
def read_feed(source,url,now):
 root=ET.fromstring(read_url(url,12*1024*1024))
 rows=[]
 floor=min(BACKFILL_START,(now.astimezone(ET_ZONE).date()-dt.timedelta(days=29)).isoformat())
 for item in root.findall("./channel/item"):
  title=(item.findtext("title") or "").strip()
  try:
   published=email.utils.parsedate_to_datetime(item.findtext("pubDate"))
   if published.tzinfo is None: published=published.replace(tzinfo=UTC)
  except (ValueError,TypeError): continue
  day=published.astimezone(ET_ZONE).date().isoformat()
  if day<floor or published>now: continue
  enc=item.find("enclosure")
  audio=enc.get("url","") if enc is not None else ""
  guid=(item.findtext("guid") or audio or item.findtext("link") or title+day).strip()
  key=hashlib.sha256(guid.encode()).hexdigest()[:24]
  eligible=bool(audio.startswith("https://"))
  # Full shows are retained in inventory. Dedicated segments take priority, not silently discarded.
  priority=0 if source!="Kickoff with Boomer and Valenti" or re.search(r"\b(?:NFL\s+)?Week\s+\d+\s+Picks\b",title,re.I) else 1
  rows.append(dict(id=key,title=title,publishedAt=published.isoformat(),date=day,source=source,sourceUrl=item.findtext("link") or url,audioUrl=audio,guid=guid,eligible=eligible,priority=priority))
 return rows
def complete(row):
 path=ROOT/(row["id"]+".json")
 obj=load(path,{})
 return obj.get("status")=="machine_transcript_unreviewed" and obj.get("complete",True)
def preferred_source(now):
 local=now.astimezone(ET_ZONE)
 hour=local.hour
 weekday=local.weekday()
 if hour<6: return "The Daily Juice"
 if weekday==4 and 9<=hour<=16: return "Kickoff with Boomer and Valenti"
 if weekday in (1,3,6) and hour>=10: return "Sharp or Square"
 return None

def choose_next(ready,state,now,partial):
 # Fresh releases outrank all backlog. During observed release windows prefer the expected feed.
 fresh=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=1)).isoformat()
 preferred=preferred_source(now)
 def rank(r):
  isfresh=r["date"]>=fresh
  return (0 if isfresh else 1,
          0 if isfresh and r["source"]==preferred else 1,
          r.get("priority",0),
          0 if partial(r) else 1,
          "" if isfresh else state["lastAttempt"].get(r["source"],""),
          -dt.datetime.fromisoformat(r["publishedAt"]).timestamp())
 return min(ready,key=rank) if ready else None

def discover(now=None):
 now=now or dt.datetime.now(UTC)
 state=load(STATE,{"episodes":{},"sources":{},"lastAttempt":{}})
 for source,url in FEEDS.items():
  try:
   rows=read_feed(source,url,now)
   for row in rows:
    prior=state["episodes"].get(row["id"],{})
    state["episodes"][row["id"]]={**prior,**row}
   state["sources"][source]={"status":"ok","checkedAt":now.isoformat(),"discovered":len(rows)}
  except Exception as err:
   state["sources"][source]={"status":"unavailable","checkedAt":now.isoformat(),"error":str(err)[:220]}
 for row in state["episodes"].values():
  if complete(row): row["state"]="transcribed"
  elif not row["eligible"]: row["state"]="audio_unavailable"
  elif row.get("state")!="failed": row["state"]="partial" if (ROOT/(row["id"]+".json")).exists() else "queued"
 ready=[r for r in state["episodes"].values() if r.get("eligible") and not complete(r) and (not r.get("retryAfter") or r["retryAfter"]<=now.isoformat())]
 selected=choose_next(ready,state,now,lambda r:(ROOT/(r["id"]+".json")).exists())
 if selected:
  state["lastAttempt"][selected["source"]]=now.isoformat()
  selected["lastAttempt"]=now.isoformat()
  selected["state"]="attempting"
 save(STATE,state)
 return selected
def transcribe(row):
 from faster_whisper import WhisperModel
 import subprocess,imageio_ffmpeg,numpy as np
 path=ROOT/(row["id"]+".json")
 old=load(path,{})
 offset=int(old.get("nextOffset",0))
 if offset<0 or offset>7200: raise ValueError("Episode exceeds bounded 120-minute transcription window")
 with tempfile.TemporaryDirectory() as tmp:
  audio=pathlib.Path(tmp)/"episode.audio"
  audio.write_bytes(read_url(row["audioUrl"],MAX_BYTES))
  start=max(0,offset-OVERLAP)
  limit=CHUNK+(offset-start)
  pcm=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-ss",str(start),"-i",str(audio),"-map","0:a:0","-t",str(limit),"-ac","1","-ar","16000","-f","f32le","pipe:1"],check=True,capture_output=True,timeout=110).stdout
  samples=np.frombuffer(pcm,dtype="<f4").copy()
  duration=samples.size/16000
  if not samples.size and offset==0: raise ValueError("Empty audio")
  text=list(old.get("segments",[]))
  if duration>offset-start:
   model=WhisperModel("small.en",device="cpu",compute_type="int8",cpu_threads=4)
   segments,_=model.transcribe(samples,language="en",beam_size=3,vad_filter=True,condition_on_previous_text=False)
   for s in segments:
    if s.text.strip() and start+s.end>offset and start+s.start>=offset-0.5:
     text.append({"start":round(start+s.start,2),"end":round(start+s.end,2),"text":s.text.strip(),"avgLogprob":round(s.avg_logprob,3)})
  done=duration<limit-0.2
  if done and len(text)<3: raise ValueError("Insufficient transcript")
  obj={**row,"transcribedAt":nowiso(),"model":"faster-whisper small.en int8","status":"machine_transcript_unreviewed" if done else "machine_transcript_partial","complete":done,"nextOffset":offset+CHUNK,"segments":text}
  save(path,obj)
  print("Saved private transcript",row["id"],"complete",done,"segments",len(text),flush=True)
  return done
def main():
 p=argparse.ArgumentParser();p.add_argument("--discover",action="store_true");p.add_argument("--candidate",default="/tmp/signal-candidate.json");args=p.parse_args()
 candidate=pathlib.Path(args.candidate)
 if args.discover:
  row=discover()
  if row: save(candidate,row);print("Pending",row["source"],row["title"],flush=True)
  else: candidate.unlink(missing_ok=True);print("No eligible audio queued",flush=True)
  return
 if not candidate.exists(): return
 row=load(candidate,{})
 state=load(STATE,{"episodes":{},"sources":{},"lastAttempt":{}})
 current=state["episodes"][row["id"]]
 try:
  done=transcribe(row)
  current["state"]="transcribed" if done else "partial"
  current.pop("retryAfter",None);current.pop("error",None)
 except Exception as err:
  current["state"]="failed";current["error"]=str(err)[:220]
  current["retryAfter"]=(dt.datetime.now(UTC)+dt.timedelta(hours=24)).isoformat()
  raise
 finally: save(STATE,state)
if __name__=="__main__":main()
