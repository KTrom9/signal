import unittest, importlib.util, pathlib
def load(name):
 spec=importlib.util.spec_from_file_location(name,pathlib.Path(__file__).with_name(name+".py"))
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
g=load("score-candidates")
w=load("signal-worker")

class QualityRepairTests(unittest.TestCase):
 def test_nba_points_grade_and_missing_stat(self):
  pick={"sport":"NBA","market":"player prop","player":"Duncan Robinson","selection":"Duncan Robinson Over 13.5 points","direction":"over","line":13.5}
  team={"team":{"id":"14"}}
  group={"labels":["MIN","PTS","REB"],"athletes":[{"athlete":{"displayName":"Duncan Robinson"},"stats":["25","15","4"]}]}
  summary={"boxscore":{"players":[{"team":{"id":"14"},"statistics":[group]}]}}
  self.assertEqual(g.prop_observation(pick,team,summary),(15,1.5))
  self.assertIsNone(g.prop_observation(dict(pick,selection="Duncan Robinson Over 13.5 points and rebounds"),team,summary))
  self.assertIsNone(g.prop_observation(dict(pick,player="Other Player"),team,summary))
  group["athletes"][0]["didNotPlay"]=True
  self.assertIsNone(g.prop_observation(pick,team,summary))
 def test_receptions_and_transcript_alias(self):
  pick={"sport":"NFL","player":"Steph digs","selection":"Steph digs Over 4.5 receptions","direction":"over","line":4.5}
  summary={"boxscore":{"players":[{"team":{"id":"17"},"statistics":[{"name":"receiving","labels":["REC","YDS"],"athletes":[{"athlete":{"displayName":"Stefon Diggs"},"stats":["5","70"]}]}]}]}}
  self.assertEqual(g.prop_observation(pick,{"team":{"id":"17"}},summary),(5,.5))
 def test_targeted_repair_once_and_skip_good_episode(self):
  ep={"guid":"bad","title":"Game preview","audioUrl":"https://example.invalid/file","processingComplete":True}
  row={"worker_completed_at":"done","review":{}}
  self.assertFalse(w.requeue_quality_repair(ep,row,{},set(),21))
  self.assertTrue(w.requeue_quality_repair(ep,row,{},{"bad"},21))
  self.assertEqual(ep["state"],"queued")
  self.assertFalse(ep.get("processingComplete"))
  ep["processingComplete"]=True
  self.assertFalse(w.requeue_quality_repair(ep,row,{},{"bad"},21))
  self.assertFalse(w.requeue_quality_repair(dict(ep),dict(row,review={"candidateVersion":21}),{},{"bad"},21))
if __name__=="__main__":unittest.main()
