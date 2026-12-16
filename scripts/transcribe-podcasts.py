"""Signal private podcast queue: approved registry feeds, bounded CPU chunks, durable inventory."""
import argparse, datetime as dt, email.utils, hashlib, json, pathlib, re, tempfile, time
import urllib.request, urllib.parse, xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
UTC=dt.timezone.utc
ET_ZONE=ZoneInfo("America/Detroit")
BASE=pathlib.Path(".signal-private")
ROOT=BASE/"transcripts"
STATE=BASE/"inventory.json"
def load_feeds(path=None):
 # The CI runner copies this same registry beside the scripts in its private worktree.
 here=pathlib.Path(__file__).resolve().parent
 path=path or (here/"candidate-shows.json" if (here/"candidate-shows.json").is_file() else here.parent/"research/candidate-shows.json")
 registry=json.loads(path.read_text(encoding="utf-8"))
 feeds={}
 for entry in registry["productionFeeds"]:
  if entry.get("active") is not True:continue
  name=entry["source"];url=entry["feedUrl"]
  parsed=urllib.parse.urlsplit(url)
  if not name or name in feeds or parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password:
   raise ValueError("Invalid or duplicate approved feed registry entry")
  feeds[name]=url
 if not feeds:raise ValueError("No approved production feeds")
 return feeds
FEEDS=load_feeds()
CHUNK=1080
OVERLAP=10
MAX_BYTES=110*1024*1024
BACKFILL_DAYS=60

def in_window(row,now):
 day=now.astimezone(ET_ZONE).date()
 return (day-dt.timedelta(days=BACKFILL_DAYS-1)).isoformat()<=row.get("date","")<=day.isoformat()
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
def dedicated_picks_title(title):
 # Accept both publisher title orders, not season-long futures chatter.
 return bool(re.search(r"\b(?:NFL\s+)?Week\s+\d+\s+Picks\b|\bPicks\s+and\s+Preview\s+for\s+Week\s+\d+\b",title,re.I))
def read_feed(source,url,now):
 root=ET.fromstring(read_url(url,12*1024*1024))
 rows=[]
 floor=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=BACKFILL_DAYS-1)).isoformat()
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
  priority=0 if source!="Kickoff with Boomer and Valenti" or dedicated_picks_title(title) else 1
  links=[{"url":n.get("url",""),"type":n.get("type","")} for n in item if n.tag.endswith("}transcript") and n.get("url","").startswith("https://")]
  # The published Omny clip ID is in the official enclosure path; do not assume arbitrary GUIDs are clip IDs.
  clip=re.search(r"/clips/([0-9a-f-]{36})/[0-9a-f-]{36}/([0-9a-f-]{36})/audio",audio,re.I)
  if source in ("The Daily Juice","Sharp or Square") and clip:
   links.append({"url":"https://api.omny.fm/orgs/"+clip.group(1)+"/clips/"+clip.group(2)+"/transcript?format=JSON","type":"application/json"})
  eligible=eligible or bool(links)
  rows.append(dict(transcriptLinks=links,id=key,title=title,publishedAt=published.isoformat(),date=day,source=source,sourceUrl=item.findtext("link") or url,audioUrl=audio,guid=guid,eligible=eligible,priority=priority))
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
          0 if isfresh else r.get("priority",0),
          0 if isfresh or r["date"]>=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=29)).isoformat() else 1,
          0 if isfresh and r["source"]==preferred else 1,
          -dt.datetime.fromisoformat(r["publishedAt"]).timestamp() if isfresh else 0,
          r.get("priority",0),
          0 if partial(r) else 1,
          "" if isfresh else state["lastAttempt"].get(r["source"],""),
          -dt.datetime.fromisoformat(r["publishedAt"]).timestamp())
 eligible=[r for r in ready if in_window(r,now)]
 return min(eligible,key=rank) if eligible else None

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
def published_segments(raw):
 # Accept timestamped Omny word segments or standard WebVTT/SubRip cues only.
 try:
  data=json.loads(raw)
 except (ValueError,UnicodeError):
  data=None
 if isinstance(data,dict):
  out=[]
  for seg in data.get("segments",[]):
   words=seg.get("words",[])
   if words and all(isinstance(w,dict) and isinstance(w.get("start"),(int,float)) and isinstance(w.get("end"),(int,float)) and isinstance(w.get("text"),str) for w in words):
    out.append({"start":words[0]["start"],"end":words[-1]["end"],"text":" ".join(w["text"] for w in words),"speaker":seg.get("speaker")})
  return out
 def sec(s):
  parts=s.replace(",",".").split(":")
  return sum(float(v)*60**i for i,v in enumerate(reversed(parts)))
 out=[]
 for match in re.finditer(r"(?m)^((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})\s+-->\s+((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})[^\n]*\n([^\n]+(?:\n(?!\s*\n)[^\n]+)*)",raw.decode("utf-8-sig",errors="replace")):
  out.append({"start":sec(match[1]),"end":sec(match[2]),"text":re.sub(r"<[^>]+>",""," ".join(match[3].splitlines())).strip()})
 return out

