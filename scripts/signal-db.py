"""Bridge the existing extraction/settlement pipeline to normalized Signal tables.
No provider calls. The service key is only available to the private CI runner.
"""
import datetime as dt, hashlib, importlib.util, json, os, pathlib, sys, time
import urllib.request, urllib.parse, urllib.error

BASE=pathlib.Path(".signal-private")
BASELINE=pathlib.Path(os.environ.get("SIGNAL_BASELINE_PATH","/tmp/signal-db-baseline.json"))
URL=os.environ.get("SIGNAL_SUPABASE_URL","").rstrip("/")
KEY=os.environ.get("SIGNAL_SUPABASE_SERVICE_ROLE_KEY","")
OIDC=os.environ.get("SIGNAL_WORKER_OIDC_TOKEN","")
def get_json(path,params=None,payload=None,method=None):
 if OIDC:
  if not URL.startswith("https://"):raise RuntimeError("Signal database URL missing")
  body={"path":path,"params":params or {},"payload":payload,"method":method or ("POST" if payload is not None else "GET")}
  req=urllib.request.Request(URL+"/functions/v1/signal-worker",headers={"Authorization":"Bearer "+OIDC,"Content-Type":"application/json"},data=json.dumps(body).encode(),method="POST")
  try:
   with urllib.request.urlopen(req,timeout=45) as res:return json.load(res)
  except urllib.error.HTTPError as exc:raise RuntimeError("Signal worker HTTP "+str(exc.code)+" ("+path+")") from None
  except Exception as exc:raise RuntimeError("Signal worker request failed: "+type(exc).__name__) from None
 if not URL.startswith("https://") or not KEY: raise RuntimeError("Signal database credentials missing")
 target=URL+"/rest/v1/"+path
 if params:target+="?"+urllib.parse.urlencode(params)
 headers={"apikey":KEY,"Accept":"application/json","Content-Type":"application/json"}
 if KEY.startswith("eyJ"):headers["Authorization"]="Bearer "+KEY
 if method=="PATCH":headers["Prefer"]="return=representation"
 req=urllib.request.Request(target,headers=headers,data=None if payload is None else json.dumps(payload).encode(),method=method)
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
def podcast_pipeline():
 spec=importlib.util.spec_from_file_location("podcast_pipeline",pathlib.Path(__file__).with_name("transcribe-podcasts.py"))
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
def history_state(data):
 return {p["id"]:{"record":p,"result":str(p.get("result") or "pending").lower()} for p in data.get("history",[])+data.get("pendingPicks",[])}

def hydrate(root):
 root=pathlib.Path(root); data=load(root/"data.json",{})
 current=history_state(data)
 prior=rows("signal_published_picks")
 if not prior:raise RuntimeError("Refusing empty database baseline")
 private={p["id"]:p for p in rows("selections","id,event_id,transcript_id,transcript_version,publication_status")}
 withheld_ids={pid for pid,p in private.items() if p.get("publication_status")=="withheld"}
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
 return withheld_ids

def delta(data,baseline):
 # Only new extracted picks and pending-to-final transitions. Existing finals are immutable.
 items=[]
 for pid,value in history_state(data).items():
  before=baseline["baseline"].get(pid)
  db_result=baseline["db"].get(pid)
  record=value["record"]
  previous=before["record"] if before else {}
  recovered=(
   db_result=="pending"
   and record.get("recoveredMatch")
   and record.get("eventId")
   and record.get("gameDate")
   and any(
    record.get(k)!=previous.get(k)
    for k in ("eventId","gameDate","startTime","sport","market","line","selection","opponent")
   )
  )
  if before is None or recovered or (db_result=="pending" and value["result"] in ("win","loss","push","void")):
   items.append(value["record"])
 return items

