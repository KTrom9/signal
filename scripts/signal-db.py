"""Bridge the existing extraction/settlement pipeline to normalized Signal tables.
No provider calls. The service key is only available to the private CI runner.
"""
import datetime as dt, hashlib, importlib.util, json, os, pathlib, sys
import urllib.request, urllib.parse, urllib.error

BASE=pathlib.Path(".signal-private")
BASELINE=pathlib.Path("/tmp/signal-db-baseline.json")
URL=os.environ.get("SIGNAL_SUPABASE_URL","").rstrip("/")
KEY=os.environ.get("SIGNAL_SUPABASE_SERVICE_ROLE_KEY","")
def get_json(path,params=None,payload=None):
 if not URL.startswith("https://") or not KEY: raise RuntimeError("Signal database credentials missing")
 target=URL+"/rest/v1/"+path
 if params:target+="?"+urllib.parse.urlencode(params)
 headers={"apikey":KEY,"Accept":"application/json","Content-Type":"application/json"}
 if KEY.startswith("eyJ"):headers["Authorization"]="Bearer "+KEY
 req=urllib.request.Request(target,headers=headers,data=None if payload is None else json.dumps(payload).encode())
 try:
  with urllib.request.urlopen(req,timeout=45) as res:return json.load(res)
 except urllib.error.HTTPError as exc:raise RuntimeError("Signal database HTTP "+str(exc.code)+" ("+path.split("/")[0]+")") from None
 except Exception as exc:raise RuntimeError("Signal database request failed: "+type(exc).__name__) from None

def rows(table,select="*",order="id.asc"):
 result=[]
 for offset in range(0,50000,250):
  chunk=get_json(table,{"select":select,"order":order,"offset":offset,"limit":250})
  if not isinstance(chunk,list):raise ValueError("Invalid database page")
  result.extend(chunk)
  if len(chunk)<250:return result
 raise RuntimeError("Database pagination limit reached")

def load(path,default):
 return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
def publisher():
 spec=importlib.util.spec_from_file_location("publisher",pathlib.Path(__file__).with_name("publish-transcript.py"))
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
def history_state(data):
 return {p["id"]:{"record":p,"result":str(p.get("result") or "pending").lower()} for p in data.get("history",[])+data.get("pendingPicks",[])}

def hydrate(root):
 root=pathlib.Path(root); data=load(root/"data.json",{})
 current=history_state(data)
 prior=rows("signal_published_picks")
 if not prior:raise RuntimeError("Refusing empty database baseline")
 private={p["id"]:p for p in rows("selections","id,event_id,transcript_id,transcript_version")}
 db_ids=set()
 for p in prior:
  pid=p["id"];db_ids.add(pid);old=current.get(pid,{});record=dict(old.get("record",{}))
  # A concurrent final GitHub settlement must not regress to pending.
  if p["result"]=="pending" and old.get("result") in ("win","loss","push","void"):continue
  record.update(p);record["result"]=p["result"].title()
  details=private.get(pid,{})
  if details.get("event_id"):record["eventId"]=details["event_id"].split(":",1)[-1]
  for db,public in (("transcript_id","transcriptId"),("transcript_version","transcriptVersion")):
   if details.get(db):record[public]=details[db]
  if isinstance(record.get("quotedPriceRange"),str):
   try:record["quotedPriceRange"]=json.loads(record["quotedPriceRange"])
   except ValueError:record["quotedPriceRange"]=None
  if p["result"]=="pending":record.pop("result",None);record["status"]="pending"
  else:record["status"]="settled"
  current[pid]={"record":record,"result":p["result"]}
 # Refuse to activate against a concurrently published snapshot not yet imported.
 missing=set(current)-db_ids
 if missing:raise RuntimeError('Concurrent GitHub selections need database synchronization: '+str(len(missing)))
 # Preserve the frozen archive as compatibility context, never replace DB finals.
 data["history"]=[x["record"] for x in current.values() if x["result"]!="pending"]
 data["pendingPicks"]=[x["record"] for x in current.values() if x["result"]=="pending"]
 publisher().write_snapshot(root,data)
 BASELINE.write_text(json.dumps({"db":{p["id"]:p["result"] for p in prior},"baseline":history_state(data)}))
 print("Signal database baseline:",len(prior),"published rows")

def delta(data,baseline):
 # Only new extracted picks and pending-to-final transitions. Existing finals are immutable.
 items=[]
 for pid,value in history_state(data).items():
  before=baseline["baseline"].get(pid)
  db_result=baseline["db"].get(pid)
  if before is None or (db_result=="pending" and value["result"] in ("win","loss","push","void")):
   items.append(value["record"])
 return items

