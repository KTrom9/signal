"""Signal private podcast queue: all three feeds, bounded CPU chunks, durable inventory."""
import argparse, datetime as dt, email.utils, hashlib, json, os, pathlib, re, tempfile, time
import urllib.request, urllib.parse, urllib.error, xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
UTC=dt.timezone.utc
ET_ZONE=ZoneInfo("America/Detroit")
BASE=pathlib.Path(".signal-private")
ROOT=BASE/"transcripts"
STATE=BASE/"inventory.json"
FEEDS={
 "The Daily Juice":"https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/58472ddd-be56-4002-8937-b2d70144b8d5/cddd4ab4-85f4-4769-9ca3-b2d70144b8ef/podcast.rss",
 "Sharp or Square":"https://omny.fm/shows/sharp-or-square/playlists/podcast.rss",
 "Kickoff with Boomer and Valenti":"https://rss.amperwave.net/v2/feed/audacynetwork/kickoff-with-boomer-and-valenti"}
REGISTERED={}
def configure_registered(rows=None):
 # Existing feeds remain the default. New feeds are data-driven and require explicit enablement.
 if rows is None:
  if not os.environ.get("SIGNAL_SUPABASE_SERVICE_ROLE_KEY"):return
  import importlib.util
  spec=importlib.util.spec_from_file_location("signal_db",pathlib.Path(__file__).with_name("signal-db.py"))
  db=importlib.util.module_from_spec(spec);spec.loader.exec_module(db)
  rows=db.get_json("signal_retrieval_sources",{"select":"id,display_name,feed_url,config","platform":"eq.Podcast","enabled":"eq.true","limit":50})
 for row in rows:
  name,url=row.get("display_name"),row.get("feed_url")
  if not isinstance(name,str) or not name.strip() or not isinstance(url,str) or urllib.parse.urlparse(url).scheme!="https" or name in FEEDS:continue
  FEEDS[name]=url;REGISTERED[name]=row.get("config") or {}
def relevant_metadata(title,description):
 return bool(re.search(r"\b(?:best bets?|picks?|predictions?|wagers?|betting (?:preview|card|lines?|odds)|sports betting|point spreads?|moneylines?|player props?|college football|college basketball|NFL|NBA|NHL|MLB|NCAAF|NCAAB)\b",title+" "+description,re.I)) and not bool(re.search(r"\b(?:casino|lottery|scratch.off|craps|slots|fantasy|best ball|dynasty)\b",title,re.I))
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
def short_pick_audio(item,title):
 # Only explicit picks segments, with a publisher-declared duration <=20 minutes.
 if not re.search(r"\b(?:best bets?|picks?|predictions?|betting card|official plays?)\b",title,re.I):return False
 raw=next((n.text or "" for n in item if n.tag.endswith("}duration")), "").strip()
 try:
  parts=raw.split(":")
  duration=sum(int(v)*60**i for i,v in enumerate(reversed(parts)))
  return 0<duration<=1200
 except ValueError:return False

def feed_validators(headers,prior=None):
 validators=dict(prior or {})
 for key,header in (("etag","ETag"),("lastModified","Last-Modified")):
  value=headers.get(header) if headers else None
  if value:validators[key]=value
 return validators

