"""Single Vercel worker using the existing discovery, publication and grading modules.
The database is the durable queue. Only incomplete/retry work can retain temporary text.
"""
import re, datetime as dt, importlib.util, json, os, pathlib, shutil, subprocess, sys, tempfile, time, uuid
from zoneinfo import ZoneInfo

HERE=pathlib.Path(__file__).resolve().parent
TRANSCRIPT_TTL=dt.timedelta(hours=48)
def module(name,filename):
 spec=importlib.util.spec_from_file_location(name,HERE/filename)
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def reset_publication_snapshot(snapshot,seed_root):
 """Each pass starts from the immutable deployment seed; Supabase supplies durable picks."""
 for name in ("data.json","index.html"):shutil.copyfile(seed_root/name,snapshot/name)

def in_lane(ep,now,lane,p):
 return p.in_window(ep,now) and (p.fresh_row(ep,now)==(lane=="fresh"))

def compact_review(item):
 keys=("state","evaluationComplete","expectedAnnouncedCount","linkedSelectionCount","explicitCandidates","candidateOutcomeCounts","reviewLeadCount","reviewAttempts","lastReviewAttempt","retryAfter","retryReason","recoveryStatus","blockedReassessmentAfter","blockedReassessmentCount","deferredPublication","transcriptId","transcriptVersion","candidateVersion","contextRevision","registeredPodcastRevision","attributionRevision","autoVerifiedIds","reconciledIds","reviewedAt","processingStages","scheduleErrors","unresolvedCandidates","conflictingCandidates","unresolved")
 return {k:item[k] for k in keys if k in item}

def finish_episode(ep,item,picks,now):
 """Finish evaluated text after verified picks persist; retain unresolved evidence only."""
 if not item.get("evaluationComplete"):return False
 linked={x["id"] for x in picks if x.get("episodeGuid")==ep.get("guid")}
 ids=set(item.get("autoVerifiedIds",[]))|set(item.get("reconciledIds",[]))
 if not ids<=linked:return False
 # A genuine provider failure is retryable; ambiguous commentary is not.
 if item.get("scheduleErrors") or item.get("blocker"):return False
 unresolved=sum(len(item.get(k,[])) for k in ("unresolvedCandidates","conflictingCandidates","unresolved"))
 if unresolved:
  item["recoveryStatus"]="unresolved_evidence_retained"
  item["retryReason"]="unresolved_evidence_retained"
 for key in ("retryAfter","blockedReassessmentAfter","blockedReassessmentCount"):
  item.pop(key,None)
 for key in ("retryAfter","publisherRetryAfter"):
  ep.pop(key,None)
 ep["state"]="transcribed"

 ep["processingComplete"]=True
 ep["completedAt"]=now.isoformat()
 item["state"]="full_review_complete"
 item["reviewedAt"]=now.isoformat()
 item["linkedSelectionCount"]=len(linked)
 return True

def expire_cached_transcripts(state,queue,root,now):
 """Delete terminal and orphan text immediately; expire dormant retry text after 48 hours."""
 removed=0
 for path in root.glob("*.json"):
  ep=state["episodes"].get(path.stem)
  if not ep or ep.get("processingComplete"):
   path.unlink();removed+=1;continue
  raw=json.loads(path.read_text(encoding="utf-8"))
  created=None
  for stamp in (raw.get("transcribedAt"),raw.get("cacheObservedAt")):
   try:
    candidate=dt.datetime.fromisoformat(str(stamp).replace("Z","+00:00"))
    if candidate.tzinfo is not None and candidate<=now:
     created=candidate;break
   except (TypeError,ValueError):pass
  if created is None:
   # Persist a stable first-observed time for legacy missing/invalid timestamps.
   raw["cacheObservedAt"]=now.isoformat()
   path.write_text(json.dumps(raw),encoding="utf-8");continue
  if now-created>=TRANSCRIPT_TTL:
   path.unlink();removed+=1
   # Keep the episode and unresolved review; retrieval can resume if due.
   ep["state"]="queued"
   ep.pop("recapAttempted",None)
 return removed

