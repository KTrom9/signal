"""Current-day, public-safe podcast coverage; historical reviews never gate polling."""
import datetime as dt, importlib.util, json, os, pathlib, sys
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/Detroit")
UTC=dt.timezone.utc
BASE=pathlib.Path(".signal-private")
def module(name,file):
 spec=importlib.util.spec_from_file_location(name,pathlib.Path(__file__).with_name(file))
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
p=module("podcast","transcribe-podcasts.py")
reviewer=module("reviewer","publish-transcript.py")
db=module("db","signal-db.py")
def review_due(inventory,queue,now,root=BASE/"transcripts",fresh_only=True):
 for ep in inventory.get("episodes",{}).values():
  if ep.get("source") not in p.FEEDS or not (p.fresh_row(ep,now) if fresh_only else p.in_window(ep,now)):continue
  raw=p.load(root/(ep["id"]+".json"),{})
  if not reviewer.completed(raw):continue
  prior=queue.get(ep.get("guid"),{})
  if reviewer.needs_review(prior,raw.get("transcribedAt"),set(prior.get("autoVerifiedIds",[])),now,ep.get("registeredSource") is True and ep.get("sourcePlatform")=="Podcast"):return True
 return False
def due(inventory,queue,now,root=BASE/"transcripts"):
 return pathlib.Path("/tmp/signal-candidate.json").exists() or review_due(inventory,queue,now,root)
def expected_by(source,local):
 if source in p.REGISTERED:
  cfg=p.REGISTERED[source];days=cfg.get("expected_days",[]);hour=cfg.get("expected_by_hour_et")
  return bool(days and local.weekday() in days and isinstance(hour,int) and local.hour>=hour)
 if source=="The Daily Juice":return local.hour>=6
 if source=="Sharp or Square":return local.weekday() in (1,3,6) and local.hour>=16
 return local.weekday()==4 and local.hour>=14
def health(inventory,queue,picks,now,failed=False,root=BASE/"transcripts"):
 local=now.astimezone(ET);day=local.date().isoformat()
 out=[]
 for source in p.FEEDS:
  feed=inventory.get("sources",{}).get(source,{})
  episodes=[ep for ep in inventory.get("episodes",{}).values() if ep.get("source")==source and ep.get("date")==day]
  count=len({r["id"] for r in picks if r.get("source")==source and r.get("date")==day})
  issues=[];failures=[]
  for ep in episodes:
   q=queue.get(ep.get("guid"),{});raw=p.load(root/(ep["id"]+".json"),{})
   linked=len({r["id"] for r in picks if r.get("episodeGuid")==ep.get("guid")})
   reported=len({r["id"] for r in picks if r.get("episodeGuid")==ep.get("guid") and (r.get("verificationStatus")=="reported_unverified" or r["id"].startswith("REP-") and not r.get("verificationStatus"))})
   # Completed episodes may retain ambiguous candidate evidence. That is not an outage.
   if ep.get("processingComplete"):continue
   if ep.get("state") in ("failed","audio_unavailable","publisher_blocked") or ep.get("error"):
    failures.append("processing failed: "+str(ep.get("error") or "retrieval unavailable")[:150]);continue
   if q.get("scheduleErrors") or q.get("blocker"):
    failures.append("verification service unavailable; retry pending");continue
   if ep.get("state")=="partial":issue="audio transcription in progress"
   elif ep.get("state")=="metadata_only":issue="metadata-only source; no publisher transcript is available"
   elif ep.get("state")=="metadata_filtered":issue="episode metadata does not identify relevant betting content"
   elif ep.get("state")=="publisher_blocked":issue="publisher transcript retries exhausted; episode retained for reassessment"
   elif ep.get("state")=="audio_deferred":issue="audio is public but outside the bounded transcription fallback"
   elif not (ep.get("processingComplete") or reviewer.completed(raw)):issue="transcript unavailable" if ep.get("state") in ("failed","audio_unavailable") else "transcript pending"
   elif q.get("deferredPublication"):issue="additional selections deferred by source"
   elif q.get("scheduleErrors") or q.get("unresolvedCandidates") or q.get("conflictingCandidates") or q.get("unresolved") or not q.get("evaluationComplete") or q.get("state") not in ("announced_card_reviewed","full_review_complete"):issue="review or verification pending"
   elif reported:issue=f"{linked} published, {reported} awaiting independent verification"
   elif linked==0:issue="review complete, no selections identified"
   else:issue=None
   if issue:issues.append(issue)
  if failed:status="pipeline_error";message="Processing run failed; published selections remain available."
  elif feed.get("status")=="unavailable":status="feed_unavailable";message="Podcast feed unavailable; automatic retry scheduled."
  elif failures:status="pipeline_error";message="; ".join(dict.fromkeys(failures)).capitalize()+"."
  elif feed.get("status")!="ok":status="pending";message="Feed check pending."
  elif not episodes:
   status="episode_missing" if expected_by(source,local) else "awaiting_release"
   message="Expected release not yet detected." if status=="episode_missing" else "No episode detected today; awaiting release."
  elif issues:
   status="partial" if count else "pending"
   message="; ".join(dict.fromkeys(issues)).capitalize()+"."
  else:status="published";message="Episode review complete."
  # The database supplies seven-day counts across both worker lanes.
  out.append({"source":source,"coverage_date":day,"checked_at":now.isoformat(),"feed_checked_at":feed.get("checkedAt"),"status":status,"message":message,"episode_count":len(episodes),"selection_count":count})
 return out
def main():
 p.configure_registered()
 now=dt.datetime.now(UTC)
 inv=p.load(BASE/"inventory.json",{"episodes":{},"sources":{}})
 queue=p.load(BASE/"publication-review.json",{})
 if sys.argv[1]=="due":
  with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("due="+str(due(inv,queue,now)).lower()+"\nreview_due="+str(review_due(inv,queue,now)).lower()+"\narchived_review_due="+str(review_due(inv,queue,now,fresh_only=False)).lower()+"\n")
 elif sys.argv[1]=="publish":
  day=now.astimezone(ET).date().isoformat()
  picks=db.get_json("signal_published_picks",{"select":"id,source,date,episodeGuid,verificationStatus","date":"eq."+day,"limit":1000})
  for row in health(inv,queue,picks,now,os.environ.get("SIGNAL_RUN_FAILED")=="true"):
   result=db.get_json("signal_podcast_health",{"source":"eq."+row["source"]},row,method="PATCH")
   if not isinstance(result,list) or len(result)!=1:raise RuntimeError("Podcast coverage update failed")
   if row["source"] in p.REGISTERED:
    feed=inv.get("sources",{}).get(row["source"],{})
    patch={"updated_at":now.isoformat(),"last_failure":None if feed.get("status")=="ok" else feed.get("error","Feed not checked")}
    if feed.get("status")=="ok":patch["last_successful_retrieval_at"]=feed.get("checkedAt")
    db.get_json("signal_retrieval_sources",{"display_name":"eq."+row["source"],"platform":"eq.Podcast"},patch,method="PATCH")
  print("Updated today's podcast coverage for all monitored feeds.")
if __name__=="__main__":main()


