import datetime as dt, importlib.util, pathlib, tempfile, unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location("health",pathlib.Path(__file__).with_name("podcast-health.py"))
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
class HealthTests(unittest.TestCase):
 def setUp(self):
  self.now=dt.datetime(2026,12,16,15,tzinfo=h.UTC)
  self.source="The Daily Juice"
  self.ep={"id":"ep","guid":"g","date":"2026-12-16","source":self.source,"title":"Top 3 Bets","state":"transcribed"}
  self.inv={"episodes":{"ep":self.ep},"sources":{self.source:{"status":"ok","checkedAt":self.now.isoformat()}}}
  self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name)
  h.p.save(self.root/"ep.json",{"complete":True,"transcribedAt":"v"})
 def tearDown(self):self.temp.cleanup()
 def status(self,q,picks=[]):
  return h.health(self.inv,q,picks,self.now,root=self.root)[0]
 def test_title_count_does_not_gate_published_health(self):
  q={"g":{"evaluationComplete":True,"state":"announced_card_reviewed","expectedAnnouncedCount":3}}
  self.assertEqual(self.status(q)["status"],"pending")
  self.assertEqual(self.status(q,[{"id":"1","source":self.source,"date":self.ep["date"],"episodeGuid":"g"}])["status"],"published")
  picks=[{"id":str(i),"source":self.source,"date":self.ep["date"],"episodeGuid":"g"} for i in range(3)]
  self.assertEqual(self.status(q,picks)["status"],"published")
 def test_recovered_report_keeps_id_and_clears_partial(self):
  q={"g":{"evaluationComplete":True,"state":"full_review_complete"}}
  pick={"id":"REP-1","source":self.source,"date":self.ep["date"],"episodeGuid":"g","verificationStatus":"reported_unverified"}
  self.assertEqual(self.status(q,[pick])["status"],"partial")
  pick["verificationStatus"]="explicit_transcript_schedule_match"
  self.assertEqual(self.status(q,[pick])["status"],"published")
 def test_missing_episode(self):
  self.inv["episodes"]={}
  self.assertEqual(self.status({})["status"],"episode_missing")
 def test_historical_does_not_gate_current(self):
  self.ep["date"]="2026-11-30"
  with patch.object(pathlib.Path,"exists",return_value=False):
   self.assertFalse(h.due(self.inv,{},self.now,self.root))
 def test_deferred_not_counted_complete(self):
  self.assertIn("deferred",self.status({"g":{"deferredPublication":True}})["message"].lower())
if __name__=="__main__":unittest.main()

