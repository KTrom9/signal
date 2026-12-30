"""Signal private podcast queue: all three feeds, bounded CPU chunks, durable inventory."""
import argparse, datetime as dt, email.utils, hashlib, json, os, pathlib, re, tempfile, time
import urllib.request, urllib.parse, urllib.error, xml.etree.ElementTree as ET
from html.parser import HTMLParser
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

import importlib.util

_yt_spec = importlib.util.spec_from_file_location(
 "youtube_retrieval",
 pathlib.Path(__file__).with_name("youtube-retrieval.py")
)
YT = importlib.util.module_from_spec(_yt_spec)
_yt_spec.loader.exec_module(YT)

SHOW_NOTES={}
def configure_registered(rows=None,authoritative=False):
 # Local tools retain their small defaults; production workers can replace them
 # with the database registry so disabled feeds cannot leak through.
 if rows is None:
  if not (os.environ.get("SIGNAL_SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SIGNAL_WORKER_OIDC_TOKEN")):return
  import importlib.util
  spec=importlib.util.spec_from_file_location("signal_db",pathlib.Path(__file__).with_name("signal-db.py"))
  db=importlib.util.module_from_spec(spec);spec.loader.exec_module(db)
  rows=db.get_json("signal_retrieval_sources",{"select":"id,display_name,feed_url,config","platform":"eq.Podcast","enabled":"eq.true","limit":50})
 if authoritative:
  FEEDS.clear();REGISTERED.clear()
 for row in rows:
  name,url=row.get("display_name"),row.get("feed_url")
  if not isinstance(name,str) or not name.strip() or not isinstance(url,str) or urllib.parse.urlparse(url).scheme!="https":continue
  FEEDS[name]=url;REGISTERED[name]=row.get("config") if isinstance(row.get("config"),dict) else {}
def relevant_metadata(title,description):
 return bool(re.search(r"\b(?:best bets?|picks?|predictions?|wagers?|betting (?:preview|card|lines?|odds)|sports betting|point spreads?|moneylines?|player props?|college football|college basketball|NFL|NBA|NHL|MLB|NCAAF|NCAAB)\b",title+" "+description,re.I)) and not bool(re.search(r"\b(?:casino|lottery|scratch.off|craps|slots|fantasy|best ball|dynasty)\b",title,re.I))
CHUNK=int(os.environ.get("SIGNAL_AUDIO_CHUNK_SECONDS","1080"))
OVERLAP=10
MAX_BYTES=110*1024*1024
MAX_PUBLISHER_ATTEMPTS=5
PUBLISHER_HOSTS={"omny.fm","omnycontent.com","amperwave.net","audacy.com","simplecast.com","buzzsprout.com","beehiiv.com","anchor.fm","spotify.com","sportsgamblingpodcast.com","simplecastcdn.com"}
BACKFILL_DAYS=7

def history_floor(source,now):
 day=now.astimezone(ET_ZONE).date()
 rolling=day-dt.timedelta(days=BACKFILL_DAYS-1)
 cfg=REGISTERED.get(source,{})
 try:
  anchor=dt.date.fromisoformat(cfg.get("onboarding_day",""))
 except (ValueError,TypeError):
  return rolling.isoformat()
 return min(rolling,anchor-dt.timedelta(days=BACKFILL_DAYS-1)).isoformat()

def in_window(row,now):
 day=now.astimezone(ET_ZONE).date()
 rolling=(day-dt.timedelta(days=BACKFILL_DAYS-1)).isoformat()
 date=row.get("date","")
 if rolling<=date<=day.isoformat():return True
 return not row.get("processingComplete") and history_floor(row.get("source"),now)<=date<rolling
def read_url(url,limit):
 if urllib.parse.urlparse(url).scheme!="https": raise ValueError("HTTPS required")
 req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"})
 with urllib.request.urlopen(req,timeout=int(os.environ.get("SIGNAL_HTTP_TIMEOUT","45"))) as res:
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
def record_stage(row,name,started_at,status,completed_at=None,duration_ms=None,**details):
 stage={"startedAt":started_at,"status":status}
 if completed_at:stage["completedAt"]=completed_at
 if duration_ms is not None:stage["durationMs"]=duration_ms
 stage.update({key:value for key,value in details.items() if value is not None})
 row.setdefault("processingStages",{})[name]=stage
def dedicated_picks_title(title):
 # Accept both publisher title orders, not season-long futures chatter.
 return bool(re.search(r"\b(?:NFL\s+)?Week\s+\d+\s+Picks\b|\bPicks\s+and\s+Preview\s+for\s+Week\s+\d+\b",title,re.I))
def publisher_links(links):
 out=[]
 for link in links:
  if not isinstance(link,dict) or not isinstance(link.get("url"),str):continue
  host=(urllib.parse.urlparse(link["url"]).hostname or "").lower()
  if link["url"].startswith("https://") and any(host==domain or host.endswith("."+domain) for domain in PUBLISHER_HOSTS):
   out.append(link)
 return out

