import datetime as dt
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

base = Path(__file__).parent
p = runpy.run_path(str(base/'transcribe-podcasts.py'))
worker = runpy.run_path(str(base/'signal-worker.py'))
yt = p['YT']
vid = 'abcdefghijk'
now = dt.datetime.now(dt.timezone.utc)


class Fallback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.row = dict(id='test', youtubeVideoId=vid, audioUrl='', publisherOnly=True,
                        eligible=True, source='sample', date=now.astimezone(p["ET_ZONE"]).date().isoformat(),
                        publishedAt=now.isoformat(), publisherAttempts=5, publisherBlocked=True,
                        transcriptLinks=[dict(type='youtube/captions',url='https://www.youtube.com/watch?v='+vid)])
        self.state = {'episodes':{'test':self.row}}
        for ctx in (patch.dict(p['batch_publisher'].__globals__,ROOT=root,STATE=root/'state'),
                    patch.object(yt,'library_transcript',return_value=None),
                    patch.object(yt,'transcript_panel',side_effect=ValueError('HTTP 400')),
                    patch.object(yt,'caption_transcript',side_effect=ValueError('metadata unavailable'))):
            ctx.start()
            self.addCleanup(ctx.stop)

    def attempt(self, audio=False, raw=b''):
        with patch.object(yt,'fetch',return_value=raw), patch.object(yt,'public_audio',return_value=audio) as probe:
            p['batch_publisher'](self.state,now)
            return probe.call_count

    def test_timed_text_first(self):
        self.assertEqual(self.attempt(raw=b'{"events":[{"tStartMs":0,"dDurationMs":500,"segs":[{"utf8":"pick"}]}]}'),0)
        self.assertTrue(p['complete'](self.row))

    def test_library_short_circuits_panel_and_audio(self):
        yt.library_transcript.return_value=('url',[dict(start=0,end=2,text="test")])
        self.assertEqual(self.attempt(),0)
        self.assertTrue(p['complete'](self.row))
        yt.transcript_panel.assert_not_called()
        self.assertEqual(self.row['youtubeRoute'],'library')

    def test_http_details_are_sanitized(self):
        from urllib.error import HTTPError
        from io import BytesIO
        secret = b'{"error":{"status":"INVALID_ARGUMENT","message":"invalid argument key=secret"}}'
        yt.transcript_panel.side_effect=HTTPError('https://example.com?key=secret',400,'secret',{},BytesIO(secret))
        self.attempt()
        self.assertIn('HTTP 400 INVALID_ARGUMENT',self.row['youtubeDiagnostics']['panel'])
        self.assertNotIn('secret',str(self.row))
        self.assertEqual(self.row['youtubeDiagnostics']['timedtext'],'Empty')

    def test_audio_uses_a_new_session_and_separate_player(self):
        fmt = dict(mimeType='audio/mp4',url='https://x.googlevideo.com/videoplayback')
        player = dict(playabilityStatus=dict(status='OK'),streamingData=dict(adaptiveFormats=[fmt]))
        with patch.object(yt,'video_metadata',side_effect=ValueError('Missing player data')), \
             patch.object(yt,'public_player',return_value=player) as reader:
            self.assertEqual(yt.audio_url(vid),fmt['url'])
            reader.assert_called_once_with(vid)

    def test_denied_audio_never_triggers_sandbox(self):
        from urllib.error import HTTPError
        with patch.object(yt,'fetch',return_value=b''), patch.object(yt,'public_audio',
                side_effect=HTTPError('https://media/?sig=secret',403,'secret',{},None)):
            p['batch_publisher'](self.state,now)
        self.assertEqual(self.row['youtubeDiagnostics']['audio'],'HTTP 403')
        self.assertFalse(self.row['youtubeAudioReady'])
        self.assertNotIn('secret',str(self.row))

    def test_public_audio(self):
        self.assertEqual(self.attempt(True),1)
        worker['requeue_targeted'](self.state,{})
        import types
        self.assertEqual(worker['audio_candidates'](self.state,types.SimpleNamespace(**p),now,'fresh'),[self.row])
        self.assertEqual(self.attempt(),0)

    def test_exhausted_old_version_retries_once(self):
        self.assertEqual(self.attempt(),1)
        self.assertEqual(self.row['state'],'retrieval_failed')
        self.assertNotIn('allowlisted',self.row['publisherError'])
        self.assertEqual(self.attempt(),0)
        self.assertEqual(self.row['publisherAttempts'],1)

    def test_rss_preferred(self):
        self.row.update(audioUrl='https://publisher.example/audio',publisherAttempts=0)
        self.assertEqual(self.attempt(),0)
        self.assertFalse(self.row['publisherOnly'])

    def test_reject_untrusted_media(self):
        fmt = dict(mimeType='audio/mp4',url='https://x.googlevideo.com.example.org/videoplayback')
        player = dict(playabilityStatus=dict(status='OK'),streamingData=dict(adaptiveFormats=[fmt]))
        with patch.object(yt,'video_metadata',return_value=('',player,{},{})):
            self.assertIsNone(yt.audio_url(vid))
            fmt['url']='https://x.googlevideo.com/videoplayback'
            self.assertEqual(yt.audio_url(vid),fmt['url'])


if __name__=='__main__':
    unittest.main()
