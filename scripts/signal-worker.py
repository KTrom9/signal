"""Single Vercel worker using the existing discovery, publication and grading modules.
The database is the durable queue. Only incomplete/retry work can retain temporary text.
"""
import datetime as dt, importlib.util, json, os, pathlib, shutil, subprocess, sys, tempfile, time, uuid
from zoneinfo import ZoneInfo

HERE=pathlib.Path(__file__).resolve().parent
TRANSCRIPT_TTL=dt.timedelta(hours=48)
def module(name,filename):
 spec=importlib.util.spec_from_file_location(name,HERE/filename)
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def in_lane(ep,now,lane,p):
 return p.in_window(ep,now) and (p.fresh_row(ep,now)==(lane=="fresh"))

def compact_review(item):
 keys=("state","evaluationComplete","expectedAnnouncedCount","linkedSelectionCount","explicitCandidates","candidateOutcomeCounts","reviewLeadCount","reviewAttempts","lastReviewAttempt","retryAfter","retryReason","recoveryStatus","blockedReassessmentAfter","blockedReassessmentCount","deferredPublication","transcriptId","transcriptVersion","candidateVersion","contextRevision","registeredPodcastRevision","attributionRevision","autoVerifiedIds","reconciledIds","reviewedAt","processingStages","scheduleErrors","unresolvedCandidates","conflictingCandidates","unresolved")
 return {k:item[k] for k in keys if k in item}

def finish_episode(ep,item,picks,now):
 """A determinate, persisted episode is terminal; ambiguous declarations remain retryable."""
 if not item.get("evaluationComplete"):return False
 linked={x["id"] for x in picks if x.get("episodeGuid")==ep.get("guid")}
 ids=set(item.get("autoVerifiedIds",[]))|set(item.get("reconciledIds",[]))
 if not ids<=linked:return False
 if any(item.get(k) for k in ("unresolvedCandidates","conflictingCandidates","unresolved","scheduleErrors","blocker")):return False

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
 row["state"]="failed";row["error"]=str(error)[:220]
 if row["failureAttempts"]>=MAX_AUDIO_ATTEMPTS:
  row.update(eligible=False,state="audio_unavailable",retrievalBlocker="Audio retrieval failed after bounded retry attempts.")
  for key in ("retryAfter","publisherRetryAfter"):row.pop(key,None)
  return True
 backoff_minutes=min(120,15*(2**(row["failureAttempts"]-1)))
 row["retryAfter"]=(now+dt.timedelta(minutes=backoff_minutes)).isoformat()
 return False

def requeue_targeted(state,queue):
 for ep in state["episodes"].values():
  if ep.get("id") in REPAIR_EPISODES and ep.get("marketRepairRevision")!=1:
   ep.update(marketRepairRevision=1,eligible=True,publisherOnly=False,state="queued")
   for k in ("processingComplete","completedAt","retryAfter","publisherRetryAfter","publisherBlocked","error","retrievalBlocker"):ep.pop(k,None)
   queue.pop(ep.get("guid"),None)
  if ep.get("processingComplete"):continue
  if ep.get("captureAllRevision")!=1:
   if ep.get("audioUrl","").startswith("https://") and ep.get("metadataRelevant") is not False:
    ep.update(eligible=True,publisherOnly=False,state="queued")
    for k in ("retryAfter","publisherRetryAfter","publisherBlocked","retrievalBlocker","error"):ep.pop(k,None)
   ep["captureAllRevision"]=1
  if ep.get("largeAudioRecoveryRevision")!=3:
   errors=" ".join(str(ep.get(k,"")) for k in ("retrievalBlocker","error","publisherError"))
   if ep.get("metadataRelevant") is not False and ("exceeds bounded size" in errors or "110" in errors or (ep.get("source")=="Sports Gambling Podcast" and "12-18-26" in ep.get("title",""))):
    ep.update(eligible=True,publisherOnly=False,state="queued")
    for k in ("retryAfter","publisherRetryAfter","publisherBlocked","recapAttempted","error","retrievalBlocker"):ep.pop(k,None)
   ep["largeAudioRecoveryRevision"]=3
  if ep.get("targetedRecoveryRevision")==3:continue
  blocker=ep.get("retrievalBlocker","")
  if "20-minute" in blocker and ep.get("audioUrl","").startswith("https://") and ep.get("metadataRelevant",True):
   ep.update(eligible=True,publisherOnly=False,state="queued")
   ep.pop("retrievalBlocker",None)
  review=queue.get(ep.get("guid"),{})
  if ep.get("eligible") and not review.get("deferredPublication"):
   for k in ("retryAfter","publisherRetryAfter"):ep.pop(k,None)
   if review.get("retryReason") in ("unresolved_evidence","coverage_or_context_review_pending","no_explicit_declarations"):
    ep.pop("recapAttempted",None)
    for k in ("retryAfter","blockedReassessmentAfter","recoveryStatus"):review.pop(k,None)
  ep["targetedRecoveryRevision"]=3

