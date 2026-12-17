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
def review_due(inventory,queue,now,root=BASE/"transcripts"):
 for ep in inventory.get("episodes",{}).values():
  if ep.get("source") not in p.FEEDS or not p.fresh_row(ep,now):continue
  raw=p.load(root/(ep["id"]+".json"),{})
  if not reviewer.completed(raw):continue
  prior=queue.get(ep.get("guid"),{})
  if reviewer.needs_review(prior,raw.get("transcribedAt"),set(prior.get("autoVerifiedIds",[])),now):return True
 return False
def due(inventory,queue,now,root=BASE/"transcripts"):
 return pathlib.Path("/tmp/signal-candidate.json").exists() or review_due(inventory,queue,now,root)
def expected_by(source,local):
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
  issues=[]
  for ep in episodes:
   q=queue.get(ep.get("guid"),{});raw=p.load(root/(ep["id"]+".json"),{})
   linked=len({r["id"] for r in picks if r.get("episodeGuid")==ep.get("guid")})
   expected=q.get("expectedAnnouncedCount") or reviewer.announced_count(ep.get("title",""))
   if not reviewer.completed(raw):issue="transcript unavailable" if ep.get("state") in ("failed","audio_unavailable") else "transcript pending"
   elif q.get("deferredPublication"):issue="additional selections deferred by source"
   elif expected is not None and linked<expected:issue="announced selections not fully verified"
   elif q.get("scheduleErrors") or q.get("unresolvedCandidates") or q.get("conflictingCandidates") or q.get("unresolved") or not q.get("evaluationComplete") or q.get("state") not in ("announced_card_reviewed","full_review_complete"):issue="review or verification pending"
   elif linked==0:issue="no verified selections"
   else:issue=None
   if issue:issues.append(issue)
  if failed:status="pipeline_error";message="Processing run failed; published selections remain available."
  elif feed.get("status")!="ok":status="feed_unavailable";message="Podcast feed unavailable; automatic retry scheduled."
  elif not episodes:
   status="episode_missing" if expected_by(source,local) else "awaiting_release"
   message="Expected release not yet detected." if status=="episode_missing" else "No episode detected today; awaiting release."
  elif issues:
   status="partial" if count else "pending"
   message="; ".join(dict.fromkeys(issues)).capitalize()+"."
  else:status="published";message="Today's detected episodes have verified selections."
  out.append({"source":source,"coverage_date":day,"checked_at":now.isoformat(),"feed_checked_at":feed.get("checkedAt"),"status":status,"message":message,"episode_count":len(episodes),"selection_count":count})
 return out
def main():
 now=dt.datetime.now(UTC)
 inv=p.load(BASE/"inventory.json",{"episodes":{},"sources":{}})
 queue=p.load(BASE/"publication-review.json",{})
 if sys.argv[1]=="due":
  with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("due="+str(due(inv,queue,now)).lower()+"\nreview_due="+str(review_due(inv,queue,now)).lower()+"\n")
 elif sys.argv[1]=="publish":
  day=now.astimezone(ET).date().isoformat()
  picks=db.get_json("signal_published_picks",{"select":"id,source,date,episodeGuid","date":"eq."+day,"limit":1000})
  for row in health(inv,queue,picks,now,os.environ.get("SIGNAL_RUN_FAILED")=="true"):
   result=db.get_json("signal_podcast_health",{"source":"eq."+row["source"]},row,method="PATCH")
   if not isinstance(result,list) or len(result)!=1:raise RuntimeError("Podcast coverage update failed")
  print("Updated today's podcast coverage for all monitored feeds.")
if __name__=="__main__":main()