def publisher_fingerprint(links):
 usable=publisher_links(links)
 if not usable:return None
 value=json.dumps(usable,sort_keys=True,separators=(",",":"))
 return hashlib.sha256(value.encode()).hexdigest()

def publisher_retry_due(row,now):
 if row.get("youtubeVideoId"):
  if row.get("youtubeRestriction"):return False
  if row.get("youtubeAudioReady") or (row.get("audioUrl") and row.get("publisherAttempts")):return False
  if row.get("youtubeRetrievalVersion")!=3:return True
 if int(row.get("publisherAttempts",0))>=MAX_PUBLISHER_ATTEMPTS:return False
 due=row.get("publisherReassessmentAfter") or row.get("publisherRetryAfter")
 return not due or due<=now.isoformat()


def configure_registered_episode(row,cfg,item):
 links=publisher_links(row.get("transcriptLinks",[]))
 relevant=relevant_metadata(row["title"],item.findtext("description") or "")
 metadata_only=bool(cfg.get("metadata_only"))
 fallback=bool(row.get("audioUrl","").startswith("https://"))
 row.update(metadataRelevant=relevant,metadataOnly=metadata_only,publisherTranscriptEligible=bool(links))
 row["eligible"]=bool(links) or fallback
 row["publisherOnly"]=not fallback or bool(metadata_only and links)
 row["transcriptFingerprint"]=publisher_fingerprint(links)
 if links or fallback:
  row.pop("retrievalBlocker",None)
 elif metadata_only and not fallback:
  row["retrievalBlocker"]="Metadata-only source; no supported publisher transcript is available."
 elif not relevant:
  row["retrievalBlocker"]="Episode metadata does not identify relevant betting content."
 elif fallback:
  row.pop("retrievalBlocker",None)
 else:
  row["retrievalBlocker"]="No supported publisher transcript or public audio URL."

def feed_validators(headers,prior=None):
 validators=dict(prior or {})
 for key,header in (("etag","ETag"),("lastModified","Last-Modified")):
  value=headers.get(header) if headers else None
  if value:validators[key]=value
 return validators

def recent_simplecast_items(stream,floor):
 # This verified newest-first publisher feed is larger than 32 MB.
 # Stop after ten consecutive older items instead of downloading years
 # of unrelated episodes. Keep only the requested historical window.
 items=[];older=0
 for _,item in ET.iterparse(stream,events=("end",)):
  if item.tag!="item":continue
  try:
   published=email.utils.parsedate_to_datetime(item.findtext("pubDate"))
   if published.tzinfo is None:published=published.replace(tzinfo=UTC)
   day=published.astimezone(ET_ZONE).date().isoformat()
  except (ValueError,TypeError):item.clear();continue
  if day<floor:
   older+=1;item.clear()
   if older>=10:break
  else:
   older=0;items.append(item)
 return items

def read_feed(source,url,now,validators=None):
 cfg=REGISTERED.get(source,{})
 if cfg.get("retrieval_type")=="youtube_playlist":
  rows=YT.discover(source,url,now,history_floor(source,now),cfg)
  for row in rows:
   notes=row.pop("_publicDescription","")
   if notes:SHOW_NOTES[row["id"]]=notes
   else:SHOW_NOTES.pop(row["id"],None)
  attach_publisher_audio(source,rows,now,cfg)
  return rows,{}
 return read_rss_feed(source,url,now,validators)

def episode_title_key(title):
 return re.sub(r"[^a-z0-9]+"," ",title.casefold()).strip()

def attach_publisher_audio(source,rows,now,cfg):
 defaults={
  "Follow the Money":[
   "https://feeds.simplecast.com/AosjnJ4d",
   "https://feeds.simplecast.com/iXBZFZCf"
  ]
 }
 feeds=cfg.get("rss_fallback_urls",defaults.get(source,[]))

 for row in rows:
  row["sourcePlatform"]="Podcast"

 if not isinstance(feeds,list):return

 for feed in feeds[:2]:
  if not any(not r.get("audioUrl") for r in rows):break
  if not isinstance(feed,str) or not feed.startswith("https://"):continue

  try:
   mirror,_=read_rss_feed(source,feed,now)
   mirror=mirror or []

   for row in rows:
    if row.get("audioUrl"):continue

    matches=[
     r for r in mirror
     if episode_title_key(r["title"])==episode_title_key(row["title"])
     and r.get("audioUrl","").startswith("https://")
     and abs((
      dt.datetime.fromisoformat(r["publishedAt"])
      -dt.datetime.fromisoformat(row["publishedAt"])
     ).total_seconds())<=36*3600
    ]

    if len(matches)!=1:continue

    match=matches[0]
    row["audioUrl"]=match["audioUrl"]
    row["transcriptLinks"]=(
     publisher_links(match.get("transcriptLinks",[]))
     +row.get("transcriptLinks",[])
    )
    row.update(eligible=True,publisherOnly=False)

    print(
     "Matched publisher RSS audio:",
     row["id"],
     flush=True
    )

  except Exception as exc:
   print(
    "Publisher RSS fallback unavailable:",
    source,str(exc)[:160],
    flush=True
   )

