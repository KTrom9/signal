"""Immediate conservative transcript publisher. No AI, odds requests or paid service.
Full transcript review remains mandatory for unsupported and ambiguous language."""
import datetime as dt, hashlib, json, pathlib, re, sys, urllib.parse, urllib.request
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/Detroit")
UTC=dt.timezone.utc
LEAGUES={"NFL":"football/nfl","NCAAF":"football/college-football","NBA":"basketball/nba","NCAAB":"basketball/mens-college-basketball","NHL":"hockey/nhl","MLB":"baseball/mlb"}
SOURCES={"The Daily Juice","Sharp or Square","Kickoff with Boomer and Valenti"}
# Narrow direct, first-person, signed full-game spread declarations only.
# Other markets and indirect language go to the full-review queue, never inferred.
DECLARATION=re.compile(r"^(?:my (?:official |best )?(?:pick|bet|play) is)\s+(?:the\s+)?(.+?)\s+(?:at\s+)?(minus|plus|[+-])\s*(\d{1,2}(?:\.\d+)?)(?:\s*(?:points?))?(?:\s*\(?([+-]\d{3,4})\)?)?(?:\s+because\s+[^.!?]+)?[.!]?$",re.I)
EXCLUDED=re.compile(r"\b(if|unless|maybe|might|would|could|lean|consider|assuming|wait|yesterday|last week|last night|last game|teaser|tease|parlay|first half|second half|quarter|period|prop|alternate|team total|regulation|not|quote|said)\b",re.I)
def norm(s):return re.sub(r"[^a-z0-9]","",str(s).lower())
def iso(s):return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
def sentences(segments):
 # Join contiguous cues belonging to the same speaker; preserve starting timestamp.
 # Split only at sentence boundaries, not decimals. Skip incomplete trailing fragments.
 buf=""; start=0; speaker=None
 for seg in segments:
  raw=str(seg.get("text","")).strip()
  m=re.match(r"^(Speaker\s+\d+):\s*",raw,re.I)
  sp=m.group(1).lower() if m else seg.get("speaker")
  if buf and sp!=speaker:buf=""
  if not buf:start=seg.get("start",0)
  speaker=sp
  if m:raw=raw[m.end():]
  buf=(buf+" "+raw).strip()
  while True:
   m=re.search(r"[.!?](?=\s|$)",buf)
   if not m:break
   end=m.end();sentence=buf[:end].strip();buf=buf[end:].strip()
   yield start,sentence
   start=seg.get("start",start)
  if len(buf)>1600:buf=""
def declarations(episode):
 if episode.get("model")!="publisher transcript" or episode.get("complete") is not True:return []
 found=[]
 rows=list(sentences(episode.get("segments",[])))
 for i,(stamp,s) in enumerate(rows):
  # A condition or correction in the adjacent sentence is not a verified selection.
  context=" ".join(x[1] for x in rows[max(0,i-1):i+2])
  if EXCLUDED.search(context):continue
  m=DECLARATION.fullmatch(s)
  if not m:continue
  name,sign,value,price=m.groups()
  if not re.fullmatch(r"[A-Za-z0-9 .&'’-]{2,60}",name):continue
  line=float(value)*(1 if sign.lower() in ("plus","+") else -1)
  if not 0<abs(line)<=45 or abs(line*2-round(line*2))>1e-9:continue
  p=int(price) if price else None
  if p is not None and abs(p)<100:continue
  found.append({"alias":name,"line":line,"quotedPrice":p,"seconds":max(0,int(stamp))})
 return found
# Broad conversational cues are private review leads, never automatic selections.
# Include nearby context and keep all full transcripts accessible to reviewers.
REVIEW_CUE=re.compile(r"\b(?:give me|i(?:'ll| will) (?:lay|take|play|bet|ride)|i(?:'m| am) (?:taking|playing|betting|laying|going with)|we(?:'re| are) (?:taking|playing|betting|laying|going with)|(?:my|our|the) (?:official |best )?(?:picks?|bets?|plays?|selections?|card)|pick of the day|plays for (?:us|today)|(?:over|under|plus|minus)\s+(?:\d|one\b|two\b|three\b|four\b|five\b|six\b|seven\b|eight\b|nine\b|ten\b))\b",re.I)
def review_leads(episode):
 if episode.get("complete") is not True:return []
 rows=episode.get("segments",[])
 hits=[]
 for i,row in enumerate(rows):
  # Cues can cross segment boundaries; record offsets rather than republishing transcript text.
  phrase=" ".join(str(x.get("text","")) for x in rows[i:i+2])
  if REVIEW_CUE.search(phrase):hits.append(i)
 # Merge overlapping evidence windows without dropping their cue indexes.
 windows=[]
 for i in hits:
  lo=max(0,i-3);hi=min(len(rows)-1,i+4)
  if windows and lo<=windows[-1]["endIndex"]:
   windows[-1]["endIndex"]=max(hi,windows[-1]["endIndex"])
   windows[-1]["cueIndexes"].append(i)
  else:windows.append({"startIndex":lo,"endIndex":hi,"cueIndexes":[i]})
 for w in windows:
  w["startSeconds"]=rows[w["startIndex"]].get("start")
  w["endSeconds"]=rows[w["endIndex"]].get("end")
  w["status"]="candidate_only_context_review_required"
 return windows