def checkpoint_after_receipt(state,queue,root,picks,now):
 """Retain only the metadata of evaluated episodes. Unfinished media stays temporary."""
 for ep in state["episodes"].values():
  path=root/(ep["id"]+".json")
  if not path.exists():continue
  raw=json.loads(path.read_text(encoding="utf-8"))
  item=queue.get(ep.get("guid"),{})
  if not raw.get("complete") or not item.get("evaluationComplete"):continue
  if raw.get("model")=="publisher recap" and ep.get("youtubeVideoId"):
   # A description without an accepted selection is not a reviewed video.
   if not item.get("linkedSelectionCount") and not item.get("autoVerifiedIds"):
    ep.update(state="retrieval_failed",recapAttempted=True)
    path.unlink()
    queue[ep["guid"]]=compact_review(item)
    continue
  # Show notes are not a complete episode. Zero declarations from a recap
  # must fall through to the original audio, not be recorded as a no-pick result.
  linked=any(x.get("episodeGuid")==ep.get("guid") for x in picks)
  if raw.get("model")=="publisher recap" and ep.get("audioUrl","").startswith("https://"):
   ep["state"]="review_pending"
   item["state"]="full_review_required"
   item["retryReason"]="recap_missing_selections"
   if ep.get("audioUrl","").startswith("https://"):
    ep.update(eligible=True,publisherOnly=False,recapAttempted=True,recapAudioRequired=True,state="queued")
    for key in ("processingComplete","completedAt","retryAfter","publisherRetryAfter"):ep.pop(key,None)
    # Publication was already persisted. Do not pass show-note segments to
    # the audio transcriber as a partial audio checkpoint.
    path.unlink()
   queue[ep["guid"]]=compact_review(item)
   continue
  terminal=finish_episode(ep,item,picks,now)
  if terminal:
   ep["completionEvidence"]=raw.get("model","unknown")
   ep.pop("recapAudioRequired",None)
  if not terminal:
   ep["state"]="review_pending"
   # A retry obtains the original evidence again. No long-term text archive.
   ep["retryAfter"]=now.isoformat() if raw.get("model")=="publisher recap" else item.get("retryAfter") or now.isoformat()
   ep["publisherRetryAfter"]=ep["retryAfter"]
  queue[ep["guid"]]=compact_review(item)
  if terminal:path.unlink()
 return {"inventory":state,"reviews":queue,"transcripts":{f.stem:json.loads(f.read_text(encoding="utf-8")) for f in root.glob("*.json")}}

REPAIR_EPISODES={"84e15231fe8cb058438de468","8eb743c5606fd6188caed2e6","6573b548c2f87839e580f9da"}
MAX_AUDIO_ATTEMPTS=5

def record_audio_failure(row,error,now):
 row["failureAttempts"]=int(row.get("failureAttempts",0))+1
 row["state"]="queued"
 row["error"]=str(error)[:220]
 row["eligible"]=bool(row.get("audioUrl","").startswith("https://") or row.get("transcriptLinks"))
 if row["failureAttempts"]>=MAX_AUDIO_ATTEMPTS:
  row.update(eligible=False,state="audio_unavailable")
  row.pop("retryAfter",None)
  return True
 row["retryAfter"]=(now+dt.timedelta(minutes=15*row["failureAttempts"])).isoformat()
 return False


def requeue_targeted(state,queue):
 for ep in state["episodes"].values():
  if ep.get("processingComplete"):
   continue
  if ep.get("failureAttempts",0)>=MAX_AUDIO_ATTEMPTS:
   ep.update(eligible=False,state="audio_unavailable")
   continue
  if ep.get("targetedRecoveryRevision",0)<3 and not ep.get("failureAttempts"):
   ep.update(targetedRecoveryRevision=3)
   if ep.get("error") or ep.get("retryAfter"):
    ep["state"]="queued"
    ep.pop("recapAttempted",None)
  audio=ep.get("audioUrl","").startswith("https://") or bool(ep.get("youtubeAudioReady"))
  if audio or ep.get("transcriptLinks"):
   ep["eligible"]=True
   ep["publisherOnly"]=not audio or bool(ep.get("metadataOnly") and ep.get("transcriptLinks") and not ep.get("publisherAttempts"))
  if ep.get("failureAttempts"):continue
  for key in ("retryAfter","publisherRetryAfter","retrievalBlocker"):
   if key=="publisherRetryAfter" and ep.get("youtubeVideoId"):continue
   ep.pop(key,None)
  review=queue.get(ep.get("guid"),{})
  for key in ("retryAfter","blockedReassessmentAfter","blockedReassessmentCount"):
   review.pop(key,None)
  if review.get("recoveryStatus") in ("blocked_retry_exhausted","temporarily_blocked"):
   review.pop("recoveryStatus",None)