def rss_duration_seconds(item):
 # Standard publisher duration metadata; unknown durations remain unknown.
 raw=next((n.text for n in item if n.tag.endswith("}duration") and n.text),None)
 if not raw:return None
 try:
  parts=[int(x) for x in raw.strip().split(":")]
  if not 1<=len(parts)<=3 or any(x<0 for x in parts):return None
  seconds=0
  for part in parts:seconds=seconds*60+part
  return seconds if seconds>0 else None
 except ValueError:return None

def read_rss_feed(source,url,now,validators=None):

 if urllib.parse.urlparse(url).scheme!="https":raise ValueError("HTTPS required")
 validators=validators if isinstance(validators,dict) else {}
 headers={"User-Agent":"SignalResearch/1.0"}
 if isinstance(validators.get("etag"),str) and len(validators["etag"])<=1024 and "\r" not in validators["etag"] and "\n" not in validators["etag"]:headers["If-None-Match"]=validators["etag"]
 if isinstance(validators.get("lastModified"),str) and len(validators["lastModified"])<=1024 and "\r" not in validators["lastModified"] and "\n" not in validators["lastModified"]:headers["If-Modified-Since"]=validators["lastModified"]
 req=urllib.request.Request(url,headers=headers)
 floor=history_floor(source,now)
 try:
  with urllib.request.urlopen(req,timeout=int(os.environ.get("SIGNAL_HTTP_TIMEOUT","45"))) as res:
   if urllib.parse.urlparse(res.geturl()).scheme!="https":raise ValueError("Insecure redirect")
   if source=="Sports Gambling Podcast" or urllib.parse.urlparse(url).hostname=="feeds.simplecast.com":
    items=recent_simplecast_items(res,floor)
   else:
    data=res.read(12*1024*1024+1)
    if len(data)>12*1024*1024:raise ValueError("Response exceeds bounded size")
    items=ET.fromstring(data).findall("./channel/item")
   next_validators=feed_validators(res.headers)
 except urllib.error.HTTPError as err:
  if err.code!=304:raise
  try:return None,feed_validators(err.headers,validators)
  finally:err.close()
 rows=[]
 for item in items:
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
  SHOW_NOTES[key]=item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or item.findtext("description") or ""
  row=dict(transcriptLinks=links,id=key,title=title,publishedAt=published.isoformat(),date=day,source=source,sourceUrl=item.findtext("link") or url,audioUrl=audio,guid=guid,eligible=eligible,priority=priority)
  duration=rss_duration_seconds(item)
  if duration is not None:row["durationSeconds"]=duration
  if source in REGISTERED:
   cfg=REGISTERED[source]
   row.update(registeredSource=True,sourcePlatform="Podcast",registeredHosts=cfg.get("personalities",[]),registeredSpeakerAliases=cfg.get("speaker_aliases",{}))
   # CPU is a bounded evidence-recovery fallback, not proof of individual attribution.
   configure_registered_episode(row,cfg,item)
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
 combined={}
 used=None
 changed=False
 for url in dict.fromkeys([primary]+alternates.get(source,[])):
  try:
   rows,response_validators=fetch(source,url,now,validators_by_url.get(url,{}))
   if response_validators is not None:validators_by_url[url]=response_validators
   if used is None:used=url
   if rows is not None:
    changed=True
    for row in rows:
     combined.setdefault(row["id"],row)
  except Exception as err:errors.append({"host":urllib.parse.urlparse(url).hostname,"reason":str(err)[:160]})
 if used is None:return [],None,errors,validators_by_url
 return list(combined.values()) if changed else None,used,errors,validators_by_url