def read_feed(source,url,now,validators=None):
 if urllib.parse.urlparse(url).scheme!="https":raise ValueError("HTTPS required")
 validators=validators if isinstance(validators,dict) else {}
 headers={"User-Agent":"SignalResearch/1.0"}
 if isinstance(validators.get("etag"),str) and len(validators["etag"])<=1024 and "\r" not in validators["etag"] and "\n" not in validators["etag"]:headers["If-None-Match"]=validators["etag"]
 if isinstance(validators.get("lastModified"),str) and len(validators["lastModified"])<=1024 and "\r" not in validators["lastModified"] and "\n" not in validators["lastModified"]:headers["If-Modified-Since"]=validators["lastModified"]
 req=urllib.request.Request(url,headers=headers)
 try:
  with urllib.request.urlopen(req,timeout=45) as res:
   if urllib.parse.urlparse(res.geturl()).scheme!="https":raise ValueError("Insecure redirect")
   data=res.read(12*1024*1024+1)
   if len(data)>12*1024*1024:raise ValueError("Response exceeds bounded size")
   next_validators=feed_validators(res.headers)
 except urllib.error.HTTPError as err:
  if err.code!=304:raise
  try:return None,feed_validators(err.headers,validators)
  finally:err.close()
 root=ET.fromstring(data)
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
  if (source in ("The Daily Juice","Sharp or Square") or source in REGISTERED) and clip:
   links.append({"url":"https://api.omny.fm/orgs/"+clip.group(1)+"/clips/"+clip.group(2)+"/transcript?format=JSON","type":"application/json"})
  eligible=eligible or bool(links)
  row=dict(transcriptLinks=links,id=key,title=title,publishedAt=published.isoformat(),date=day,source=source,sourceUrl=item.findtext("link") or url,audioUrl=audio,guid=guid,eligible=eligible,priority=priority)
  if source in REGISTERED:
   cfg=REGISTERED[source]
   relevant=relevant_metadata(title,item.findtext("description") or "")
   row.update(registeredSource=True,sourcePlatform="Podcast",registeredHosts=cfg.get("personalities",[]),registeredSpeakerAliases=cfg.get("speaker_aliases",{}),metadataRelevant=relevant,metadataOnly=bool(cfg.get("metadata_only")))
   # CPU is a bounded evidence-recovery fallback, not proof of individual attribution.
   fallback=audio.startswith("https://") and short_pick_audio(item,title)
   row["publisherOnly"]=not fallback
   row["eligible"]=(bool(links) or fallback) and relevant and not row["metadataOnly"]
  rows.append(row)
 return rows,next_validators
def feed_alternates():
 # Owner-configured alternate public RSS feeds, not arbitrary scraped URLs.
 raw=json.loads(os.environ.get("SIGNAL_ALTERNATE_FEEDS","{}") or "{}")
 if not isinstance(raw,dict):raise ValueError("Alternate feeds must be a source-to-list mapping")
 return {source:[u for u in urls if isinstance(u,str) and urllib.parse.urlparse(u).scheme=="https" and urllib.parse.urlparse(u).hostname][:3] for source,urls in raw.items() if source in FEEDS and isinstance(urls,list)}

def discover_feed(source,primary,now,alternates,validators=None,fetch=read_feed):
 errors=[]
 validators_by_url=dict(validators or {})
 for url in [primary]+[u for u in alternates.get(source,[]) if u!=primary]:
  try:
   rows,response_validators=fetch(source,url,now,validators_by_url.get(url,{}))
   if response_validators is not None:validators_by_url[url]=response_validators
   return rows,url,errors,validators_by_url
  except Exception as err:errors.append({"host":urllib.parse.urlparse(url).hostname,"reason":str(err)[:160]})
 return [],None,errors,validators_by_url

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
  return (0 if r["date"]==now.astimezone(ET_ZONE).date().isoformat() else 1 if isfresh else 2,
          0 if isfresh else r.get("priority",0),
          0 if isfresh or r["date"]>=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=29)).isoformat() else 1,
          0 if isfresh and r["source"]==preferred else 1 if not r.get("registeredSource") else 2,
          -dt.datetime.fromisoformat(r["publishedAt"]).timestamp() if isfresh else 0,
          r.get("priority",0),
          0 if partial(r) else 1,
          "" if isfresh else state["lastAttempt"].get(r["source"],""),
          -dt.datetime.fromisoformat(r["publishedAt"]).timestamp())
 eligible=[r for r in ready if in_window(r,now)]
 return min(eligible,key=rank) if eligible else None

def fresh_row(row,now):
 return (now.astimezone(ET_ZONE).date()-dt.timedelta(days=1)).isoformat()<=row.get("date","")<=now.astimezone(ET_ZONE).date().isoformat()