def review_window(day,now):
 today=now.astimezone(ET).date()
 return (today-dt.timedelta(days=59)).isoformat()<=day<=today.isoformat()
def schedule(sport,day):
 end=day+dt.timedelta(days=7)
 url="https://site.api.espn.com/apis/site/v2/sports/"+LEAGUES[sport]+"/scoreboard?"+urllib.parse.urlencode({"dates":day.strftime("%Y%m%d")+"-"+end.strftime("%Y%m%d"),"groups":50,"limit":500})
 req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"})
 with urllib.request.urlopen(req,timeout=12) as res:
  raw=res.read(12*1024*1024+1)
  if len(raw)>12*1024*1024:raise ValueError("schedule too large")
 return json.loads(raw).get("events",[]),url
def match(candidate,events,now,published):
 matches=[]
 for sport,e,url in events:
  for comp in e.get("competitions",[]):
   try:
    start=iso(comp.get("date") or e["date"])
    if not published<start<=published+dt.timedelta(days=8):continue
    if comp.get("status",e.get("status",{})).get("type",{}).get("state") not in ("pre","in","post"):continue
    teams=comp["competitors"]
    if len(teams)!=2:continue
    for i,x in enumerate(teams):
     team=x["team"];other=teams[1-i]["team"]
     # Do not use city-only aliases or abbreviations for automatic release.
     names={norm(team.get("displayName",""))}-{""}
     if norm(candidate["alias"]) not in names:continue
     if not team.get("displayName") or not other.get("displayName") or not e.get("id"):continue
     matches.append((sport,str(e["id"]),team["displayName"],other["displayName"],start,url))
   except (KeyError,TypeError,ValueError):continue
 return matches[0] if len(matches)==1 else None
def semantic(p):
 market=str(p.get("market","")).lower()
 return (p.get("source"),p.get("date"),norm(p.get("team","")),norm(p.get("opponent","")),"spreads" if market in ("spread","spreads") else market,p.get("line"))
def merge(data,episode,calls,now):
 source=episode["source"];day=episode["date"];guid=episode["guid"]
 if source not in SOURCES or not review_window(day,now):return False
 # Do not replace or modify an already reviewed episode (including manually verified records).
 previous=next((e for e in data.get("episodes",[]) if e.get("source")==source),None)
 historical=bool(previous and previous.get("date","")>=day)
 allprior=data.get("pendingPicks",[])+data.get("history",[])
 keys={semantic(p) for p in allprior};ids={p.get("id") for p in allprior}
 unique=[]
 for c in calls:
  k=semantic(c)
  if c["id"] in ids or k in keys:continue
  unique.append(c);keys.add(k);ids.add(c["id"])
 if not unique:return False
 if previous and not historical:
  archive=data.setdefault("episodeArchive",[])
  if not any(e.get("source")==source and e.get("date")==previous.get("date") and e.get("url")==previous.get("url") for e in archive):archive.append(previous)
 new={"source":source,"date":day,"guid":guid,"publishedAt":episode["publishedAt"],"title":episode["title"],"url":episode["sourceUrl"],"status":"Explicit declarations published · full episode review pending","summary":"Conservative automatic extraction of explicit, schedule-matched spread declarations. Other selections, speaker attribution and reasoning require full transcript review.","calls":unique}
 if historical:
  if previous.get("guid")==guid:
   previous.setdefault("calls",[]).extend(unique)
  else:
   archive=data.setdefault("episodeArchive",[])
   existing=next((e for e in archive if e.get("guid")==guid),None)
   if existing:existing.setdefault("calls",[]).extend(unique)
   else:archive.append(new)
 else:
  data["episodes"]=[e for e in data.get("episodes",[]) if e.get("source")!=source]+[new]
 data.setdefault("pendingPicks",[]).extend(dict(c,status="pending") for c in unique)
 if not historical:data.setdefault("feedResearch",{})[source]={"checkedAt":now.isoformat(),"episodeGuid":guid,"status":"Initial explicit selections published; full transcript review pending"}
 data["asOf"]=now.isoformat()
 return True