def process(lane):
 # Isolate all worker files in an ephemeral directory. No Git checkout, commits or archives.
 os.environ["SIGNAL_WORKER_MODE"]="vercel"
 os.environ["SIGNAL_FRESH_ONLY"]="true" if lane=="fresh" else "false"
 os.environ["SIGNAL_RECOVERY_SECONDS"]="75"
 os.environ["SIGNAL_AUDIO_CHUNK_SECONDS"]="90"
 os.environ["SIGNAL_HTTP_TIMEOUT"]="15"
 os.environ["SIGNAL_AUDIO_THREADS"]="1"
 started=time.monotonic()
 now=dt.datetime.now(dt.timezone.utc)
 with tempfile.TemporaryDirectory(prefix="signal-worker-") as work:
  old=os.getcwd();os.chdir(work)
  try:
   os.environ["SIGNAL_BASELINE_PATH"]=str(pathlib.Path(work)/"baseline.json")
   db=module("db","signal-db.py");p=module("podcast","transcribe-podcasts.py");pub=module("publisher","publish-transcript.py")
   lease=str(uuid.uuid4())
   saved=db.get_json("rpc/signal_worker_claim",payload={"p_lane":lane,"p_lease":lease})
   if saved is None:print("Worker already running",lane);return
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
    # Podcast discovery and all backlog work share one authoritative registry.
    podcast_sources=db.get_json("signal_retrieval_sources",{"select":"id,display_name,feed_url,config","platform":"eq.Podcast","enabled":"eq.true","limit":100})
    if not isinstance(podcast_sources,list) or not podcast_sources:raise RuntimeError("Active podcast registry is empty")
    p.configure_registered(podcast_sources,authoritative=True)
    if not p.FEEDS:raise RuntimeError("Active podcast registry has no valid feeds")
    if lane=="archive":
     # Refresh the historical feed inventory so an episode moving out of
     # the fresh lane is not lost to a conditional 304 response.
     for source in state["sources"].values():source.pop("validators",None)
     p.save(p.STATE,state)
    p.discover(now,fresh_only=lane=="fresh")
    state=p.load(p.STATE,{})
    state["episodes"]={key:ep for key,ep in state["episodes"].items() if in_lane(ep,now,lane,p) and ep.get("source") in p.FEEDS}
    completed={row["episode_id"] for row in db.rows("episode_processing","episode_id,worker_completed_at","episode_id.asc") if row.get("worker_completed_at")}
    for eid,ep in state["episodes"].items():
     if eid in completed and not (ep.get("marketRepairRevision")==1 and not ep.get("processingComplete")):
      ep["processingComplete"]=True
      ep["state"]="transcribed"
    # Keep verified history in Supabase; only recent actionable inventory stays in the worker.
    queue={ep["guid"]:queue[ep["guid"]] for ep in state["episodes"].values() if ep.get("guid") in queue}
    for path in root.glob("*.json"):
     if path.stem not in state["episodes"]:path.unlink()
    expired=expire_cached_transcripts(state,queue,root,now)
    if expired:print('Expired temporary transcripts',expired,lane)
    p.save(p.STATE,state);p.save(qpath,queue)
    requeue_targeted(state,queue)
    p.save(p.STATE,state);p.save(qpath,queue)
    checkpoint()
    eligible=[ep for ep in state["episodes"].values() if ep.get("eligible") and not p.complete(ep) and (not ep.get("retryAfter") or ep["retryAfter"]<=now.isoformat())]
    # Only obtain text for new/due work. Existing partial transcripts are resumed.
    if eligible and time.monotonic()-started<95:
     p.batch_publisher(state,now,max_items=4 if lane=="fresh" else 8,fresh_only=lane=="fresh")
    state=p.load(p.STATE,state)
    # Persist ready text before any slower recap fetch.
    checkpoint()
    # Publish text first so audio cannot delay it.
    snapshot=pathlib.Path("snapshot");snapshot.mkdir()
    for name in ("data.json","index.html"):shutil.copyfile(HERE.parent/name,snapshot/name)
    def publish():
     os.environ["SIGNAL_RECOVERY_SECONDS"]=str(max(1,min(75,int(started+220-time.monotonic()))))
     db.hydrate(snapshot)
     pub.main(snapshot,root,qpath)
     db.persist(snapshot)
     return p.load(snapshot/"data.json",{})
    published_early=False
    if eligible and any(p.complete(x) and not x.get("processingComplete") for x in state["episodes"].values()) and any(ep.get("eligible") and not p.complete(ep) and not ep.get("recapAttempted") for ep in state["episodes"].values()):
     publish();published_early=True
     state=p.load(p.STATE,state)
     checkpoint()
    recaps=p.batch_recaps(state,now,max_items=4 if lane=="fresh" else 8) if eligible else 0
    if not published_early or recaps:publish()
    state=p.load(p.STATE,state);queue=p.load(qpath,queue)
    data_picks=db.rows("signal_published_picks","id,episodeGuid","id.asc")
    receipt=checkpoint_after_receipt(state,queue,root,data_picks,now)
    p.save(p.STATE,state);p.save(qpath,queue)
    checkpoint()
    # Rebuild after publication: a reviewed recap can now be due for audio
    # in the same invocation; don't reuse the pre-publication candidate list.
    audio=[ep for ep in state["episodes"].values() if ep.get("eligible") and not ep.get("publisherOnly") and not p.complete(ep) and (ep.get("recapAttempted") or (root/(ep["id"]+".json")).exists()) and ep.get("audioUrl","").startswith("https://") and (not ep.get("retryAfter") or ep["retryAfter"]<=now.isoformat()) and not (ep.get("processingStages",{}).get("publisher_transcript",{}).get("status")=="completed" and ep.get("state")=="review_pending")]
    row=p.choose_next(audio,state,now,lambda r:(root/(r["id"]+".json")).exists())
    if row and time.monotonic()-started<160:
     # Download dependencies only on audio work. The worker uses a private temporary path.
     dep=pathlib.Path(work)/"deps"
     subprocess.run([sys.executable,"-m","pip","install","--disable-pip-version-check","--quiet","--target",str(dep),"faster-whisper==1.2.1","imageio-ffmpeg==0.6.0"],check=True,timeout=60)
     sys.path.insert(0,str(dep))
     models={}
     while row and time.monotonic()<started+195:
      audio=[candidate for candidate in audio if candidate["id"]!=row["id"]]
      try:
       row=state["episodes"][row["id"]]
       row["lastAttempt"]=now.isoformat()
       done=p.transcribe(row,on_checkpoint=checkpoint,deadline=started+195,models=models);row.pop("error",None);row["state"]="transcribed" if done else "partial"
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
    print("Signal worker complete",lane,"episodes",len(state["episodes"]),"temporary transcripts",len(receipt["transcripts"]))
   finally:
    # No complete text is deleted until the existing ingestion RPC returns a receipt.
    checkpoint(finish=True)
  finally:os.chdir(old)