def complete(row):
 if row.get("processingComplete"):return True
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
  if not isfresh:
   # Round-robin across sources before preferring a partial episode. A long
   # episode receives another turn, never exclusive access to the archive lane.
   source_attempt=state.get("lastAttempt",{}).get(r["source"],"")
   return (2,source_attempt,r.get("priority",0),r.get("lastAttempt",""),r.get("durationSeconds") or float("inf"),0 if partial(r) else 1,-dt.datetime.fromisoformat(r["publishedAt"]).timestamp())
  return (0 if r["date"]==now.astimezone(ET_ZONE).date().isoformat() else 1 if isfresh else 2,
          0 if isfresh else r.get("priority",0),
          0 if isfresh or r["date"]>=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=29)).isoformat() else 1,
          0 if isfresh and r["source"]==preferred else 1 if not r.get("registeredSource") else 2,
          0 if partial(r) else 1,
          r.get("lastAttempt",""),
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
 started_at=now.isoformat();started_clock=time.monotonic()
 state=load(STATE,{"episodes":{},"sources":{},"lastAttempt":{}})
 alternates=feed_alternates()
 with ThreadPoolExecutor(max_workers=4) as pool:
  results=list(pool.map(lambda pair: discover_feed(pair[0],pair[1],now,alternates,state["sources"].get(pair[0],{}).get("validators",{})),FEEDS.items()))
 completed_at=nowiso();duration_ms=int((time.monotonic()-started_clock)*1000)
 new_episode_ids=[]
 for (source,url),(rows,used,errors,validators) in zip(FEEDS.items(),results):
  try:
   if not used:raise RuntimeError("All configured feeds unavailable: "+json.dumps(errors))
   prior=state["sources"].get(source,{})
   new_count=0
   if rows is None:
    source_state={**prior,"status":"ok","checkedAt":now.isoformat(),"discovered":0,"newEpisodeCount":0,"feedHost":urllib.parse.urlparse(used).hostname,"fallbackUsed":used!=url,"priorFailures":errors,"validators":validators,"unchanged":True}
    record_stage(source_state,"feed_discovery",started_at,"not_modified",completed_at,duration_ms,feedHost=urllib.parse.urlparse(used).hostname)
    state["sources"][source]=source_state
    continue
   for row in rows:
    prior=state["episodes"].get(row["id"],{})
    if prior and row.get("transcriptLinks") and row.get("transcriptLinks")!=prior.get("transcriptLinks"):
     prior={**prior,"publisherAttempts":0}
     prior.pop("publisherReassessments",None)
     prior.pop("publisherBlocked",None)
     prior.pop("publisherRetryAfter",None)
     prior.pop("publisherError",None)
     prior.pop("publisherAttemptErrors",None)
    if not prior:
     new_count+=1
     new_episode_ids.append(row["id"])
    if prior and prior.get("audioUrl")!=row.get("audioUrl"):
     prior.pop("failureAttempts",None)
     prior.pop("retryAfter",None)
    row_state={**prior,**row,"firstDiscoveredAt":prior.get("firstDiscoveredAt",now.isoformat())}
    if row.get("youtubeVideoId") and not prior.get("processingComplete"):
     digest=hashlib.sha256(SHOW_NOTES.get(row["id"],"").encode()).hexdigest()
     if digest!=prior.get("descriptionDigest"):
      row_state.update(descriptionDigest=digest,recapAttempted=False)
    if not prior and row.get("publishedAt"):
     published_at=dt.datetime.fromisoformat(row["publishedAt"])
     if published_at.tzinfo is None:published_at=published_at.replace(tzinfo=UTC)
     row_state["discoveryLagSeconds"]=max(0,int((now.astimezone(UTC)-published_at.astimezone(UTC)).total_seconds()))
    if not prior or any(prior.get(key)!=row.get(key) for key in ("title","publishedAt","sourceUrl","audioUrl","transcriptLinks","eligible","metadataRelevant","metadataOnly","transcriptFingerprint")):
     row_state["lastDiscoveredAt"]=now.isoformat()
     record_stage(row_state,"feed_discovery",started_at,"indexed" if not prior else "refreshed",completed_at,duration_ms)
    state["episodes"][row["id"]]=row_state
   source_state={"status":"ok","checkedAt":now.isoformat(),"discovered":len(rows),"newEpisodeCount":new_count,"feedHost":urllib.parse.urlparse(used).hostname,"fallbackUsed":used!=url,"priorFailures":errors,"validators":validators,"unchanged":False}
   record_stage(source_state,"feed_discovery",started_at,"completed",completed_at,duration_ms,episodeCount=len(rows),newEpisodeCount=new_count)
   state["sources"][source]=source_state
  except Exception as err:
   prior=state["sources"].get(source,{})
   source_state={**prior,"status":"unavailable","checkedAt":now.isoformat(),"error":str(err)[:220],"validators":validators}
   record_stage(source_state,"feed_discovery",started_at,"failed",completed_at,duration_ms,error=str(err)[:220])
   state["sources"][source]=source_state
  trial=REGISTERED.get(source,{}).pop("_trial",None)
  if trial is not None:state["sources"][source]["captionTrial"]=trial
  else:state["sources"][source].pop("captionTrial",None)
 state["lastDiscoveryRun"]={"startedAt":started_at,"completedAt":completed_at,"durationMs":duration_ms,"newEpisodeIds":new_episode_ids}
 podcast_rows=[row for row in state["episodes"].values() if row.get("source") in FEEDS and row.get("id")]
 for row in podcast_rows:
  if row.get("youtubeRestriction"):row.update(state="skipped",eligible=False)
  elif complete(row): row["state"]="transcribed"
  elif row.get("youtubeVideoId") and row.get("state")=="retrieval_failed":continue
  elif not row["eligible"] and row.get("audioUrl","").startswith("https://"): row["state"]="audio_deferred"
  elif not row["eligible"]: row["state"]="audio_unavailable"
  elif row.get("state")!="failed": row["state"]="partial" if (ROOT/(row["id"]+".json")).exists() else "queued"
 ready=[r for r in podcast_rows if r.get("eligible") and not r.get("youtubeVideoId") and not complete(r) and (not r.get("publisherOnly") or not r.get("publisherRetryAfter") or r["publisherRetryAfter"]<=now.isoformat()) and (not r.get("retryAfter") or r["retryAfter"]<=now.isoformat())]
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
 errors=[]
 if row.get("youtubeVideoId"):
  try:
   result=YT.transcript(row)
   if result:return result
   if row.get("youtubeRestriction"):return None
   errors.extend(row.get("publisherAttemptErrors",[]))
  except Exception as exc:
   errors.append({
    "host":"youtube.com",
    "reason":YT.diagnostic(exc)
   })
 for link in row.get("transcriptLinks",[]):
  if link.get("type")=="youtube/captions":continue
  url=link.get("url","")
  host=urllib.parse.urlparse(url).hostname or ""
  # Only known publisher-controlled transcript hosts; arbitrary RSS URLs are not fetched.
  if not any(host==d or host.endswith("."+d) for d in PUBLISHER_HOSTS):
   errors.append({"host":host,"reason":"Transcript host is not allowlisted"})
   continue
  try:
   segments=published_segments(read_url(url,8*1024*1024))
   if not segments or not all(s["end"]>=s["start"]>=0 and s["text"].strip() for s in segments):
    errors.append({"host":host,"reason":"Transcript is not sufficiently timestamped or valid"})
    continue
   row["publisherAttemptErrors"]=errors
   return url,segments
  except Exception as err:
   errors.append({"host":host,"reason":type(err).__name__+": "+str(err)[:160]})
 row["publisherAttemptErrors"]=errors
 if errors:print("Published transcript unavailable:",json.dumps(errors),flush=True)
 return None

