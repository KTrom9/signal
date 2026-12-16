"""Private coverage audit. Flags missing work; never invents picks or changes results."""
import datetime as dt
import json,re,sys
from pathlib import Path
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/Detroit")
def expected_count(source,title):
 if re.search(r"\b(?:reactions?|recap)\b",title,re.I):return None
 m=re.search(r"\btop\s+(\d+)\s+bets\b",title,re.I)
 if m:return int(m[1])
 if source=="Sharp or Square" and re.search(r"\bFINAL NFL\b.*\bBets\b",title,re.I):return 5
 return None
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
  linked=set(by_guid.get(guid,set()))
  live_ids={p.get("id") for p in records}
  linked.update(x.get("selectionId") for x in review.get("repeatLinks",[]) if x.get("selectionId") in live_ids)
  reconciled=len(linked)
  flags=[]
  if not done:flags.append("transcript_missing_or_partial")
  else:
   if not review.get("evaluationComplete"):flags.append("extraction_incomplete")
   if review.get("state")!="full_review_complete":flags.append("full_context_review_pending")
   if any(review.get(k) for k in ("unresolved","unresolvedCandidates","conflictingCandidates","scheduleErrors","blocker")):flags.append("unresolved_evidence")
   if expected is not None and reconciled<expected:flags.append("announced_count_requires_reconciliation")
   if re.search(r"\b(?:bets?|picks?|predictions)\b",title,re.I) and not re.search(r"\breactions?\b",title,re.I) and reconciled==0:flags.append("selection_episode_without_linked_records")
  if review.get("conflictingCandidates"):flags.append("line_or_side_conflict")
  if review.get("matchupVerification",{}).get("unresolved"):flags.append("matchup_verification_pending")
  if flags:
   stat["review_flags"]+=1
   episodes.append({"episode_id":eid,"source":source,"date":ep["date"],"title":title,"expected_announced_count":expected,"linked_selection_count":actual,"reconciled_selection_count":reconciled,"unresolved_reasons":review.get("matchupVerification",{}).get("reasons",{}),"conflict_count":len(review.get("conflictingCandidates",[])),"review_leads":review.get("reviewLeadCount",0),"flags":flags})
 episodes.sort(key=lambda e:(0 if dt.date.fromisoformat(e["date"]).weekday()>=5 else 1,e["date"],e["source"]))
 return {"window_start":dates[0],"window_end":dates[-1],"sources":sources,"game_dates_without_graded_records":[d for d in dates if d<today.isoformat() and not counts[d]],"review_queue":episodes,"note":"Counts are coverage signals, not proof of omissions. Unsupported markets, repeated picks, and future events may explain deficits."}
def main():
 root=Path(sys.argv[1]);private=Path(".signal-private")
 data=json.loads((root/"data.json").read_text())
 inventory=json.loads((private/"inventory.json").read_text())
 queue=json.loads((private/"publication-review.json").read_text())
 out=report(inventory,queue,data,dt.datetime.now(ET).date())
 receipt=private/"publication-receipt.json"
 out["publication_receipt"]=json.loads(receipt.read_text()) if receipt.exists() else None
 score=private/"score-candidates.json"
 out["settlement_review"]=json.loads(score.read_text()).get("unresolved",[]) if score.exists() else []
 (private/"coverage-review.json").write_text(json.dumps(out,indent=2)+"\n")
 print("Signal coverage audit:",json.dumps({"sources":out["sources"],"ungraded_dates":len(out["game_dates_without_graded_records"]),"flagged_episodes":len(out["review_queue"])}),flush=True)
if __name__=="__main__":main()
