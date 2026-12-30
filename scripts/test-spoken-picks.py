import runpy, unittest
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
if __name__=='__main__':unittest.main()