def save_publisher(row,published):
 url,segments=published
 path=ROOT/(row["id"]+".json")
 save(path,{**row,"transcribedAt":nowiso(),"model":"publisher transcript","transcriptSource":url,"status":"machine_transcript_unreviewed","complete":True,"nextOffset":int(segments[-1]["end"]),"segments":segments})
 print("Saved published transcript",row["id"],"segments",len(segments),flush=True)

def audio_checkpoint_in_progress(row):
 if not (row.get("audioUrl") or row.get("youtubeAudioReady")) or row.get("publisherOnly"):return False
 cached=load(ROOT/(row["id"]+".json"),{})
 return cached.get("status")=="machine_transcript_partial" and int(cached.get("nextOffset") or 0)>0

def batch_publisher(state,now,fetch=publisher_transcript,max_items=50,fresh_only=False,deadline=None):
 cutoff=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=29)).isoformat()
 rows=[r for r in state["episodes"].values() if in_window(r,now) and (not fresh_only or fresh_row(r,now)) and (r.get("youtubeVideoId") or publisher_links(r.get("transcriptLinks",[]))) and not complete(r) and not audio_checkpoint_in_progress(r) and publisher_retry_due(r,now)]
 fresh=(now.astimezone(ET_ZONE).date()-dt.timedelta(days=1)).isoformat()
 rows.sort(key=lambda r:(0 if r["date"]>=fresh else 1 if r["date"]>=cutoff else 2,r.get("priority",0),-dt.datetime.fromisoformat(r["publishedAt"]).timestamp()))
 deadline=min(deadline if deadline is not None else float("inf"),time.monotonic()+180)
 count=0
 with ThreadPoolExecutor(max_workers=4) as pool:
  for i in range(0,min(max_items,len(rows)),4):
   if time.monotonic()>deadline:break
   group=rows[i:min(i+4,max_items)]
   attempt_started=nowiso();attempt_clock=time.monotonic()
   for row in group:
    if row.get("youtubeVideoId") and row.get("youtubeRetrievalVersion")!=3:
     row.update(youtubeRetrievalVersion=3,publisherAttempts=0)
     for key in ("publisherBlocked","publisherReassessmentAfter","publisherRetryAfter","publisherAttemptErrors"):
      row.pop(key,None)
    if row.get("publisherBlocked"):
     row["publisherReassessments"]=int(row.get("publisherReassessments",0))+1
     row.pop("publisherBlocked",None)
     row.pop("publisherReassessmentAfter",None)
    record_stage(row,"publisher_transcript",attempt_started,"running",attempt=int(row.get("publisherAttempts",0))+1)
   save(STATE,state)
   results=list(pool.map(fetch,group))
   completed_at=nowiso();duration_ms=int((time.monotonic()-attempt_clock)*1000)
   for row,result in zip(group,results):
    if not result and row.get("youtubeRestriction"):
     row.update(state="skipped",processingComplete=True,completedAt=completed_at,eligible=False)
     for key in ("publisherError","publisherRetryAfter","publisherAttemptErrors","publisherBlocked"):
      row.pop(key,None)
     record_stage(row,"publisher_transcript",attempt_started,"skipped",completed_at,duration_ms,reason=row["youtubeRestriction"])
     continue
    if result:
     save_publisher(row,result);row["state"]="transcribed";row["publisherAttempts"]=0;row.pop("publisherRetryAfter",None);row.pop("publisherBlocked",None);row.pop("publisherError",None);row.pop("retryAfter",None);count+=1
     record_stage(row,"publisher_transcript",attempt_started,"completed",completed_at,duration_ms,transcriptId=row["id"])
    else:
     attempts=int(row.get("publisherAttempts",0))+1
     row["publisherAttempts"]=attempts
     if row.get("audioUrl","").startswith("https://") or row.get("youtubeAudioReady"):row["publisherOnly"]=False
     row["publisherError"]="No accessible timestamped publisher transcript"
     if row.get("publisherAttemptErrors"):row["publisherError"]+=": "+json.dumps(row["publisherAttemptErrors"])[:500]
     if row.get("youtubeVideoId") and not row.get("publisherOnly"):
      status="audio_ready"
     elif attempts>=MAX_PUBLISHER_ATTEMPTS:
      row["publisherBlocked"]=True
      row.pop("publisherRetryAfter",None)
      status="blocked_retry_exhausted"
     elif attempts==MAX_PUBLISHER_ATTEMPTS-1:
      row["publisherBlocked"]=True
      row["publisherReassessmentAfter"]=(now+dt.timedelta(0)).isoformat()
      row.pop("publisherRetryAfter",None)
      status="reassessment_scheduled"
     else:
      row["publisherRetryAfter"]=(now+dt.timedelta(0)).isoformat()
      status="unavailable"
     if row.get("youtubeVideoId") and status!="audio_ready":
      row["state"]="retrieval_failed"
      if attempts<MAX_PUBLISHER_ATTEMPTS:
       row["publisherRetryAfter"]=(now+dt.timedelta(minutes=15*2**(attempts-1))).isoformat()
       row.pop("publisherReassessmentAfter",None)
     record_stage(row,"publisher_transcript",attempt_started,status,completed_at,duration_ms,error=row["publisherError"],attempt=attempts)
   save(STATE,state)
 print("Publisher batch saved",count,"of",len(rows),"eligible; remaining retained",flush=True)
 return count