def financial(result,price,stake):
 if result not in ("win","loss","push"):return None,None
 simulated=100/110 if result=="win" else -1 if result=="loss" else 0
 actual=None
 if isinstance(price,(int,float)) and not isinstance(price,bool) and abs(price)>=100 and isinstance(stake,(int,float)) and not isinstance(stake,bool) and stake>0:
  actual=stake*(price/100 if price>0 else 100/-price) if result=="win" else -stake if result=="loss" else 0
 return actual,simulated

def pick_payload(p,revision,now,episode_ids):
 result=str(p.get("result") or "pending").lower()
 if result not in ("win","loss","push","pending","void"):raise ValueError("Unknown settlement")
 price=p.get("quotedPrice");stake=p.get("reportedUnits")
 actual,sim=financial(result,price,stake)
 guid=p.get("episodeGuid");episode_id=episode_ids.get(guid)
 event_id=f"{p['sport']}:{p['eventId']}" if p.get("eventId") and p.get("sport") else None
 s={"id":p["id"],"source_id":p["source"],"handicapper_id":None,"episode_id":episode_id,"event_id":event_id,
 "sport":p.get("sport"),"market":p.get("market"),"selection":p.get("selection"),"team":p.get("team"),"opponent":p.get("opponent"),
 "direction":p.get("direction"),"player":p.get("player"),"selection_date":p.get("date"),"game_date":p.get("gameDate"),"start_time":p.get("startTime"),
 "quoted_line":p.get("line"),"quoted_odds":price,"reported_units":stake,"bookmaker":p.get("quotedBookmaker"),"episode_timestamp":p.get("timestamp"),
 "source_url":p.get("sourceUrl"),"schedule_url":p.get("scheduleUrl"),"reasoning":p.get("reason"),"supporting_quotation":p.get("supportingQuotation"),
 "evidence_status":p.get("evidenceStatus"),"verification_status":"explicit_transcript_schedule_match" if p.get("evidenceStatus")=="Explicit transcript declaration; independent schedule match" else "legacy_or_provisional",
 "publication_status":"published","source_revision":revision,"source_as_of":now,"provenance":p.get("provenance"),
 "transcript_id":p.get("transcriptId"),"transcript_version":p.get("transcriptVersion")}
 # Existing attribution stays in the existing selection; new automatic declarations never infer a speaker.
 g={"selection_id":p["id"],"result":result,"score":p.get("score"),"opponent_score":p.get("opponentScore"),"observed":p.get("observed"),
 "settled_date":p.get("settledDate"),"verification_url":p.get("scoreUrl"),"actual_units":actual,"simulated_units":sim,
 "simulation_basis":"1 unit risk at -110" if sim is not None else None,"source_revision":revision,"source_as_of":now}
 ev={"id":event_id,"sport":p.get("sport"),"game_date":p.get("gameDate"),"start_time":p.get("startTime"),"teams":[p["team"],p["opponent"]] if p.get("team") and p.get("opponent") else None,"verification_url":p.get("scheduleUrl")}
 return {"selection":s,"result":g,"event":ev,"audit":{"selection_id":p["id"],"original_record":p,"source_revision":revision,"source_as_of":now}}

def build_batch(data,baseline,inventory,queue,revision,now,known_versions,known_leads=None):
 known_leads=known_leads or {}
 batch={"episodes":[],"processing":[],"candidates":[],"cues":[],"picks":[]}
 items=delta(data,baseline);published={p.get("episodeGuid") for p in data.get("history",[])+data.get("pendingPicks",[]) if p.get("episodeGuid")}
 episode_ids={}
 for eid,ep in inventory.get("episodes",{}).items():
  guid=ep.get("guid")
  if not guid:continue
  episode_ids[guid]=eid
  review=queue.get(guid,{})
  version=review.get("transcriptVersion")
  batch["episodes"].append({"id":eid,"guid":guid,"source_id":ep["source"],"title":ep.get("title"),"published_at":ep.get("publishedAt"),"episode_date":ep.get("date"),"url":ep.get("sourceUrl"),"published":guid in published})
  tid=review.get("transcriptId")
  unresolved=sum(len(review.get(k,[])) for k in ("unresolved","unresolvedCandidates","conflictingCandidates"))
  batch["processing"].append({"episode_id":eid,"transcript_status":ep.get("state"),"review_status":review.get("state"),"transcript_id":tid,"transcript_version":version,
   "private_ref":"signal-transcripts:.signal-private/transcripts/"+tid+".json" if tid else None,"unresolved_count":unresolved if review else None,
   "inventory":{},"review":{},"source_revision":revision,"audio_url":ep.get("audioUrl"),"eligible":ep.get("eligible"),"priority":str(ep.get("priority")) if ep.get("priority") is not None else None,
   "last_attempt":ep.get("lastAttempt"),"reviewed_at":review.get("reviewedAt")})
  for i,lead in enumerate(review.get("reviewLeads",[]),1):
   ck=f"lead:{i}"
   prior_lead=known_leads.get((eid,ck))
   coords=[lead.get('startIndex'),lead.get('endIndex'),lead.get('startSeconds'),lead.get('endSeconds')]
   if prior_lead is not None and prior_lead!=coords:
    ck+=':'+hashlib.sha256(json.dumps(coords).encode()).hexdigest()[:12]
   batch["candidates"].append({"episode_id":eid,"candidate_key":ck,"start_index":lead.get("startIndex"),"end_index":lead.get("endIndex"),"start_seconds":lead.get("startSeconds"),"end_seconds":lead.get("endSeconds"),"status":lead.get("status") or "candidate_only_context_review_required","note":None})
   for cue in lead.get("cueIndexes",[]):batch["cues"].append({"episode_id":eid,"candidate_key":ck,"cue_index":cue})
  for group in ("unresolved","unresolvedCandidates","conflictingCandidates"):
   for c in review.get(group,[]):
    item=c if isinstance(c,dict) else {"note":str(c)}
    key=group+":"+hashlib.sha256(json.dumps(item,sort_keys=True).encode()).hexdigest()[:24]
    batch["candidates"].append({"episode_id":eid,"candidate_key":key,"start_index":item.get("startIndex"),"end_index":item.get("endIndex"),"start_seconds":item.get("startSeconds"),"end_seconds":item.get("endSeconds"),"status":"candidate_only_context_review_required","note":group+"; inspect the private publication-review record"})
 for p in items:batch["picks"].append(pick_payload(p,revision,now,episode_ids))
 return batch

