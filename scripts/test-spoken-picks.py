import runpy, unittest, json, time, io
from unittest.mock import patch
from pathlib import Path
p=runpy.run_path(str(Path(__file__).with_name('publish-transcript.py')))
class Spoken(unittest.TestCase):
 def parse(self,text):
  return p['declarations'](dict(complete=True,segments=[dict(start=4,text=text)]))
 def test_sides(self):
  for text,name,line in [("I'm laying it with the the Gophers minus 21 and a half.","Gophers",-21.5),("Give me Campbell. I got plus 18 and a half at Mississippi State.","Campbell",18.5),("I'm also on UL Monroe plus 27 and a half against Oklahoma.","UL Monroe",27.5)]:
   c=self.parse(text)[0]
   self.assertEqual((c['alias'],c['line'],c['quotation']),(name,line,text))
 def test_pair(self):
  c=self.parse("Give me the over 60 with Houston and Oregon in that matchup there.")[0]
  self.assertEqual((c['alias'],c['opponentAlias'],c['direction'],c['line']),('Houston','Oregon','over',60))
  for text in ("I lean over 60 with Houston and Oregon.","Give me the over 60 with Houston and Oregon if he plays.","Give me Campbell. I might take plus 18.5."):
   self.assertFalse(self.parse(text))
 def test_open(self):
  c=dict(direction='over',spokenPair=['Xavier','Butler'])
  odd={'close':{'line':'o150.5'}}
  ev=dict(id='42',competitions=[dict(competitors=[dict(team=dict(name=t)) for t in c['spokenPair']],odds=[dict(total=dict(over=odd))])])
  read=lambda:p['opening_total']([('NCAAB',ev,'')],'NCAAB','42',c)
  self.assertIsNone(read())
  odd['open']={'line':'o148.5'}
  self.assertEqual(read(),148.5)
  c['spokenPair'][0]='Miami'
  self.assertIsNone(read())
 def test_archived_open_line_cached(self):
  c=dict(direction="over",spokenPair=["Xavier","Butler"])
  ev=dict(id="42",competitions=[dict(competitors=[dict(team=dict(name=t)) for t in c["spokenPair"]],odds=[dict(total=dict(over=dict(close=dict(line="o150.5"))))])])
  cache={}
  payload=dict(header=dict(id="42"),pickcenter=[dict(total=dict(over=dict(open=dict(line="o148.5"))))])
  with patch("urllib.request.urlopen",return_value=io.BytesIO(json.dumps(payload).encode())) as fetch:
   for _ in range(2):
    self.assertEqual(p["opening_total"]([("NCAAB",ev,"")],"NCAAB","42",c,cache,time.monotonic()+30),148.5)
   fetch.assert_called_once()
 def test_same_transcript_same_picks(self):
  cases=[
   ("NFL Week 10 Picks","Lions lay in two and a half against the Pats. I'll take the Lions."),
   ("FINAL NFL WEEK 9 Bets","Our final five, it's going to be the New York Jets plus 10.5 against the Kansas City Chiefs."),
   ("Saturday College Football Best Bets","Plays for today on a Saturday. We're going Iowa minus two and a half at home."),
   ("Daily picks","Give me the over 60 with Houston and Oregon in that matchup there. I'm laying it with the Gophers minus 21 and a half."),
   ("NHL Picks","I will take the Bruins moneyline. I might take the Islanders moneyline.")
  ]
  for title,words in cases:
   for model in ("publisher transcript","faster-whisper small.en int8"):
    ep=dict(title=title,complete=True,model=model,segments=[dict(start=0,text="Welcome."),dict(start=80,text=words),dict(start=110,text="Goodbye.")])
    baseline=p['declarations'](dict(ep,source="The Daily Juice"))
    self.assertTrue(baseline,title)
    for source,platform in [("Sharp or Square","Podcast"),("Kickoff with Boomer and Valenti","Podcast"),("Sports Gambling Podcast","Podcast"),("The VSiN Daily: Morning Bets","Podcast"),("Tony's Picks Best Bets","Podcast"),("New YouTube Channel","YouTube")]:
     self.assertEqual(p['declarations'](dict(ep,source=source,registeredSource=True,sourcePlatform=platform)),baseline,(title,source))
if __name__=='__main__':unittest.main()