def discover(now=None,fresh_only=False):
 now=now or dt.datetime.now(UTC)
 state=load(STATE,{"episodes":{},"sources":{},"lastAttempt":{}})
 alternates=feed_alternates()
 with ThreadPoolExecutor(max_workers=4) as pool:
  results=list(pool.map(lambda pair: discover_feed(pair[0],pair[1],now,alternates,state["sources"].get(pair[0],{}).get("validators",{})),FEEDS.items()))
 for (source,url),(rows,used,errors,validators) in zip(FEEDS.items(),results):
  try:
   if not used:raise RuntimeError("All configured feeds unavailable: "+json.dumps(errors))
   if rows is None:
    prior=state["sources"].get(source,{})
    state["sources"][source]={**prior,"status":"ok","checkedAt":now.isoformat(),"discovered":0,"feedHost":urllib.parse.urlparse(used).hostname,"fallbackUsed":used!=url,"priorFailures":errors,"validators":validators,"unchanged":True}
    continue
   for row in rows:
    prior=state["episodes"].get(row["id"],{})
    state["episodes"][row["id"]]={**prior,**row}
   state["sources"][source]={"status":"ok","checkedAt":now.isoformat(),"discovered":len(rows),"feedHost":urllib.parse.urlparse(used).hostname,"fallbackUsed":used!=url,"priorFailures":errors,"validators":validators,"unchanged":False}
  except Exception as err:
   prior=state["sources"].get(source,{})
   state["sources"][source]={**prior,"status":"unavailable","checkedAt":now.isoformat(),"error":str(err)[:220],"validators":validators}
 podcast_rows=[row for row in state["episodes"].values() if row.get("source") in FEEDS and row.get("id")]
 for row in podcast_rows:
  if complete(row): row["state"]="transcribed"
  elif row.get("metadataOnly"): row["state"]="metadata_only"
  elif row.get("metadataRelevant") is False: row["state"]="metadata_filtered"
  elif not row["eligible"]: row["state"]="audio_unavailable"
  elif row.get("state")!="failed": row["state"]="partial" if (ROOT/(row["id"]+".json")).exists() else "queued"
 ready=[r for r in podcast_rows if r.get("eligible") and not complete(r) and (not r.get("publisherOnly") or not r.get("publisherRetryAfter") or r["publisherRetryAfter"]<=now.isoformat()) and (not r.get("retryAfter") or r["retryAfter"]<=now.isoformat())]
 selected=choose_next([r for r in ready if not fresh_only or fresh_row(r,now)],state,now,lambda r:(ROOT/(r["id"]+".json")).exists())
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
   if not isinstance(seg,dict):continue
   if isinstance(seg.get("startTime"),(int,float)) and isinstance(seg.get("endTime"),(int,float)) and isinstance(seg.get("body"),str):
    out.append({"start":seg["startTime"],"end":seg["endTime"],"text":seg["body"],"speaker":seg.get("speaker")});continue
   words=seg.get("words",[])
   if words and all(isinstance(w,dict) and isinstance(w.get("start"),(int,float)) and isinstance(w.get("end"),(int,float)) and isinstance(w.get("text"),str) for w in words):
    out.append({"start":words[0]["start"],"end":words[-1]["end"],"text":" ".join(w["text"] for w in words),"speaker":seg.get("speaker")})
  return out
 def sec(s):
  parts=s.replace(",",".").split(":")
  return sum(float(v)*60**i for i,v in enumerate(reversed(parts)))
 out=[]
 for match in re.finditer(r"(?m)^((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})\s+-->\s+((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})[^\n]*\n([^\n]+(?:\n(?!\s*\n)[^\n]+)*)",raw.decode("utf-8-sig",errors="replace")):
  body=" ".join(match[3].splitlines())
  voice=re.match(r"\s*<v\s+([^>]+)>",body)
  out.append({"start":sec(match[1]),"end":sec(match[2]),"text":re.sub(r"<[^>]+>","",body).strip(),"speaker":voice.group(1).strip() if voice else None})
 return out