def link_delta(data,baseline,inventory,queue):
 episode_ids={ep.get("guid"):eid for eid,ep in inventory.get("episodes",{}).items() if ep.get("guid")}
 links=[]
 for pid,value in history_state(data).items():
  p=value["record"];before=baseline["baseline"].get(pid,{}).get("record",{})
  guid=p.get("episodeGuid")
  if not guid or before.get("episodeGuid") or pid not in baseline["db"]:continue
  if guid not in episode_ids or pid not in queue.get(guid,{}).get("reconciledIds",[]):continue
  if before.get("source")!=p.get("source") or before.get("date")!=p.get("date"):continue
  links.append((pid,episode_ids[guid],p["source"],p["date"]))
 return links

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
 s={"id":p["id"],"source_id":p["source"],"handicapper_id":p.get("handicapper"),"episode_id":episode_id,"event_id":event_id,
 "sport":p.get("sport"),"market":p.get("market"),"selection":p.get("selection"),"team":p.get("team"),"opponent":p.get("opponent"),
 "direction":p.get("direction"),"player":p.get("player"),"selection_date":p.get("date"),"game_date":p.get("gameDate"),"start_time":p.get("startTime"),
 "quoted_line":p.get("line"),"quoted_odds":price,"reported_units":stake,"bookmaker":p.get("quotedBookmaker"),"episode_timestamp":p.get("timestamp"),
 "source_url":p.get("sourceUrl"),"schedule_url":p.get("scheduleUrl"),"reasoning":p.get("reason"),"supporting_quotation":p.get("supportingQuotation"),
 "evidence_status":p.get("evidenceStatus"),"verification_status":"explicit_transcript_schedule_match" if p.get("evidenceStatus")=="Explicit transcript declaration; independent schedule match" else "reported_unverified" if p.get("id","").startswith("REP-") else "legacy_or_provisional",
 "publication_status":"published","source_revision":revision,"source_as_of":now,"provenance":p.get("provenance"),
 "transcript_id":p.get("transcriptId"),"transcript_version":p.get("transcriptVersion"),
 "first_published_at":p.get("firstPublishedAt") or now}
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
   "private_ref":None,"unresolved_count":unresolved if review else None,
   "inventory":{**{k:ep[k] for k in ("retryAfter","publisherRetryAfter","lastAttempt","error") if k in ep},"processingStages":ep.get("processingStages",{})},"review":{**{k:review[k] for k in ("candidateVersion","evaluationComplete","expectedAnnouncedCount","linkedSelectionCount","explicitCandidates","candidateOutcomeCounts","reviewLeadCount","reviewAttempts","lastReviewAttempt","retryAfter","retryReason","deferredPublication") if k in review},"processingStages":review.get("processingStages",{})},"source_revision":revision,"audio_url":ep.get("audioUrl"),"eligible":ep.get("eligible"),"priority":str(ep.get("priority")) if ep.get("priority") is not None else None,
   "last_attempt":review.get("lastReviewAttempt") or ep.get("lastAttempt"),"reviewed_at":review.get("reviewedAt")})
  if OIDC:continue # Vercel retains verified picks and compact processing status, not candidate archives.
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

def confirmed_publications(ids):
 """A batch receipt may exclude an existing withheld ID. Verify public visibility before counting it."""
 ids=sorted(set(ids));confirmed=set()
 for i in range(0,len(ids),100):
  chunk=ids[i:i+100]
  expression="in.("+",".join(json.dumps(x) for x in chunk)+")"
  result=get_json("signal_published_picks",{"select":"id","id":expression,"limit":len(chunk)})
  if not isinstance(result,list):raise RuntimeError("Invalid publication confirmation")
  confirmed.update(x["id"] for x in result if x.get("id") in chunk)
 return confirmed

