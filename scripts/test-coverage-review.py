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
 def test_expected_counts(self):
  self.assertEqual(c.expected_count("Sharp or Square","FINAL NFL WEEK 9 Bets"),5)
  self.assertIsNone(c.expected_count("Sharp or Square","NFL Week 9 Reactions"))
  self.assertIsNone(c.expected_count("Kickoff with Boomer and Valenti","Week 9 Picks"))
 def test_unlinked_source_records_detected_without_claiming_verification(self):
  inv={"episodes":{"a":{"source":"Daily","guid":"a","date":"2026-12-15","title":"Top 3 Bets","state":"transcribed","sourceUrl":"https://publisher.test/top-3-bets-today"}}}
  data={"history":[{"id":"p","source":"Daily","date":"2026-12-15","sourceUrl":"https://aggregator.test/top-3-bets-today-1"}]}
  result=c.report(inv,{"a":{"evaluationComplete":True,"deferredPublication":True}},data,dt.date(2026,12,16))
  row=result["review_queue"][0]
  self.assertEqual(row["linked_selection_count"],0)
  self.assertEqual(row["unlinked_matching_source_records"],1)
  self.assertIn("legacy_records_require_episode_linkage",row["flags"])
  self.assertIn("source_deferred_additional_selections",row["flags"])
if __name__=="__main__":unittest.main()

