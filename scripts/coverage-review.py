"""Private coverage audit. Flags missing work; never invents picks or changes results."""
import datetime as dt
import json,re,sys,urllib.parse
from pathlib import Path
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/Detroit")
def expected_count(source,title):
 if re.search(r"\b(?:reactions?|recap)\b",title,re.I):return None
 m=re.search(r"\btop\s+(\d+)\s+bets\b",title,re.I)
 if m:return int(m[1])
 if source=="Sharp or Square" and re.search(r"\bFINAL NFL\b.*\bBets\b",title,re.I):return 5
 return None
def url_identity(url):
 # Publisher/aggregator slugs may differ by encoded ampersands and a duplicate suffix.
 path=urllib.parse.urlsplit(url or "").path.rstrip("/").rsplit("/",1)[-1].lower()
 path=re.sub(r"-\d+$","",path)
 return re.sub(r"[^a-z0-9]","",re.sub(r"\bamp\b","",path))

def report(inventory,queue,data,today):
 cutoff=today-dt.timedelta(days=59)
 dates=[(cutoff+dt.timedelta(days=i)).isoformat() for i in range(60)]
 counts={d:0 for d in dates};sources={};episodes=[]
 records=data.get("history",[])+data.get("pendingPicks",[])
 by_guid={}
 for p in records:
  if p.get("episodeGuid"):by_guid.setdefault(p["episodeGuid"],set()).add(p.get("id"))
 for p in data.get("history",[]):
  day=p.get("gameDate") or p.get("date")
  if day in counts:counts[day]+=1
 for eid,ep in inventory.get("episodes",{}).items():
  if ep.get("date") not in counts:continue
  source=ep["source"];title=ep.get("title","");guid=ep.get("guid");review=queue.get(guid,{})
  stat=sources.setdefault(source,{"episodes":0,"transcribed":0,"review_flags":0})
  stat["episodes"]+=1
  done=ep.get("state")=="transcribed"
  stat["transcribed"]+=int(done)
  expected=expected_count(source,title)
  actual=len(by_guid.get(guid,set()))
  # A legacy row is not proof of a verified episode linkage. Display it separately
  # and require unique source/date/URL evidence before a maintainer links it.
  identity=url_identity(ep.get("sourceUrl"))
  same_identity=[x for x in inventory.get("episodes",{}).values() if x.get("source")==source and x.get("date")==ep["date"] and url_identity(x.get("sourceUrl"))==identity]
  legacy_ids={p["id"] for p in records if p.get("id") and not p.get("episodeGuid") and p.get("source")==source and p.get("date")==ep["date"] and identity and len(same_identity)==1 and url_identity(p.get("sourceUrl"))==identity}

  flags=[]
  if not done:flags.append("transcript_missing_or_partial")
  else:
   if not review.get("evaluationComplete"):flags.append("extraction_incomplete")
   if review.get("state") not in ("full_review_complete","announced_card_reviewed"):flags.append("full_context_review_pending")
   if any(review.get(k) for k in ("unresolved","unresolvedCandidates","conflictingCandidates","scheduleErrors","blocker")):flags.append("unresolved_evidence")
   if expected is not None and actual<expected and not review.get("deferredPublication"):flags.append("announced_count_requires_reconciliation")
   if re.search(r"\b(?:bets?|picks?|predictions)\b",title,re.I) and not re.search(r"\breactions?\b",title,re.I) and actual==0 and not review.get("deferredPublication"):flags.append("selection_episode_without_linked_records")
  if legacy_ids:flags.append("legacy_records_require_episode_linkage")
  if review.get("deferredPublication"):flags.append("source_deferred_additional_selections")
  if flags:
   stat["review_flags"]+=1
   episodes.append({"episode_id":eid,"source":source,"date":ep["date"],"title":title,"expected_announced_count":expected,"linked_selection_count":actual,"unlinked_matching_source_records":len(legacy_ids),"review_retry_after":review.get("retryAfter"),"review_retry_reason":review.get("retryReason"),"review_leads":review.get("reviewLeadCount",0),"flags":flags})
 episodes.sort(key=lambda e:(-dt.date.fromisoformat(e["date"]).toordinal(),e["source"]))
 missing=[]
 for source in sources:
  days={e.get("date") for e in inventory.get("episodes",{}).values() if e.get("source")==source}
  # Infer near-daily cadence only from observed previous 7 days; do not assume weekly shows are daily.
  for offset in range(1,8):
   day=today-dt.timedelta(days=offset)
   if sum((day-dt.timedelta(days=n)).isoformat() in days for n in range(1,8))>=6 and day.isoformat() not in days:missing.append({"source":source,"date":day.isoformat(),"flag":"expected_daily_episode_missing"})
 return {"window_start":dates[0],"window_end":dates[-1],"sources":sources,"game_dates_without_graded_records":[d for d in dates if d<today.isoformat() and not counts[d]],"review_queue":episodes,"possible_missing_daily_episodes":missing,"source_discovery":inventory.get("sources",{}),"note":"Counts are coverage signals, not proof of omissions. Unsupported markets, repeated picks, and future events may explain deficits."}
def main():
 root=Path(sys.argv[1]);private=Path(".signal-private")
 data=json.loads((root/"data.json").read_text())
 inventory=json.loads((private/"inventory.json").read_text())
 queue=json.loads((private/"publication-review.json").read_text())
 out=report(inventory,queue,data,dt.datetime.now(ET).date())
 (private/"coverage-review.json").write_text(json.dumps(out,indent=2)+"\n")
 print("Signal coverage audit:",json.dumps({"sources":out["sources"],"ungraded_dates":len(out["game_dates_without_graded_records"]),"flagged_episodes":len(out["review_queue"])}),flush=True)
if __name__=="__main__":main()


