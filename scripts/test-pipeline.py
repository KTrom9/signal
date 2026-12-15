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
 def test_publisher_word_segments(self):
  raw=b'{"segments":[{"speaker":0,"words":[{"start":1,"end":2,"text":"Hello"},{"start":2,"end":3,"text":"world"}]}]}'
  self.assertEqual(p.published_segments(raw),[{"start":1,"end":3,"text":"Hello world","speaker":0}])
 def test_vtt_segments(self):
  raw=b"WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nExample transcript\n\n00:00:04.000 --> 00:00:06.000\nNext segment\n"
  self.assertEqual(len(p.published_segments(raw)),2)
 def test_reject_nontranscript(self):
  self.assertEqual(p.published_segments(b"<html>Not found</html>"),[])

 q=module("immediate","publish-transcript.py")
 def test_immediate_explicit_only(self):
  ep={"model":"publisher transcript","complete":True,"segments":[{"start":12,"text":"Speaker 1: My pick is the Buffalo Bills minus 2.5 (-110)."},{"start":16,"text":"Speaker 1: That is the official selection."},{"start":18,"text":"Speaker 2: I might bet the Jets minus 3."},{"start":25,"text":"Speaker 1: Last week I bet the Bills minus 2.5."},{"start":30,"text":"Speaker 1: I took the Bears plus 3 if the weather improves."}]}
  self.assertEqual(self.q.declarations(ep),[{"alias":"Buffalo Bills","line":-2.5,"quotedPrice":-110,"seconds":12}])
  self.assertEqual(self.q.declarations(dict(ep,complete=False)),[])
  self.assertEqual(self.q.declarations(dict(ep,model="faster-whisper")),[])
  self.assertEqual(self.q.declarations({"model":"publisher transcript","complete":True,"segments":[{"start":1,"text":"My pick is the Bills minus 3. Only if the quarterback plays."}]}),[])
 def test_immediate_unique_match(self):
  now=self.q.iso("2026-12-15T20:00:00Z")
  e={"id":"1","competitions":[{"date":"2026-12-20T18:00:00Z","status":{"type":{"state":"pre"}},"competitors":[{"team":{"displayName":"Buffalo Bills","name":"Bills"}},{"team":{"displayName":"Chicago Bears","name":"Bears"}}]}]}
  events=[("NFL",e,"https://example.invalid")]
  c={"alias":"Buffalo Bills","line":-2.5}
  self.assertEqual(self.q.match(c,events,now,now)[2:4],("Buffalo Bills","Chicago Bears"))
  self.assertIsNone(self.q.match(c,events+events,now,now))
 def test_immediate_merge_preserves_records(self):
  now=self.q.iso("2026-12-15T20:00:00Z")
  prior={"source":"Sharp or Square","date":"2026-12-14","url":"https://example.invalid/old","calls":[{"selection":"old"}]}
  d={"episodes":[prior],"history":[{"id":"historical"}],"pendingPicks":[{"id":"pending"}]}
  ep={"source":"Sharp or Square","date":"2026-12-15","guid":"new","publishedAt":"2026-12-15T18:00:00Z","title":"NFL preview","sourceUrl":"https://example.invalid/new"}
  c={"id":"new-pick","source":"Sharp or Square","date":"2026-12-15","team":"Buffalo Bills","opponent":"Chicago Bears","market":"spreads","line":-2.5}
  self.assertTrue(self.q.merge(d,ep,[c,c],now))
  self.assertEqual(len(d["pendingPicks"]),2)
  self.assertEqual(d["history"],[{"id":"historical"}])
  self.assertEqual(d["episodeArchive"],[prior])
  self.assertFalse(self.q.merge(d,ep,[c],now))

 def test_60_day_cutoff_and_retention(self):
  now=p.dt.datetime(2026,12,15,19,0,tzinfo=p.UTC)
  old={"source":"The Daily Juice","date":"2026-10-16","publishedAt":"2026-10-16T06:00:00+00:00"}
  edge=dict(old,date="2026-10-17",publishedAt="2026-10-17T06:00:00+00:00")
  self.assertFalse(p.in_window(old,now))
  self.assertTrue(p.in_window(edge,now))
  self.assertIs(p.choose_next([old,edge],{"lastAttempt":{}},now,lambda r:False),edge)
  self.assertEqual(len([old,edge]),2)
  self.assertFalse(self.q.review_window(old["date"],now))
  self.assertTrue(self.q.review_window(edge["date"],now))
 def test_conversational_review_leads_not_auto_picks(self):
  ep={"complete":True,"model":"publisher transcript","segments":[{"start":0,"end":2,"text":"We talked about last week."},{"start":2,"end":4,"text":"Give me"},{"start":4,"end":6,"text":"Utah State plus six."},{"start":6,"end":8,"text":"I'll lay it with the Vols."},{"start":8,"end":10,"text":"Our plays for today."}]}
  self.assertTrue(self.q.review_leads(ep))
  self.assertEqual(self.q.declarations(ep),[])
  self.assertEqual(self.q.review_leads(dict(ep,complete=False)),[])
if __name__=="__main__":unittest.main()