def requeue_quality_repair(ep,record,review,bad_guids,version):
 """One targeted re-review per extraction revision; never re-run good history."""
 stored=record.get("review") or {}
 # A partial receipt must survive discovery and lane changes.
 if ep.get("qualityRepairRevision")==version and not ep.get("processingComplete"):return True
 if stored.get("candidateVersion")==version or (review.get("candidateVersion")==version and ep.get("processingComplete")):return False
 if not record.get("worker_completed_at"):return False
 if ep.get("qualityRepairRevision")==version:return not ep.get("processingComplete")
 zero_picks=stored.get("linkedSelectionCount",stored.get("explicitCandidates"))==0 and re.search(r"\b(?:best bets|morning bets|daily picks|prop bets)\b",ep.get("title",""),re.I)
 if not (record.get("unresolved_count") or ep.get("guid") in bad_guids or zero_picks):return False
 if not (ep.get("audioUrl","").startswith("https://") or ep.get("transcriptLinks") or ep.get("youtubeVideoId")):return False
 ep.update(qualityRepairRevision=version,eligible=True,publisherOnly=not ep.get("audioUrl","").startswith("https://"),state="queued")
 for k in ("processingComplete","completedAt","retryAfter","publisherRetryAfter","publisherBlocked","recapAttempted","publisherAttempts","failureAttempts"):
  ep.pop(k,None)
 # Retry original source evidence, not the already discarded transcript.
 return True

def audio_candidates(state,p,now,lane):
 return [ep for ep in state["episodes"].values() if in_lane(ep,now,lane,p) and ep.get("eligible") and not ep.get("publisherOnly") and not p.complete(ep) and (ep.get("audioUrl","").startswith("https://") or ep.get("youtubeAudioReady")) and (not ep.get("retryAfter") or ep["retryAfter"]<=now.isoformat())]

def audio_threads():
 # Affinity reflects the CPUs allocated to this process, not the host count.
 try: available=len(os.sched_getaffinity(0))
 except AttributeError: available=os.cpu_count() or 1
 return max(1,min(available,int(os.environ.get("SIGNAL_SANDBOX_VCPUS","1"))))