class ArticleText(HTMLParser):
 def __init__(self):
  super().__init__();self.blocks=[];self.tag=None;self.buf=[];self.skip=0
 def handle_starttag(self,tag,attrs):
  if tag in ("script","style","nav","footer"):self.skip+=1
  if not self.skip and tag in ("p","li","h1","h2","h3"):
   self.tag=tag;self.buf=[]
 def handle_data(self,data):
  if self.tag and not self.skip:self.buf.append(data)
 def handle_endtag(self,tag):
  if tag in ("script","style","nav","footer"):self.skip=max(0,self.skip-1)
  if tag==self.tag:
   body=" ".join("".join(self.buf).split())
   if body:self.blocks.append((tag,body))
   self.tag=None;self.buf=[]

def article_blocks(raw):
 parser=ArticleText();parser.feed(raw.decode("utf-8",errors="replace") if isinstance(raw,bytes) else raw)
 return parser.blocks

def episode_slug(title):
 return re.sub(r"[^a-z0-9]+","-",re.sub(r"\s*\(Ep\.?\s*\d+\)\s*$","",title.split(" | ")[0],flags=re.I).lower()).strip("-")

def written_recap(row):
 if row.get("recapAttempted") or row.get("youtubeRestriction"):return None
 urls=[]
 source=row.get("sourceUrl","")
 host=urllib.parse.urlparse(source).hostname or ""
 if source.startswith("https://") and any(host==d or host.endswith("."+d) for d in PUBLISHER_HOSTS) and source not in FEEDS.values():urls.append(source)
 if row.get("source")=="Sports Gambling Podcast":
  day=row["date"].replace("-","/")
  url="https://www.sportsgamblingpodcast.com/"+day+"/"+episode_slug(row["title"])+"/"
  if url not in urls:urls.insert(0,url)
 for url in urls:
  try:
   blocks=article_blocks(read_url(url,4*1024*1024))
   slug=episode_slug(row["title"])
   start=next((i for i,(tag,body) in enumerate(blocks) if tag in ("h1","h2") and episode_slug(body.removesuffix(" Recap"))==slug),None)
   if start is None:continue
   text=[]
   for tag,body in blocks[start+1:]:
    if tag=="h1" or re.match(r"^(?:Related (?:Posts|Articles)|Exclusive SGPN Bonuses|Watch The Sports Gambling Podcast|Leave a Reply)",body,re.I):break
    if tag in ("p","li") and len(body)>25:text.append(body)
   if text:return url,[{"start":i,"end":i,"text":body} for i,body in enumerate(text)]
  except Exception:continue
 notes=SHOW_NOTES.get(row["id"],"")
 if row.get("youtubeVideoId"):
  # Publisher-authored public picks only, never titles, promos or automated captions.
  lines=[line.strip() for line in notes.splitlines() if re.fullmatch(
   r"(?:my |our )?(?:free |official |best )?(?:pick|bet|play)\s*[:\-]\s*[^:]{2,65}(?:money ?line|ML|[+-]\d{1,2}(?:\.5)?|(?:over|under) \d{1,3}(?:\.5)?)[.!]?",line.strip(),re.I)]
  if not lines or row.get("audioUrl") or row.get("youtubeAudioReady"):return None
  return source,[{"start":i,"end":i,"text":line} for i,line in enumerate(lines)]
 blocks=article_blocks(notes)
 text=[body for tag,body in blocks if tag in ("p","li") and len(body)>25] or ([re.sub(r"<[^>]+>"," ",notes)] if notes else [])
 if text:return source,[{"start":i,"end":i,"text":body} for i,body in enumerate(text)]
 return None

