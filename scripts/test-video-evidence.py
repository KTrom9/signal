from pathlib import Path
import unittest,runpy,datetime as dt
from unittest.mock import patch
def load(name):
 return runpy.run_path(str(Path(__file__).with_name(name+'.py')))
p=load('publish-transcript')
t=load('transcribe-podcasts')
w=load('signal-worker')
yt=t['YT']
ep=dict(title="Penn State vs Kentucky 12/30/26 College Football Music City Bowl Best Bets",date='2026-12-30',registeredSource=True,sourcePlatform='Podcast',youtubeVideoId="abcdefghijk",id="sample",sourceUrl="https://www.youtube.com/watch?v=abcdefghijk")
quote="I'm going to take Penn State in this one to win against Kentucky."
class Video(unittest.TestCase):
 def test_win(self):
  pick=p['matchup_declaration'](ep,19,quote)
  self.assertEqual((pick['alias'],pick['opponentAlias'],pick['market'],pick['line']),('Penn State','Kentucky','moneyline',None))
 def test_no_guesses(self):
  for q in ("I'll take them to cover.","Give me the over here.","Give me Penn State if Smith starts.","Give me Miami to win.","Give me Penn State to win against Boston."):
   self.assertIsNone(p['matchup_declaration'](ep,1,q))
  self.assertIsNone(p['matchup_declaration'](dict(ep,date="2026-12-29"),1,quote))
 def test_total(self):
  self.assertEqual(p['matchup_declaration'](ep,1,"I'll take the over 53.5.")['line'],53.5)
 def test_description(self):
  with patch.dict(t['SHOW_NOTES'],sample="Buy our picks now\nFree pick: Kentucky ML"):
   _,cues=t['written_recap'](ep)
   self.assertEqual(p['declarations'](dict(ep,model='publisher recap',segments=cues))[0]['alias'],'Kentucky')
  with patch.dict(t['SHOW_NOTES'],sample="Visit this site for our premium picks"):
   self.assertIsNone(t['written_recap'](ep))
 def test_access(self):
  for reason,expected in [('Join this channel to get access to members-only content','members_only'),('This video is private','private'),('Video removed by the uploader','deleted'),('Sign in to confirm you’re not a bot',None)]:
   self.assertEqual(yt.access_restriction({'playabilityStatus':dict(status='LOGIN_REQUIRED',reason=reason)}),expected)
 def test_block(self):
  row=ep.copy()
  with patch.object(yt,'library_transcript',side_effect=type('RequestBlocked',(Exception,),{})()),patch.object(yt,'transcript_panel') as panel:
   self.assertIsNone(yt.transcript(row))
   panel.assert_not_called()
   self.assertNotIn('youtubeRestriction',row)
 def test_preserve_retry(self):
  now=dt.datetime.now(dt.timezone.utc)
  row=dict(ep,youtubeRetrievalVersion=3,publisherRetryAfter=(now+dt.timedelta(hours=1)).isoformat())
  w['requeue_targeted']({'episodes':{'sample':row}}, {})
  self.assertFalse(t['publisher_retry_due'](row,now))
 def test_podserve(self):
  d=load('onboarding-discovery')
  runner=load('onboarding-runner')
  url="https://www.podserve.fm/feeds/tonys-picks-best-bets-WIb78NrJ.rss"
  runner['validate_feed_url'](d['resolve_source'](url)['feeds'][0]['feed_url'])
  with self.assertRaises(ValueError):runner['validate_feed_url'](url.replace('.fm/','.fm.fake.org/'))
if __name__=='__main__':unittest.main()