def process(lane,phase="all"):
 # Isolate all worker files in an ephemeral directory. No Git checkout, commits or archives.
 os.environ["SIGNAL_WORKER_MODE"]="vercel"
 os.environ["SIGNAL_FRESH_ONLY"]="true" if lane=="fresh" else "false"
 os.environ["SIGNAL_RECOVERY_SECONDS"]="75"
 os.environ["SIGNAL_AUDIO_CHUNK_SECONDS"]="90"
 os.environ["SIGNAL_HTTP_TIMEOUT"]="15"
 os.environ["SIGNAL_AUDIO_THREADS"]=str(audio_threads())
 started=time.monotonic()
 budget=max(30,min(220,int(os.environ.get("SIGNAL_WORKER_BUDGET_SECONDS","220"))))
 now=dt.datetime.now(dt.timezone.utc)
 with tempfile.TemporaryDirectory(prefix="signal-worker-") as work:
  old=os.getcwd();os.chdir(work)
  grader=None
  try:
   os.environ["SIGNAL_BASELINE_PATH"]=str(pathlib.Path(work)/"baseline.json")
   db=module("db","signal-db.py");p=module("podcast","transcribe-podcasts.py");pub=module("publisher","publish-transcript.py")
   lease=str(uuid.uuid4())
   saved=db.get_json("rpc/signal_worker_claim",payload={"p_lane":lane,"p_lease":lease})
   if saved is None:print("Worker already running",lane);return {"audioRequired":False,"status":"busy"}
   # Start grading only after acquiring the fresh lease; overlapping dispatches
   # cannot launch another grader. It remains isolated from podcast processing.
   if lane=="fresh" and phase!="audio":
    try:grader=subprocess.Popen([sys.executable,str(HERE/"signal-worker.py"),"grade"])
    except OSError as exc:print("Signal grading launch failed",type(exc).__name__,flush=True)
   root=p.ROOT;root.mkdir(parents=True,exist_ok=True)
   state=saved.get("inventory") or {"episodes":{},"sources":{},"lastAttempt":{}}
   queue=saved.get("reviews") or {}
   p.save(p.STATE,state)
   for key,value in saved.get("transcripts",{}).items():
    if key.isalnum() and len(key)<=80 and key in state["episodes"]:p.save(root/(key+".json"),value)
   qpath=p.BASE/"publication-review.json";p.save(qpath,queue)
   receipt=None
   def checkpoint(finish=False):
    state_now=p.load(p.STATE,state);queue_now=p.load(qpath,queue)
    value={"inventory":state_now,"reviews":queue_now,"transcripts":{f.stem:json.loads(f.read_text(encoding="utf-8")) for f in root.glob("*.json")}}
    rpc="rpc/signal_worker_finish" if finish else "rpc/signal_worker_save"
    if not db.get_json(rpc,payload={"p_lane":lane,"p_lease":lease,"p_state":value}):raise RuntimeError("Worker lease expired")
   try:
    # Purge stale media before any provider calls, including on a discovery failure.
    # Save the cleanup under the existing lease before doing further work.
    if any(root.glob("*.json")):
     expired=expire_cached_transcripts(state,queue,root,now)
     if expired:print("Expired temporary transcripts",expired,lane)
     p.save(p.STATE,state)
     checkpoint()

    # Onboarding shares the existing worker cadence.
    # Failure must never interrupt normal podcast ingestion.
    if lane == "fresh" and phase!="audio":
     try:
      onboarding=module("onboarding_runner","onboarding-runner.py")
      discovery=module("onboarding_discovery","onboarding-discovery.py")
      onboarding_state=module("onboarding_state","source-onboarding.py")
      print("Source onboarding: checking queue", flush=True)
      onboarding.run(db,discovery,onboarding_state)
      print("Source onboarding: queue check finished", flush=True)
     except Exception as exc:
      print("Onboarding deferred",type(exc).__name__,str(exc)[:220])

    # Podcast discovery and all backlog work share one authoritative registry.
    podcast_sources=db.get_json("signal_retrieval_sources",{"select":"id,display_name,feed_url,config","platform":"eq.Podcast","enabled":"eq.true","limit":100})
    if not isinstance(podcast_sources,list) or not podcast_sources:raise RuntimeError("Active podcast registry is empty")
    p.configure_registered(podcast_sources,authoritative=True)
    if not p.FEEDS:raise RuntimeError("Active podcast registry has no valid feeds")
    if lane=="archive" and phase!="audio":
     # Refresh the historical feed inventory so an episode moving out of
     # the fresh lane is not lost to a conditional 304 response.
     for source in state["sources"].values():source.pop("validators",None)
     p.save(p.STATE,state)
    if phase!="audio":p.discover(now,fresh_only=lane=="fresh")
    state=p.load(p.STATE,{})
    state["episodes"]={key:ep for key,ep in state["episodes"].items() if in_lane(ep,now,lane,p) and ep.get("source") in p.FEEDS}
    # Only inspect processing records for active lane inventory, not all history.
    known={}
    ids=list(state["episodes"])
    for i in range(0,len(ids),100):
     chunk=ids[i:i+100]
     for record in db.get_json("episode_processing",{"select":"episode_id,worker_completed_at,unresolved_count,review","episode_id":"in.("+",".join(json.dumps(x) for x in chunk)+")","limit":len(chunk)}):
      known[record["episode_id"]]=record
    completed={eid for eid,row in known.items() if row.get("worker_completed_at")}
    # Read recent unresolved publication rows once per lane, not each episode.
    candidates=[ep for eid,ep in state["episodes"].items() if eid in completed and not ep.get("qualityRepairChecked")==pub.RECOVERY_VERSION and (known[eid].get("review") or {}).get("candidateVersion")!=pub.RECOVERY_VERSION]
    bad_guids=set()
    if phase!="audio" and candidates:
     for i in range(0,len(candidates),100):
      guids=[ep["guid"] for ep in candidates[i:i+100] if ep.get("guid")]
      if not guids:continue
      rows=db.get_json("signal_published_picks",{"select":"episodeGuid,gameDate,market,line","episodeGuid":"in.("+",".join(json.dumps(g) for g in guids)+")","result":"eq.pending","limit":1000})
      bad_guids.update(r["episodeGuid"] for r in rows if not r.get("gameDate") or r.get("market") in ("side","prediction market") or (r.get("market") in ("spreads","totals","team total") and r.get("line") is None))
    for eid,ep in state["episodes"].items():
     if eid not in completed:continue
     repair=phase!="audio" and requeue_quality_repair(ep,known[eid],queue.get(ep.get("guid"),{}),bad_guids,pub.RECOVERY_VERSION)
     if phase!="audio":ep["qualityRepairChecked"]=pub.RECOVERY_VERSION
     if repair and queue.get(ep.get("guid"),{}).get("candidateVersion")!=pub.RECOVERY_VERSION:queue.pop(ep.get("guid"),None)
     if repair or (ep.get("qualityRepairRevision")==pub.RECOVERY_VERSION and not ep.get("processingComplete")):continue
     if not (ep.get("marketRepairRevision")==1 and not ep.get("processingComplete")):
      ep["processingComplete"]=True
      ep["state"]="transcribed"
    # Keep verified history in Supabase; only recent actionable inventory stays in the worker.
    queue={ep["guid"]:queue[ep["guid"]] for ep in state["episodes"].values() if ep.get("guid") in queue}
    for path in root.glob("*.json"):
     if path.stem not in state["episodes"]:path.unlink()
    expired=expire_cached_transcripts(state,queue,root,now)
    if expired:print('Expired temporary transcripts',expired,lane)
    p.save(p.STATE,state);p.save(qpath,queue)
    if phase!="audio":requeue_targeted(state,queue)
    p.save(p.STATE,state);p.save(qpath,queue)
    checkpoint()
    eligible=[ep for ep in state["episodes"].values() if ep.get("eligible") and not p.complete(ep) and (not ep.get("retryAfter") or ep["retryAfter"]<=now.isoformat())]
    # Only obtain text for new/due work. Existing partial transcripts are resumed.
    if phase!="audio" and eligible and time.monotonic()-started<min(95,budget-35):
     p.batch_publisher(state,now,max_items=len(state["episodes"]),fresh_only=lane=="fresh",deadline=started+budget-35)
    state=p.load(p.STATE,state)
    # Persist ready text before any slower recap fetch.
    checkpoint()
    # Publish text first so audio cannot delay it.
    snapshot=pathlib.Path("snapshot");snapshot.mkdir()
    def publish():
     os.environ["SIGNAL_RECOVERY_SECONDS"]=str(max(1,min(75,int(started+budget-time.monotonic()))))
     reset_publication_snapshot(snapshot,HERE.parent)
     withheld_ids=db.hydrate(snapshot)
     pub.main(snapshot,root,qpath,withheld_ids=withheld_ids)
     db.persist(snapshot)
     return p.load(snapshot/"data.json",{})
    published_early=False
    if phase!="audio" and eligible and any(p.complete(x) and not x.get("processingComplete") for x in state["episodes"].values()) and any(ep.get("eligible") and not p.complete(ep) and not ep.get("recapAttempted") for ep in state["episodes"].values()):
     publish();published_early=True
     state=p.load(p.STATE,state)
     checkpoint()
    recaps=p.batch_recaps(state,now,max_items=len(state["episodes"])) if phase!="audio" and eligible and time.monotonic()<started+budget-30 else 0
    # Already indexed and terminal inventory needs no full publication snapshot.
    needs_publication=any(pub.retained_matchups(state["episodes"],queue,now)) or any(root.glob("*.json")) or any(eid not in known or not ep.get("processingComplete") for eid,ep in state["episodes"].items())
    if phase!="audio" and ((needs_publication and not published_early) or recaps):
     publish()
    state=p.load(p.STATE,state);queue=p.load(qpath,queue)
    if any(root.glob("*.json")) and phase!="audio":
     data_picks=db.rows("signal_published_picks","id,episodeGuid","id.asc")
     receipt=checkpoint_after_receipt(state,queue,root,data_picks,now)
     p.save(p.STATE,state);p.save(qpath,queue)
     checkpoint()
    # Rebuild after publication: a reviewed recap can now be due for audio
    # in the same invocation; don't reuse the pre-publication candidate list.
    audio=audio_candidates(state,p,now,lane)
    row=p.choose_next(audio,state,now,lambda r:(root/(r["id"]+".json")).exists())
    if phase!="text" and row and time.monotonic()-started<min(160,budget-55):
     # Download dependencies only on audio work. The worker uses a private temporary path.
     dep=pathlib.Path(work)/"deps"
     subprocess.run([sys.executable,"-m","pip","install","--disable-pip-version-check","--quiet","--target",str(dep),"faster-whisper==1.2.1","imageio-ffmpeg==0.6.0"],check=True,timeout=60)
     sys.path.insert(0,str(dep))
     models={}
     while row and time.monotonic()<started+min(195,budget-25):
      audio=[candidate for candidate in audio if candidate["id"]!=row["id"]]
      try:
       row=state["episodes"][row["id"]]
       row["lastAttempt"]=now.isoformat()
       state.setdefault("lastAttempt",{})[row["source"]]=row["lastAttempt"]
       p.save(p.STATE,state)
       done=p.transcribe(row,on_checkpoint=checkpoint,deadline=started+min(195,budget-25),models=models);row.pop("error",None);row.pop("failureAttempts",None);row["state"]="transcribed" if done else "partial"
       row.pop("retryAfter",None)
      except Exception as exc:
       record_audio_failure(row,exc,now)
       print("Audio retry",type(exc).__name__,str(exc)[:220])
      p.save(p.STATE,state)
      checkpoint()
      publish();state=p.load(p.STATE,state);queue=p.load(qpath,queue)
      receipt=checkpoint_after_receipt(state,queue,root,db.rows("signal_published_picks","id,episodeGuid","id.asc"),now)
      p.save(p.STATE,state);p.save(qpath,queue)
      checkpoint()
      row=p.choose_next(audio,state,now,lambda r:(root/(r["id"]+".json")).exists())
    if lane=="fresh":
     health=module("health","podcast-health.py");health.p.FEEDS=p.FEEDS;health.p.REGISTERED=p.REGISTERED
     for status in health.health(state,queue,db.get_json("signal_published_picks",{"select":"id,source,date,episodeGuid,verificationStatus","date":"eq."+now.astimezone(ZoneInfo("America/Detroit")).date().isoformat()}),now,root=root):
      db.get_json("signal_podcast_health",{"source":"eq."+status["source"]},status,method="PATCH")
    print("Signal worker complete",lane,"episodes",len(state["episodes"]),"temporary transcripts",len(list(root.glob("*.json"))))
    return {"audioRequired":bool(row),"status":"complete","episodes":len(state["episodes"]),"publicationWork":needs_publication}
   finally:
    # No complete text is deleted until the existing ingestion RPC returns a receipt.
    checkpoint(finish=True)
    try:
     db.get_json("rpc/signal_onboarding_reconcile",payload={})
    except Exception as exc:
     print("Onboarding progress deferred",str(exc)[:200])
  finally:
   os.chdir(old)
   if grader is not None:
    code=grader.wait()
    if code:print("Signal grading retry",code,flush=True)