def save_recap(row,recap):
 url,segments=recap
 save(ROOT/(row["id"]+".json"),{**row,"transcribedAt":nowiso(),"model":"publisher recap","transcriptSource":url,"sourceUrl":url,"status":"machine_transcript_unreviewed","complete":True,"segments":segments})
 row["recapAttempted"]=True
 row["state"]="transcribed"

def batch_recaps(state,now,max_items=4):
 count=0
 rows=[r for r in state["episodes"].values() if r.get("eligible") and not complete(r) and not r.get("recapAttempted") and not (ROOT/(r["id"]+".json")).exists() and in_window(r,now) and (not r.get("retryAfter") or r["retryAfter"]<=now.isoformat())]
 rows.sort(key=lambda r:(not (r.get("source")=="Sports Gambling Podcast" and "12-18-26" in r.get("title","")),r.get("lastAttempt",""),-dt.datetime.fromisoformat(r["publishedAt"]).timestamp()))
 with ThreadPoolExecutor(max_workers=4) as pool:
  for row,result in zip(rows[:max_items],pool.map(written_recap,rows[:max_items])):
   row["recapAttempted"]=True
   if result:save_recap(row,result);count+=1
 save(STATE,state)
 return count

def decode_audio_pyav(url,start,limit):
 # The existing faster-whisper runtime includes PyAV. Feed HTTPS through Python
 # to bypass a crashing standalone FFmpeg network demuxer; decode only requested PCM.
 import av
 import numpy as np
 import contextlib
 remote=str(url).startswith(("http://","https://"))
 req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"}) if remote else None
 with (urllib.request.urlopen(req,timeout=20) if remote else contextlib.nullcontext(str(url))) as source:
  with av.open(source,mode="r") as media:
   resampler=av.AudioResampler(format="flt",layout="mono",rate=16000)
   lo=int(start*16000);hi=int((start+limit)*16000);pos=0;chunks=[]
   for frame in media.decode(audio=0):
    for converted in resampler.resample(frame):
     a=converted.to_ndarray().reshape(-1)
     end=pos+len(a)
     if end>lo and pos<hi:chunks.append(a[max(0,lo-pos):min(len(a),hi-pos)].astype("<f4",copy=False).tobytes())
     pos=end
     if pos>=hi:return b"".join(chunks)
   for converted in resampler.resample(None):
    a=converted.to_ndarray().reshape(-1)
    end=pos+len(a)
    if end>lo and pos<hi:chunks.append(a[max(0,lo-pos):min(len(a),hi-pos)].astype("<f4",copy=False).tobytes())
    pos=end
   return b"".join(chunks)

def stream_audio_chunk(url,start,limit,ffmpeg,tmp):
 import subprocess
 # Decode directly into bounded PCM; avoid a second encoder/decoder and temp MP3.
 original=str(url);url=original
 remote=url.startswith(("http://","https://"))
 if remote:
  req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0","Range":"bytes=0-0"})
  try:
   with urllib.request.urlopen(req,timeout=12) as res:url=res.geturl()
  except Exception:
   # A CDN may reject probe requests while allowing normal media GET.
   pass
 errors=[]
 for attempt in range(2):
  target=url if attempt==0 else original
  options=["-user_agent","SignalResearch/1.0","-reconnect","1","-reconnect_streamed","1","-reconnect_delay_max","5"] if remote else []
  # Input seek is fast; an alternate output seek also works with nonseekable feeds.
  seek=["-ss",str(start)]
  args=[ffmpeg,"-nostdin","-v","error",*options,*(seek if attempt==0 else []),"-i",target,*(seek if attempt else []),"-map","0:a:0","-t",str(limit),"-ac","1","-ar","16000","-f","f32le","pipe:1"]
  try:
   result=subprocess.run(args,capture_output=True,timeout=110 if attempt==0 else 45)
   if result.returncode==0 and (result.stdout or start>0):return result.stdout
   detail=result.stderr.decode("utf-8",errors="replace").strip()[-500:]
   errors.append(f"exit {result.returncode}: {detail or 'no audio output'}")
   if result.returncode==-11:break
  except subprocess.TimeoutExpired:errors.append("audio decode timed out")
 try:
  pcm=decode_audio_pyav(url,start,limit)
  if pcm or start>0:return pcm
  errors.append("PyAV: no audio output")
 except Exception as exc:errors.append("PyAV: "+str(exc)[:160])
 raise RuntimeError("Audio extraction failed: "+"; ".join(errors))

