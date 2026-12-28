import unittest, importlib.util, pathlib, datetime, tempfile, json, os
from unittest.mock import patch, Mock
HERE=pathlib.Path(__file__).parent
def load(name,file):
 spec=importlib.util.spec_from_file_location(name,HERE/file)
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
w=load("worker","signal-worker.py")
g=load("grading","score-candidates.py")
def event(final=True):
 return {"id":"123","links":[{"href":"https://www.espn.com/game/123"}],"competitions":[{"date":"2026-12-22T01:15:00Z","status":{"type":{"completed":final,"state":"post" if final else "in","name":"STATUS_FINAL" if final else "STATUS_IN_PROGRESS"}},"competitors":[{"team":{"id":"1","displayName":"Chiefs"},"score":"24"},{"team":{"id":"2","displayName":"Patriots"},"score":"17"}]}]}
def pick(**kw):
 return dict({"id":"p","sport":"NFL","gameDate":"2026-12-21","eventId":"123","team":"Chiefs","opponent":"Patriots","market":"spreads","line":-4.5,"quotedPrice":-125},**kw)
def box(stat,labels,name,values,team="1"):
 return {"boxscore":{"players":[{"team":{"id":team},"statistics":[{"name":stat,"labels":labels,"athletes":[{"athlete":{"displayName":name},"stats":values}]}]}]}}
class Tests(unittest.TestCase):
 def exercise_lane(self,lane,launch_error=False,exit_code=0):
  order=[]
  db=Mock()
  db.get_json.side_effect=lambda *a,**k: order.append("claim") or {}
  podcast=Mock()
  podcast.ROOT.mkdir.side_effect=lambda **k: order.append("work") or (_ for _ in ()).throw(RuntimeError("end fixture"))
  def launch(*a,**k):
   order.append("grade")
   if launch_error:raise OSError()
   return Mock(wait=lambda:order.append("wait") or exit_code)
  with patch.dict(os.environ),patch.object(w,"module",side_effect=lambda name,file:db if name=="db" else podcast),patch.object(w.subprocess,"Popen",side_effect=launch):
   with self.assertRaisesRegex(RuntimeError,"end fixture"):w.run_lane(lane)
  return order
 def test_parallel_start(self):
  self.assertEqual(self.exercise_lane("fresh"),["claim","grade","work","wait"])
  self.assertEqual(self.exercise_lane("archive"),["claim","work"])
 def test_grader_launch_failure_does_not_block(self):
  self.assertEqual(self.exercise_lane("fresh",launch_error=True),["claim","grade","work"])
 def test_grader_exit_failure_does_not_block(self):
  self.assertEqual(self.exercise_lane("fresh",exit_code=1),["claim","grade","work","wait"])
 def test_original_line_odds_and_history(self):
  p=pick();c=g.settle(p,[event()]);self.assertEqual(c["result"],"Win")
  old={"id":"old","result":"Loss","line":3.5}
  d={"pendingPicks":[p],"history":[old]}
  g.apply_settlements(d,{"p":c})
  self.assertEqual(d["history"][0],old);self.assertEqual(d["history"][1]["line"],-4.5);self.assertEqual(d["history"][1]["quotedPrice"],-125);self.assertEqual(d["pendingPicks"],[])
 def test_live_game_not_settled(self):
  self.assertIsNone(g.settle(pick(),[event(False)]))
 def test_teaser(self):
  p=pick(market="same-game teaser",direction="under",selection="Chiefs -4.5 & Under 42.5 (same-game teaser)")
  self.assertEqual(g.settle(p,[event()])["result"],"Win")
 def test_interception_and_rushing(self):
  p=pick(market="player prop",player="Patrick Mahomes",direction="yes",line=None,selection="Patrick Mahomes Yes interception")
  b=box("passing",["YDS","INT"],"Patrick Mahomes",["250","1"])
  self.assertEqual(g.settle(p,[event()],b)["result"],"Win")
  b["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"][1]="0"
  self.assertEqual(g.settle(p,[event()],b)["result"],"Loss")
  p=pick(market="player prop",team="Patriots",opponent="Chiefs",player="Rhamondre Stevenson",direction="over",line=51.5,selection="Rhamondre Stevenson Over 51.5 rushing yards")
  b=box("rushing",["CAR","YDS"],"Rhamondre Stevenson",["18","56"],team="2")
  self.assertEqual(g.settle(p,[event()],b)["observed"],56)
  self.assertEqual(g.settle(p,[event()],b)["result"],"Win")
  self.assertIsNone(g.settle(p,[event()],{}))
  self.assertIsNone(g.settle(p,[event(False)],b))
 def test_missing_prop_stat_not_zero(self):
  p=pick(market="player prop",player="Patrick Mahomes",direction="yes",line=None,selection="Patrick Mahomes Yes interception")
  self.assertIsNone(g.settle(p,[event()],box("passing",["YDS"],"Patrick Mahomes",["250"])))
if __name__=="__main__":unittest.main()