def write_snapshot(root,data):
 root=pathlib.Path(root);path=root/"index.html";html=path.read_text(encoding="utf-8")
 a=html.index("const SEED=")+len("const SEED=");b=html.index("; let d=SEED",a)
 old=json.loads(html[a:b]) # Never overwrite an unrecognized embedded snapshot.
 if old!=json.loads((root/"data.json").read_text(encoding="utf-8")):raise ValueError("Published seed/data mismatch")
 payload=json.dumps(data,ensure_ascii=True,separators=(",",":")).replace("<",r"\u003c")
 (root/"data.json").write_text(json.dumps(data,ensure_ascii=True,indent=2)+"\n",encoding="utf-8")
 path.write_text(html[:a]+payload+html[b:],encoding="utf-8")
def main(root,transcript_root,queue_path):
 root=pathlib.Path(root);queue_path=pathlib.Path(queue_path);now=dt.datetime.now(UTC)
 data=json.loads((root/"data.json").read_text(encoding="utf-8"))
 queue=json.loads(queue_path.read_text(encoding="utf-8")) if queue_path.exists() else {}
 changed=False;cache={}
 for path in sorted(pathlib.Path(transcript_root).glob("*.json")):
  ep=json.loads(path.read_text(encoding="utf-8"));guid=ep.get("guid")
  if not guid or ep.get("source") not in SOURCES or ep.get("complete") is not True:continue
  # Keep every complete episode in the queue for contextual review, including zero matches.
  version=ep.get("transcribedAt")
  active=review_window(ep["date"],now)
  if not active:
   if guid in queue:queue[guid]["activeBackfill"]=False
   continue
  prior=queue.get(guid,{})
  if prior.get("transcriptVersion")==version and prior.get("candidateVersion")==4 and prior.get("autoPrepared",0)>0:
   prior["activeBackfill"]=True
   continue
  item={"source":ep["source"],"date":ep["date"],"title":ep["title"],"transcriptId":path.stem,"transcriptVersion":version,"state":"full_review_required","autoPrepared":0,"reviewedAt":None}
  item["candidateVersion"]=4
  item["activeBackfill"]=True
  item["priority"]=ep.get("priority",0)
  item["reviewLeads"]=review_leads(ep)
  item["reviewLeadCount"]=len(item["reviewLeads"])
  reviewed=(data.get("episodeReviews") or {}).get(guid,{})
  if reviewed.get("transcriptVersion")==version:
   item["state"]="announced_card_reviewed_unresolved" if reviewed.get("unresolved") else "announced_card_reviewed"
   item["verifiedIds"]=reviewed.get("verifiedIds",[])
   item["unresolved"]=reviewed.get("unresolved",[])
  item["declarations"]=declarations(ep)
  item["explicitCandidates"]=len(item["declarations"])
  queue[guid]=item
  candidates=item["declarations"]
  item["explicitCandidates"]=len(candidates)
  if not candidates:continue
  # Search all relevant leagues, so an ambiguous team name never silently selects a sport.
  # NFL-specific episode titles constrain to NFL only when the title contains no other league.
  sports=list(LEAGUES)
  title=ep.get("title","")
  if ep["source"]!="The Daily Juice" and re.search(r"\bNFL\b",title,re.I):sports=["NFL"]
  events=[];failed=False
  for sport in sports:
   key=(sport,ep["date"])
   try:
    if key not in cache:cache[key]=schedule(sport,dt.date.fromisoformat(ep["date"]))
    rows,url=cache[key]
    events.extend((sport,e,url) for e in rows)
   except Exception:
    failed=True
  if failed:
   item["blocker"]="Independent schedule coverage incomplete";continue
  calls=[]
  for c in candidates:
   result=match(c,events,now,iso(ep["publishedAt"]))
   if not result:continue
   sport,event,team,opp,start,url=result
   minute,second=divmod(c["seconds"],60)
   key=hashlib.sha256(f"{guid}|{sport}|{event}|{team}|{c['line']}".encode()).hexdigest()[:20]
   calls.append({"id":"AUTO-"+key,"selection":f"{team} {c['line']:+g}","source":ep["source"],"date":ep["date"],"episodeGuid":guid,"sport":sport,"market":"spreads","team":team,"opponent":opp,"line":c["line"],"gameDate":start.astimezone(ET).date().isoformat(),"startTime":start.isoformat(),"quotedPrice":c["quotedPrice"],"reportedUnits":None,"quotedBookmaker":None,"handicapper":None,"type":"Reported podcast selection","reason":None,"timestamp":f"{minute:02}:{second:02}","sourceUrl":ep["sourceUrl"],"scheduleUrl":url,"eventId":event,"evidenceStatus":"Explicit publisher transcript declaration; independent schedule match; full contextual review pending","provenance":"Publisher transcript; no inferred price, stake, speaker or reasoning"})
  if merge(data,ep,calls,now):
   changed=True;item["autoPrepared"]=len(calls)
 queue_path.parent.mkdir(parents=True,exist_ok=True)
 queue_path.write_text(json.dumps(queue,indent=2)+"\n",encoding="utf-8")
 if changed:write_snapshot(root,data)
 print("Immediate publication snapshot changed:",changed,"; complete episodes queued for review:",len(queue),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
