import unittest, importlib.util, pathlib
def load(name):
 spec=importlib.util.spec_from_file_location(name,pathlib.Path(__file__).with_name(name+".py"))
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
g=load("score-candidates")
w=load("signal-worker")

class QualityRepairTests(unittest.TestCase):
 def test_directory(self):
  from unittest.mock import patch
  d=load("onboarding-discovery")
  with patch.object(d,"discover_directory_feeds",return_value=["https://feeds.simplecast.com/test"]):
   self.assertEqual(d.resolve_source("An Original Podcast")["feeds"][0]["feed_url"],"https://feeds.simplecast.com/test")
  with patch.object(d,"discover_directory_feeds",return_value=[]):
   with self.assertRaises(ValueError):d.resolve_source("No match")
 def test_host_and_alias(self):
  m=g.matcher()
  ep={"model":"publisher transcript","complete":True,"segments":[{"start":0,"end":3,"text":"Speaker 1: Welcome to our show. I'm your host, Jane Smith."},{"start":5,"end":8,"text":"Speaker 1: For my next pick, give me the Buffalo Bills minus 3."}]}
  self.assertEqual(m.verified_podcast_speaker(ep,5),"Jane Smith")
  self.assertIsNone(m.verified_podcast_speaker(dict(ep,model="machine"),5))
  self.assertEqual(m.declarations(ep)[0]["line"],-3)
  self.assertTrue(g.team_matches("Miami of Ohio",{"team":{"displayName":"Miami (OH) RedHawks"}}))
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
 def test_leader_alone_cannot_imply_next_game(self):
  pick=dict(player="Duncan Robinson",sport="NBA",market="player prop",date="2026-12-23",supportingQuotation="Give me Duncan Robinson over 13 and a half points against Oklahoma City")
  cache={("recovery","NBA",f"2026-12-{day}"):[] for day in range(23,31)}
  side={"team":{"displayName":"Detroit Pistons"},"leaders":[{"leaders":[{"athlete":{"displayName":pick["player"]}}]}]}
  other={"team":{"displayName":"New Orleans Pelicans","location":"New Orleans"}}
  cache["recovery","NBA","2026-12-30"]=[{"id":"1","date":"2026-12-30T21:00:00Z","competitions":[{"competitors":[side,other]}]}]
  self.assertNotIn("eventId",g.recover_missing_event(dict(pick),cache,0))
  other["team"]={"displayName":"Oklahoma City Thunder","location":"Oklahoma City"}
  self.assertEqual(g.recover_missing_event(dict(pick),cache,0)["eventId"],"1")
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