def publisher_transcript(row):
 for link in row.get("transcriptLinks",[]):
  url=link.get("url","")
  host=urllib.parse.urlparse(url).hostname or ""
  # Only known publisher-controlled transcript hosts; arbitrary RSS URLs are not fetched.
  if not any(host==d or host.endswith("."+d) for d in ("omny.fm","omnycontent.com","amperwave.net","audacy.com")): continue
  try:
   segments=published_segments(read_url(url,8*1024*1024))
   if len(segments)<3 or not all(s["end"]>=s["start"]>=0 and s["text"].strip() for s in segments): continue
   return url,segments
  except Exception as err:
   print("Published transcript unavailable:",type(err).__name__,flush=True)
 return None

def save_publisher(row,published):
 url,segments=published
 path=ROOT/(row["id"]+".json")
 save(path,{**row,"transcribedAt":nowiso(),"model":"publisher transcript","transcriptSource":url,"status":"machine_transcript_unreviewed","complete":True,"nextOffset":int(segments[-1]["end"]),"segments":segments})
 print("Saved published transcript",row["id"],"segments",len(segments),flush=True)

def batch_publisher(state,now,fetch=publisher_transcript,max_items=50):
 cutoff=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=29)).isoformat()
 rows=[r for r in state["episodes"].values() if in_window(r,now) and r.get("transcriptLinks") and not complete(r) and (not r.get("publisherRetryAfter") or r["publisherRetryAfter"]<=now.isoformat())]
 fresh=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=1)).isoformat()
 rows.sort(key=lambda r:(0 if r["date"]>=fresh else 1 if r["date"]>=cutoff else 2,r.get("priority",0),-dt.datetime.fromisoformat(r["publishedAt"]).timestamp()))
 deadline=time.monotonic()+180
 count=0
 with ThreadPoolExecutor(max_workers=4) as pool:
  for i in range(0,min(max_items,len(rows)),4):
   if time.monotonic()>deadline:break
   group=rows[i:min(i+4,max_items)]
   for row,result in zip(group,pool.map(fetch,group)):
    if result:
     save_publisher(row,result);row["state"]="transcribed";row.pop("publisherRetryAfter",None);row.pop("retryAfter",None);count+=1
    else:
     row["publisherRetryAfter"]=(now+dt.timedelta(hours=6)).isoformat()
   save(STATE,state)
 print("Publisher batch saved",count,"of",len(rows),"eligible; remaining retained",flush=True)
 return count