def persist(root):
 root=pathlib.Path(root);data=load(root/"data.json",{});baseline=load(BASELINE,None)
 if baseline is None:raise RuntimeError("Missing database baseline")
 inventory=load(BASE/"inventory.json",{"episodes":{}});queue=load(BASE/"publication-review.json",{})
 pipeline=podcast_pipeline()
 started_at=dt.datetime.now(dt.timezone.utc).isoformat();started_clock=time.monotonic()
 pipeline.record_stage(inventory,"database_persistence",started_at,"running")
 pipeline.save(BASE/"inventory.json",inventory)
 known={x["episode_id"]:x.get("transcript_version") for x in rows("episode_processing","episode_id,transcript_version","episode_id.asc")}
 revision=os.environ.get("SIGNAL_SOURCE_REVISION") or os.environ.get("GITHUB_SHA","")
 if not revision:raise RuntimeError("Missing source revision")
 known_leads={} if OIDC else {(x["episode_id"],x["candidate_key"]):[x["start_index"],x["end_index"],x["start_seconds"],x["end_seconds"]] for x in rows("extraction_candidates","episode_id,candidate_key,start_index,end_index,start_seconds,end_seconds","episode_id.asc,candidate_key.asc")}
 publication_time=dt.datetime.now(dt.timezone.utc).isoformat()
 batch=build_batch(data,baseline,inventory,queue,revision,publication_time,known,known_leads)
 try:
  receipt=get_json("rpc/signal_ingest_batch",payload={"batch":batch})
  if not isinstance(receipt,dict) or "inserted" not in receipt or "settled" not in receipt:raise RuntimeError("Invalid database receipt")
 except RuntimeError as err:
  completed_at=dt.datetime.now(dt.timezone.utc).isoformat();duration_ms=int((time.monotonic()-started_clock)*1000)
  pipeline.record_stage(inventory,"database_persistence",started_at,"failed",completed_at,duration_ms,error=str(err)[:220])
  inventory["lastDatabasePersistence"]={"startedAt":started_at,"completedAt":completed_at,"durationMs":duration_ms,"status":"failed","error":str(err)[:220]}
  pipeline.save(BASE/"inventory.json",inventory)
  raise
 ingest_completed_at=dt.datetime.now(dt.timezone.utc).isoformat()
 ingest_duration_ms=int((time.monotonic()-started_clock)*1000)
 pipeline.record_stage(inventory,"database_persistence",started_at,"completed",ingest_completed_at,ingest_duration_ms)
 linkage_started_at=dt.datetime.now(dt.timezone.utc).isoformat();linkage_clock=time.monotonic()
 pipeline.record_stage(inventory,"episode_linkage",linkage_started_at,"running")
 reconciled=0
 try:
  for pid,eid,source,day in link_delta(data,baseline,inventory,queue):
   result=get_json("selections",{"id":"eq."+pid,"episode_id":"is.null","source_id":"eq."+source,"selection_date":"eq."+day},{"episode_id":eid},method="PATCH")
   if not isinstance(result,list):raise RuntimeError("Invalid episode linkage receipt")
   reconciled+=len(result)
 except RuntimeError as err:
  completed_at=dt.datetime.now(dt.timezone.utc).isoformat();duration_ms=int((time.monotonic()-linkage_clock)*1000)
  pipeline.record_stage(inventory,"episode_linkage",linkage_started_at,"failed",completed_at,duration_ms,error=str(err)[:220])
  inventory["lastEpisodeLinkage"]={"startedAt":linkage_started_at,"completedAt":completed_at,"durationMs":duration_ms,"status":"failed","error":str(err)[:220]}
  pipeline.save(BASE/"inventory.json",inventory)
  raise
 receipt["reconciled"]=reconciled
 completed_at=dt.datetime.now(dt.timezone.utc).isoformat();duration_ms=int((time.monotonic()-linkage_clock)*1000)
 pipeline.record_stage(inventory,"episode_linkage",linkage_started_at,"completed",completed_at,duration_ms,reconciled=reconciled)
 newly_published={p["selection"]["id"]:p["audit"]["original_record"] for p in batch["picks"] if p["selection"]["id"] not in baseline["db"]}
 published_ids=confirmed_publications(newly_published)
 unconfirmed=set(newly_published)-published_ids
 if unconfirmed:
  print("Publication not confirmed; retained for review:",len(unconfirmed),flush=True)
  receipt["unconfirmed"]=len(unconfirmed)
 newly_published={pid:record for pid,record in newly_published.items() if pid in published_ids}
 for record in data.get("history",[])+data.get("pendingPicks",[]):
  if record.get("id") in published_ids and not record.get("firstPublishedAt"):
   record["firstPublishedAt"]=publication_time
 if published_ids:
  publisher().write_snapshot(root,data)
  for record in newly_published.values():
   guid=record.get("episodeGuid")
   if not guid:continue
   review=queue.get(guid)
   if not review:continue
   prior_stage=review.get("processingStages",{}).get("selection_publication",{})
   pipeline.record_stage(review,"selection_publication",prior_stage.get("startedAt",started_at),"published",completed_at,duration_ms,selectionId=record["id"],firstPublishedAt=publication_time)
  pipeline.save(BASE/"publication-review.json",queue)
 inventory["lastDatabasePersistence"]={"startedAt":started_at,"completedAt":ingest_completed_at,"durationMs":ingest_duration_ms,"status":"completed","receipt":receipt}
 inventory["lastEpisodeLinkage"]={"startedAt":linkage_started_at,"completedAt":completed_at,"durationMs":duration_ms,"status":"completed","reconciled":reconciled}
 pipeline.save(BASE/"inventory.json",inventory)
 print("Signal database ingestion:",json.dumps(receipt),"episodes indexed:",len(batch["episodes"]),"private candidate references:",len(batch["candidates"]))

if __name__=="__main__":
 action,root=sys.argv[1:]
 {"hydrate":hydrate,"persist":persist}[action](root)





