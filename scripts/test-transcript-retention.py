import datetime as dt
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("retention",Path(__file__).with_name("transcript-retention.py"))
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
class RetentionTests(unittest.TestCase):
 def setUp(self):
  self.now=dt.datetime(2026,12,15,tzinfo=dt.timezone.utc)
  self.ep={"state":"transcribed"}
  self.review={"state":"full_review_complete","fullReviewComplete":True,"evaluationComplete":True,"transcriptVersion":"v","transcriptId":"t","reviewedAt":"2026-12-08T00:00:00Z","verifiedIds":["p"],"autoVerifiedIds":["p"]}
  self.processing={"review_status":"full_review_complete","transcript_status":"transcribed","transcript_version":"v","transcript_id":"t","reviewed_at":"2026-12-08T00:00:00+00:00","unresolved_count":0}
  self.pub={"p":{"result":"pending","sourceUrl":"https://example.invalid","timestamp":"00:20","supportingQuotation":"Example original evidence"}}
  self.links={"p"}
 def check(self):return r.decision(self.ep,self.review,self.processing,self.pub,self.links,self.now)
 def test_valid_receipt(self):self.assertEqual(self.check(),"eligible_for_retention_cleanup")
 def test_card_review_insufficient(self):
  self.review["state"]="announced_card_reviewed"
  self.assertEqual(self.check(),"awaiting_full_review")
 def test_recent(self):
  self.review["reviewedAt"]=self.processing["reviewed_at"]="2026-12-09T00:00:00Z"
  self.assertEqual(self.check(),"seven_day_hold")
 def test_missing_review_date(self):
  self.review["reviewedAt"]=None
  self.assertEqual(self.check(),"review_date_missing_or_mismatch")
 def test_version_change(self):
  self.processing["transcript_version"]="different"
  self.assertEqual(self.check(),"version_mismatch")
 def test_unresolved(self):
  self.review["unresolvedCandidates"]=[{}]
  self.assertEqual(self.check(),"unresolved")
 def test_missing_db_selection(self):
  self.pub={}
  self.assertEqual(self.check(),"selection_evidence_missing")
 def test_missing_evidence(self):
  self.pub["p"]["supportingQuotation"]=None
  self.assertEqual(self.check(),"selection_evidence_missing")
 def test_unlisted_selection(self):
  self.links.add("another")
  self.assertEqual(self.check(),"review_receipt_incomplete")
 def test_empty_requires_confirmation(self):
  self.review["verifiedIds"]=self.review["autoVerifiedIds"]=[];self.links=set()
  self.assertEqual(self.check(),"empty_review_unconfirmed")
  self.review["noSelectionsConfirmed"]=True
  self.assertEqual(self.check(),"eligible_for_retention_cleanup")
if __name__=="__main__":unittest.main()
