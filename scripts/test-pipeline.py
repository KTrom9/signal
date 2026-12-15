import unittest,importlib.util
from pathlib import Path
def module(name,file):
 spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(file));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
g=module("grade","score-candidates.py")
p=module("podcast","transcribe-podcasts.py")
class PipelineTests(unittest.TestCase):
 def setUp(self):
  self.pick={"id":"a","gameDate":"2026-12-15","sport":"NBA","team":"AAA","opponent":"BBB","market":"spreads","line":-3}
  self.event={"id":"e","date":"2026-12-16T01:00:00Z","competitions":[{"status":{"type":{"completed":True,"state":"post","name":"STATUS_FINAL"}},"competitors":[{"team":{"abbreviation":"AAA"},"score":"100"},{"team":{"abbreviation":"BBB"},"score":"97"}]}]}
 def test_push(self):self.assertEqual(g.settle(self.pick,[self.event])["result"],"Push")
 def test_win_loss(self):
  self.assertEqual(g.settle(dict(self.pick,line=-2),[self.event])["result"],"Win")
  self.assertEqual(g.settle(dict(self.pick,line=-4),[self.event])["result"],"Loss")
 def test_inprogress(self):
  self.event["competitions"][0]["status"]["type"]["completed"]=False
  self.assertIsNone(g.settle(self.pick,[self.event]))
 def test_wrong_date_team_and_duplicate(self):
  self.assertIsNone(g.settle(dict(self.pick,gameDate="2026-12-14"),[self.event]))
  self.assertIsNone(g.settle(dict(self.pick,team="CCC"),[self.event]))
  self.assertIsNone(g.settle(self.pick,[self.event,self.event]))
 def test_total_and_market_guard(self):
  self.assertEqual(g.settle(dict(self.pick,market="Team total",direction="over",line=99),[self.event])["result"],"Win")
  self.assertIsNone(g.settle(dict(self.pick,market="First-half team total"),[self.event]))
 def test_all_sources(self):self.assertEqual(len(p.FEEDS),3)
 def test_release_window_priority(self):
  now=p.dt.datetime(2026,12,15,19,0,tzinfo=p.UTC)
  def row(src,date,stamp,priority=0):
   return {"source":src,"date":date,"publishedAt":stamp,"priority":priority}
  old=row("Kickoff with Boomer and Valenti","2026-12-11","2026-12-11T15:01:00+00:00")
  juice=row("The Daily Juice","2026-12-15","2026-12-15T06:31:00+00:00")
  sharp=row("Sharp or Square","2026-12-15","2026-12-15T18:12:00+00:00")
  self.assertEqual(p.preferred_source(now),"Sharp or Square")
  self.assertIs(p.choose_next([old,juice,sharp],{"lastAttempt":{}},now,lambda r:False),sharp)
  self.assertIs(p.choose_next([old,juice],{"lastAttempt":{}},now,lambda r:False),juice)
  self.assertEqual(p.preferred_source(p.dt.datetime(2026,12,11,16,0,tzinfo=p.UTC)),"Kickoff with Boomer and Valenti")
  self.assertEqual(p.preferred_source(p.dt.datetime(2026,12,14,2,17,tzinfo=p.UTC)),"Sharp or Square")
  self.assertEqual(p.preferred_source(p.dt.datetime(2026,12,15,7,0,tzinfo=p.UTC)),"The Daily Juice")
if __name__=="__main__":unittest.main()
