"""Fail-closed, read-only transcript retention audit. No deletion or provider requests."""
import datetime as dt
import importlib.util
import json
from pathlib import Path
spec=importlib.util.spec_from_file_location("signal_db",Path(__file__).with_name("signal-db.py"))
db=importlib.util.module_from_spec(spec);spec.loader.exec_module(db)
WAIT=dt.timedelta(days=7)
UNRESOLVED=("unresolved","unresolvedCandidates","conflictingCandidates","scheduleErrors")
FINAL={"win","loss","push","void","pending"}

def instant(value):
 try:
  stamp=dt.datetime.fromisoformat(str(value).replace("Z","+00:00"))
  return stamp if stamp.tzinfo else None
 except (ValueError,TypeError):return None

def decision(episode,review,processing,published,episode_rows,now):
 # Announced-card review and automatic extraction are not full contextual review.
 if episode.get("state")!="transcribed":return "not_transcribed"
 if review.get("state")!="full_review_complete" or review.get("fullReviewComplete") is not True:return "awaiting_full_review"
 if any(review.get(k) for k in UNRESOLVED) or review.get("blocker"):return "unresolved"
 if not review.get("evaluationComplete"):return "evaluation_incomplete"
 if processing.get("review_status")!="full_review_complete" or processing.get("unresolved_count")!=0:return "review_not_persisted"
 if processing.get("transcript_status")!="transcribed":return "transcript_not_confirmed"
 version=review.get("transcriptVersion")
 if not version or version!=processing.get("transcript_version") or review.get("transcriptId")!=processing.get("transcript_id"):return "version_mismatch"
 reviewed=instant(review.get("reviewedAt"))
 saved=instant(processing.get("reviewed_at"))
 if reviewed is None or saved!=reviewed:return "review_date_missing_or_mismatch"
 if now-reviewed<WAIT:return "seven_day_hold"
 ids=review.get("verifiedIds")
 if not isinstance(ids,list) or any(not isinstance(i,str) or not i for i in ids):return "review_receipt_missing"
 if not ids and review.get("noSelectionsConfirmed") is not True:return "empty_review_unconfirmed"
 ids=set(ids)
 if not set(review.get("autoVerifiedIds",[]))<=ids or not set(episode_rows)<=ids:return "review_receipt_incomplete"
 for selection_id in ids:
  p=published.get(selection_id)
  if not p or p.get("result") not in FINAL or not p.get("sourceUrl") or not p.get("timestamp") or not p.get("supportingQuotation"):return "selection_evidence_missing"
  if selection_id not in episode_rows:return "episode_link_missing"
 return "eligible_for_retention_cleanup"

def audit(inventory,queue,processing,published,links,now):
 counts={}
 for eid,episode in inventory.items():
  p=processing.get(eid,{})
  reason=decision(episode,queue.get(episode.get("guid"),{}),p,published,links.get(eid,set()),now)
  counts[reason]=counts.get(reason,0)+1
 return counts

def main():
 root=Path(".signal-private")
 inv=json.loads((root/"inventory.json").read_text())["episodes"]
 queue=json.loads((root/"publication-review.json").read_text())
 processing={p["episode_id"]:p for p in db.rows("episode_processing","episode_id,transcript_status,review_status,transcript_id,transcript_version,reviewed_at,unresolved_count","episode_id.asc")}
 published={p["id"]:p for p in db.rows("signal_published_picks","id,result,sourceUrl,timestamp,supportingQuotation","id.asc")}
 links={}
 for p in db.rows("selections","id,episode_id","id.asc"):
  if p.get("episode_id"):links.setdefault(p["episode_id"],set()).add(p["id"])
 print("Signal retention audit:",json.dumps(audit(inv,queue,processing,published,links,dt.datetime.now(dt.timezone.utc)),sort_keys=True),flush=True)
 print("Read-only gate. Git history is not purged; no files or database records deleted.",flush=True)
if __name__=="__main__":main()