def transcribe(row):
 path=ROOT/(row["id"]+".json")
 old=load(path,{})
 published=publisher_transcript(row)
 if published:
  save_publisher(row,published)
  return True
 from faster_whisper import WhisperModel
 import subprocess,imageio_ffmpeg,numpy as np
 offset=int(old.get("nextOffset",0))
 if offset<0 or offset>7200: raise ValueError("Episode exceeds bounded 120-minute transcription window")
 deadline=time.monotonic()+17*60
 text=list(old.get("segments",[]))
 with tempfile.TemporaryDirectory() as tmp:
  audio=pathlib.Path(tmp)/"episode.audio"
  audio.write_bytes(read_url(row["audioUrl"],MAX_BYTES))
  model=None
  # One download/model per run; checkpoint every chunk and stop before runner timeout.
  for _ in range(4):
   if offset>7200: raise ValueError("Episode exceeds bounded 120-minute transcription window")
   start=max(0,offset-OVERLAP)
   limit=CHUNK+(offset-start)
   pcm=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-ss",str(start),"-i",str(audio),"-map","0:a:0","-t",str(limit),"-ac","1","-ar","16000","-f","f32le","pipe:1"],check=True,capture_output=True,timeout=110).stdout
   samples=np.frombuffer(pcm,dtype="<f4").copy()
   duration=samples.size/16000
   if not samples.size and offset==0: raise ValueError("Empty audio")
   if duration>offset-start:
    if model is None: model=WhisperModel("small.en",device="cpu",compute_type="int8",cpu_threads=4)
    segments,_=model.transcribe(samples,language="en",beam_size=3,vad_filter=True,condition_on_previous_text=False)
    for s in segments:
     if s.text.strip() and start+s.end>offset and start+s.start>=offset-0.5:
      text.append({"start":round(start+s.start,2),"end":round(start+s.end,2),"text":s.text.strip(),"avgLogprob":round(s.avg_logprob,3)})
   done=duration<limit-0.2
   if done and len(text)<3: raise ValueError("Insufficient transcript")
   offset+=CHUNK
   save(path,{**row,"transcribedAt":nowiso(),"model":"faster-whisper small.en int8","status":"machine_transcript_unreviewed" if done else "machine_transcript_partial","complete":done,"nextOffset":offset,"segments":text})
   print("Saved private transcript",row["id"],"complete",done,"segments",len(text),flush=True)
   if done:return True
   if time.monotonic()+5*60>deadline:break
 return False

def main():
 p=argparse.ArgumentParser();p.add_argument("--discover",action="store_true");p.add_argument("--batch-publisher",action="store_true");p.add_argument("--candidate",default="/tmp/signal-candidate.json");args=p.parse_args()
 candidate=pathlib.Path(args.candidate)
 if args.discover:
  row=discover()
  if row: save(candidate,row);print("Pending",row["source"],row["title"],flush=True)
  else: candidate.unlink(missing_ok=True);print("No eligible audio queued",flush=True)
  return
 if args.batch_publisher:
  state=load(STATE,{"episodes":{},"sources":{},"lastAttempt":{}})
  now=dt.datetime.now(UTC)
  batch_publisher(state,now)
  ready=[r for r in state["episodes"].values() if r.get("audioUrl","").startswith("https://") and not complete(r) and (not r.get("retryAfter") or r["retryAfter"]<=now.isoformat())]
  row=choose_next(ready,state,now,lambda r:(ROOT/(r["id"]+".json")).exists())
  if row:save(candidate,row)
  else:candidate.unlink(missing_ok=True)
  return
 if not candidate.exists(): return
 row=load(candidate,{})
 if complete(row) or not in_window(row,dt.datetime.now(UTC)):return
 state=load(STATE,{"episodes":{},"sources":{},"lastAttempt":{}})
 current=state["episodes"][row["id"]]
 try:
  done=transcribe(row)
  current["state"]="transcribed" if done else "partial"
  current.pop("retryAfter",None);current.pop("error",None)
 except Exception as err:
  current["state"]="failed";current["error"]=str(err)[:220]
  current["retryAfter"]=(dt.datetime.now(UTC)+dt.timedelta(minutes=30)).isoformat()
  raise
 finally: save(STATE,state)
if __name__=="__main__":main()
