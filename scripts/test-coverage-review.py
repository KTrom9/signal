import datetime as dt
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("coverage",Path(__file__).with_name("coverage-review.py"))
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
class CoverageTests(unittest.TestCase):
 def test_counts_and_future_dates(self):
  inv={"episodes":{"a":{"source":"The Daily Juice","guid":"a","date":"2026-11-07","title":"Top 4 Bets for Saturday","state":"transcribed"},"b":{"source":"Sharp or Square","guid":"b","date":"2026-11-08","title":"FINAL NFL WEEK 9 Bets","state":"queued"}}}
  queue={"a":{"evaluationComplete":True,"state":"full_review_required"}}
  data={"history":[{"id":"p","episodeGuid":"a","date":"2026-11-07","gameDate":"2026-11-08"}],"pendingPicks":[{"id":"q","episodeGuid":"a","gameDate":"2026-12-20"}]}
  out=c.report(inv,queue,data,dt.date(2026,12,15))
  self.assertIn("2026-11-07",out["game_dates_without_graded_records"])
  self.assertNotIn("2026-11-08",out["game_dates_without_graded_records"])
  self.assertNotIn("2026-12-15",out["game_dates_without_graded_records"])
  rows={x["episode_id"]:x for x in out["review_queue"]}
  self.assertEqual(rows["a"]["linked_selection_count"],2)
  self.assertIn("announced_count_requires_reconciliation",rows["a"]["flags"])
  self.assertIn("transcript_missing_or_partial",rows["b"]["flags"])
 def test_repeat_links_count_only_published_ids(self):
  inv={"episodes":{"a":{"source":"Sharp or Square","guid":"a","date":"2026-11-08","title":"FINAL NFL WEEK 9 Bets","state":"transcribed"}}}
  queue={"a":{"evaluationComplete":True,"repeatLinks":[{"selectionId":"p"},{"selectionId":"missing"}],"conflictingCandidates":[{}]}}
  d={"history":[{"id":"p","episodeGuid":"other","gameDate":"2026-11-08"}]}
  row=c.report(inv,queue,d,dt.date(2026,12,15))["review_queue"][0]
  self.assertEqual(row["reconciled_selection_count"],1)
  self.assertIn("line_or_side_conflict",row["flags"])
 def test_expected_counts(self):
  self.assertEqual(c.expected_count("Sharp or Square","FINAL NFL WEEK 9 Bets"),5)
  self.assertIsNone(c.expected_count("Sharp or Square","NFL Week 9 Reactions"))
  self.assertIsNone(c.expected_count("Kickoff with Boomer and Valenti","Week 9 Picks"))
if __name__=="__main__":unittest.main()