def publisher_transcript(row):
 for link in row.get("transcriptLinks",[]):
  url=link.get("url","")
  host=urllib.parse.urlparse(url).hostname or ""
  # Only known publisher-controlled transcript hosts; arbitrary RSS URLs are not fetched.
  if not any(host==d or host.endswith("."+d) for d in ("omny.fm","omnycontent.com","amperwave.net","audacy.com","simplecast.com","buzzsprout.com","beehiiv.com","anchor.fm","spotify.com")): continue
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

def batch_publisher(state,now,fetch=publisher_transcript,max_items=50,fresh_only=False):
 cutoff=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=29)).isoformat()
 rows=[r for r in state["episodes"].values() if in_window(r,now) and (not fresh_only or fresh_row(r,now)) and r.get("transcriptLinks") and r.get("eligible",True) and not complete(r) and (not r.get("publisherRetryAfter") or r["publisherRetryAfter"]<=now.isoformat())]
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
     save_publisher(row,result);row["state"]="transcribed";row.pop("publisherRetryAfter",None);row.pop("publisherError",None);row.pop("retryAfter",None);count+=1
    else:
     row["publisherError"]="No accessible timestamped publisher transcript"+("; short audio fallback eligible" if not row.get("publisherOnly") else "; no bounded audio fallback")
     row["publisherRetryAfter"]=(now+dt.timedelta(minutes=30 if fresh_row(row,now) else 360)).isoformat()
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
 deadline=time.monotonic()+8*60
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
 p=argparse.ArgumentParser();p.add_argument("--discover",action="store_true");p.add_argument("--batch-publisher",action="store_true");p.add_argument("--candidate",default="/tmp/signal-candidate.json");p.add_argument("--max-publisher-items",type=int,default=50);p.add_argument("--fresh-only",action="store_true");args=p.parse_args()
 configure_registered()
 candidate=pathlib.Path(args.candidate)
 if args.discover:
  row=discover(fresh_only=args.fresh_only)
  if row: save(candidate,row);print("Pending",row["source"],row["title"],flush=True)
  else: candidate.unlink(missing_ok=True);print("No eligible audio queued",flush=True)
  return
 if args.batch_publisher:
  state=load(STATE,{"episodes":{},"sources":{},"lastAttempt":{}})
  now=dt.datetime.now(UTC)
  batch_publisher(state,now,max_items=max(1,min(50,args.max_publisher_items)),fresh_only=args.fresh_only)
  ready=[r for r in state["episodes"].values() if r.get("eligible",True) and not r.get("publisherOnly") and r.get("audioUrl","").startswith("https://") and not complete(r) and (not r.get("retryAfter") or r["retryAfter"]<=now.isoformat())]
  row=choose_next([r for r in ready if not args.fresh_only or fresh_row(r,now)],state,now,lambda r:(ROOT/(r["id"]+".json")).exists())
  if row:save(candidate,row)
  else:candidate.unlink(missing_ok=True)
  return
 if not candidate.exists(): return
 row=load(candidate,{})
 if complete(row) or not in_window(row,dt.datetime.now(UTC)):return
 state=load(STATE,{"episodes":{},"sources":{},"lastAttempt":{}})
 current=state["episodes"][row["id"]]
 if row.get("publisherOnly"):return
 try:
  done=transcribe(row)
  current["state"]="transcribed" if done else "partial"
  current.pop("retryAfter",None);current.pop("error",None)
 except Exception as err:
  current["state"]="failed";current["error"]=str(err)[:220]
  current["failureAttempts"]=int(current.get("failureAttempts",0))+1
  current["retryAfter"]=(dt.datetime.now(UTC)+dt.timedelta(minutes=30 if fresh_row(row,dt.datetime.now(UTC)) else min(1440,30*2**min(current["failureAttempts"],5)))).isoformat()
  raise
 finally: save(STATE,state)
if __name__=="__main__":main()