def transcribe(row,on_checkpoint=None,deadline=None,models=None):
 path=ROOT/(row["id"]+".json")
 old=load(path,{})
 published=publisher_transcript(row) if deadline is None else None
 if published:
  save_publisher(row,published)
  return True
 from faster_whisper import WhisperModel
 import subprocess,imageio_ffmpeg,numpy as np
 offset=int(old.get("nextOffset",0))
 if offset<0: raise ValueError("Invalid audio checkpoint offset")
 deadline=deadline if deadline is not None else time.monotonic()+8*60
 text=list(old.get("segments",[]))
 with tempfile.TemporaryDirectory() as tmp:
  # FFmpeg streams and seeks the public enclosure; no full-file download or size rejection.
  audio=row["audioUrl"]
  if not audio and row.get("youtubeAudioReady"):
   target=pathlib.Path(tmp)/"public-audio"
   try:
    if not YT.public_audio(row["youtubeVideoId"],target):raise ValueError()
   except Exception:
    row["youtubeAudioReady"]=False
    row["publisherOnly"]=True
    raise ValueError("Public YouTube audio could not be refreshed") from None
   audio=str(target)
  elif urllib.parse.urlparse(audio).scheme!="https":raise ValueError("HTTPS required")
  models={} if models is None else models
  model=models.get("whisper")
  # One download/model per run; checkpoint every chunk and stop before runner timeout.
  estimate=0
  while time.monotonic()+estimate<deadline:
   tick=time.monotonic()
   start=max(0,offset-OVERLAP)
   limit=CHUNK+(offset-start)
   pcm=stream_audio_chunk(audio,start,limit,imageio_ffmpeg.get_ffmpeg_exe(),pathlib.Path(tmp))
   samples=np.frombuffer(pcm,dtype="<f4").copy()
   duration=samples.size/16000
   if not samples.size and offset==0: raise ValueError("Empty audio")
   if duration>offset-start:
    if model is None: model=WhisperModel("small.en",device="cpu",compute_type="int8",cpu_threads=int(os.environ.get("SIGNAL_AUDIO_THREADS","4")))
    models["whisper"]=model
    segments,_=model.transcribe(samples,language="en",beam_size=3,vad_filter=True,condition_on_previous_text=False)
    for s in segments:
     if s.text.strip() and start+s.end>offset and start+s.start>=offset-0.5:
      text.append({"start":round(start+s.start,2),"end":round(start+s.end,2),"text":s.text.strip(),"avgLogprob":round(s.avg_logprob,3)})
   done=duration<limit-0.2
   if done and not text: raise ValueError("Empty transcript")
   offset+=CHUNK
   save(path,{**row,"transcribedAt":nowiso(),"model":"faster-whisper small.en int8","status":"machine_transcript_unreviewed" if done else "machine_transcript_partial","complete":done,"nextOffset":offset,"segments":text})
   if on_checkpoint:on_checkpoint()
   print("Saved private transcript",row["id"],"complete",done,"segments",len(text),flush=True)
   if done:return True
   estimate=(time.monotonic()-tick)*1.1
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
 started_at=nowiso();started_clock=time.monotonic()
 record_stage(current,"transcription",started_at,"running",method="audio_or_publisher")
 save(STATE,state)
 try:
  done=transcribe(row)
  current["state"]="transcribed" if done else "partial"
  current.pop("retryAfter",None);current.pop("error",None)
  transcript=load(ROOT/(row["id"]+".json"),{})
  record_stage(current,"transcription",started_at,"completed" if done else "partial",nowiso(),int((time.monotonic()-started_clock)*1000),method="publisher" if transcript.get("model")=="publisher transcript" else "audio")
 except Exception as err:
  current["state"]="failed";current["error"]=str(err)[:220]
  current["failureAttempts"]=int(current.get("failureAttempts",0))+1
  current["retryAfter"]=(dt.datetime.now(UTC)+dt.timedelta(minutes=0 if fresh_row(row,dt.datetime.now(UTC)) else min(60,15*current["failureAttempts"]))).isoformat()
  record_stage(current,"transcription",started_at,"failed",nowiso(),int((time.monotonic()-started_clock)*1000),error=str(err)[:220])
  raise
 finally: save(STATE,state)
if __name__=="__main__":main()