def grade_pending():
 # Separate process and snapshot: no podcast lease, transcript work or shared files.
 with tempfile.TemporaryDirectory(prefix="signal-grading-") as work:
  old=os.getcwd();os.chdir(work)
  try:
   os.environ["SIGNAL_BASELINE_PATH"]=str(pathlib.Path(work)/"baseline.json")
   db=module("db","signal-db.py")
   if not db.get_json("signal_published_picks",{"select":"id","result":"eq.pending","limit":1}):
    print("No pending selections to grade");return
   scoring=module("scoring","score-candidates.py")
   snapshot=pathlib.Path("snapshot");snapshot.mkdir()
   for name in ("data.json","index.html"):shutil.copyfile(HERE.parent/name,snapshot/name)
   db.hydrate(snapshot)
   floor=(dt.datetime.now(ZoneInfo("America/Detroit")).date()-dt.timedelta(days=6)).isoformat()
   titles={}
   try:
    titles={e["guid"]:e.get("title") or "" for e in db.get_json("episodes",{"select":"guid,title","episode_date":"gte."+floor,"limit":1000})}
   except Exception as exc:print("Episode date context unavailable",type(exc).__name__)
   if scoring.main(snapshot/"data.json",titles):db.persist(snapshot)
  finally:os.chdir(old)

def run_lane(lane,phase="all"):
 return process(lane,phase)

if __name__=="__main__":
 if len(sys.argv) not in (2,3) or sys.argv[1] not in ("fresh","archive","grade") or (len(sys.argv)==3 and sys.argv[2] not in ("text","audio")):raise SystemExit("Specify fresh, archive or grade [text|audio]")
 if sys.argv[1]=="grade":grade_pending()
 else:
  result=run_lane(sys.argv[1],sys.argv[2] if len(sys.argv)==3 else "all")
  print("SIGNAL_WORKER_RESULT "+json.dumps(result),flush=True)