def validate_batch(batch,baseline):
 seen=set()
 for entry in batch["picks"]:
  s,g,ev=entry["selection"],entry["result"],entry["event"]
  pid=s["id"]
  if not pid or pid in seen or g["selection_id"]!=pid:raise ValueError("duplicate or mismatched batch ID")
  seen.add(pid)
  if pid not in baseline["db"]:
   if s["verification_status"]!="explicit_transcript_schedule_match" or not all(s.get(k) for k in ("event_id","episode_id","team","opponent","schedule_url","supporting_quotation","game_date","start_time")):
    raise ValueError("new record missing verified identity")
   if ev["id"]!=s["event_id"] or s["team"]==s["opponent"]:raise ValueError("invalid event identity")
  if g["result"]!="pending" and (not g["verification_url"] or not g["settled_date"] or (g["result"]!="void" and (g["score"] is None or g["opponent_score"] is None))):
   raise ValueError("settlement evidence missing")
def confirm_publication(batch,baseline,after):
 current={p["id"]:p for p in after}
 expected={k:v for k,v in baseline["db"].items() if v!="pending"}
 expected.update({x["selection"]["id"]:x["result"]["result"] for x in batch["picks"]})
 for pid,status in expected.items():
  if pid not in current or current[pid]["result"]!=status:raise RuntimeError("database readback mismatch: "+pid)
 return {"verified_records":len(expected),"published_records":len(current)}
def persist(root):
 root=pathlib.Path(root);data=load(root/"data.json",{});baseline=load(BASELINE,None)
 if baseline is None:raise RuntimeError("Missing database baseline")
 inventory=load(BASE/"inventory.json",{"episodes":{}});queue=load(BASE/"publication-review.json",{})
 known={x["episode_id"]:x.get("transcript_version") for x in rows("episode_processing","episode_id,transcript_version","episode_id.asc")}
 revision=os.environ.get("GITHUB_SHA","")
 if not revision:raise RuntimeError("Missing source revision")
 known_leads={(x["episode_id"],x["candidate_key"]):[x["start_index"],x["end_index"],x["start_seconds"],x["end_seconds"]] for x in rows("extraction_candidates","episode_id,candidate_key,start_index,end_index,start_seconds,end_seconds","episode_id.asc,candidate_key.asc")}
 batch=build_batch(data,baseline,inventory,queue,revision,dt.datetime.now(dt.timezone.utc).isoformat(),known,known_leads)
 validate_batch(batch,baseline)
 receipt=get_json("rpc/signal_ingest_batch",payload={"batch":batch})
 if not isinstance(receipt,dict) or "inserted" not in receipt or "settled" not in receipt:raise RuntimeError("Invalid database receipt")
 proof=confirm_publication(batch,baseline,rows("signal_published_picks","id,result"))
 (BASE/"publication-receipt.json").write_text(json.dumps(dict(proof,receipt=receipt,source_revision=revision),indent=2)+"\n")
 print("Signal database ingestion:",json.dumps(receipt),"readback:",json.dumps(proof),"episodes indexed:",len(batch["episodes"]),"private candidate references:",len(batch["candidates"]))

if __name__=="__main__":
 action,root=sys.argv[1:]
 {"hydrate":hydrate,"persist":persist}[action](root)
