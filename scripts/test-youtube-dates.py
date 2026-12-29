import datetime as dt,runpy,unittest
from unittest.mock import patch
from pathlib import Path
discover=runpy.run_path(str(Path(__file__).with_name('youtube-retrieval.py')))['discover']
url='https://www.youtube.com/playlist?list=PL123456789012'
now=dt.datetime.fromisoformat('2026-12-29T01:00:00+00:00')
vid='abcdefghijk'
feed=b'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015"><entry><yt:videoId>abcdefghijk</yt:videoId><published>2026-12-29T00:00:00Z</published><title>Show</title></entry></feed>'
class Test(unittest.TestCase):
 def check(self,cfg,xml=feed,caption=None):
  with patch.dict(discover.__globals__,fetch=lambda u:xml if 'feeds/' in u else b'',playlist_ids=lambda *a:[vid],video_metadata=lambda v:('url',{},dict(title='fallback'),dict(publishDate='2026-12-27')),transcript=lambda r:caption):
   return discover('show',url,now,'2026-12-22',cfg)
 def test_atom(self):
  self.assertEqual(self.check({})[0]['date'],'2026-12-28')
  self.assertEqual(self.check({},feed.replace(b'12-29',b'12-19')),[])
 def test_fallback(self):self.assertEqual(self.check({},b'bad')[0]['title'],'fallback')
 def test_trial(self):
  cfg={'caption_trial':True}
  with self.assertRaisesRegex(ValueError,'No usable'):self.check(cfg)
  self.assertEqual(cfg['_trial'],dict(tested=1,usable=False))
  self.check(cfg,caption=('url',[{'text':'Give me Detroit'}]))
  self.assertTrue(cfg['_trial']['usable'])
if __name__=='__main__':unittest.main()