def grade_pending():
 # Separate process and snapshot: no podcast lease, transcript work or shared files.
 with tempfile.TemporaryDirectory(prefix="signal-grading-") as work:
  old=os.getcwd();os.chdir(work)
  try:
   os.environ["SIGNAL_BASELINE_PATH"]=str(pathlib.Path(work)/"baseline.json")
   db=module("db","signal-db.py")
   scoring=module("scoring","score-candidates.py")
   snapshot=pathlib.Path("snapshot");snapshot.mkdir()
   for name in ("data.json","index.html"):shutil.copyfile(HERE.parent/name,snapshot/name)
   db.hydrate(snapshot)
   if scoring.main(snapshot/"data.json"):db.persist(snapshot)
  finally:os.chdir(old)

def run_lane(lane):
 # Every existing quarter-hour fresh invocation starts grading first and
 # immediately starts podcast processing. A separate subprocess isolates cwd/env.
 if lane!="fresh":return process(lane)
 grader=None
 try:
  grader=subprocess.Popen([sys.executable,str(HERE/"signal-worker.py"),"grade"])
 except OSError as exc:
  print("Signal grading launch failed",type(exc).__name__,flush=True)
 try:
  process(lane)
 finally:
  if grader is not None:
   code=grader.wait()
   if code:print("Signal grading retry",code,flush=True)

if __name__=="__main__":
 if len(sys.argv)!=2 or sys.argv[1] not in ("fresh","archive","grade"):raise SystemExit("Specify fresh, archive or grade")
 if sys.argv[1]=="grade":grade_pending()
 else:run_lane(sys.argv[1])





