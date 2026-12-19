import importlib.util, pathlib, tempfile, unittest, datetime as dt, json, io, email.utils
spec=importlib.util.spec_from_file_location("worker",pathlib.Path(__file__).with_name("signal-worker.py"))
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
class WorkerTests(unittest.TestCase):
 def test_cleanup_verified_and_keep_partial(self):
  now=dt.datetime(2026,12,18,tzinfo=dt.timezone.utc)
  verified={"id":"a","guid":"g","state":"transcribed"}
  partial={"id":"b","guid":"h","state":"partial"}
  state={"episodes":{"a":verified,"b":partial}}
  queue={"g":{"evaluationComplete":True,"autoVerifiedIds":["p"],"reviewLeadCount":1,"declarations":[{"quotation":"temporary evidence"}]}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d)
   (root/"a.json").write_text(json.dumps({"complete":True,"segments":[{"text":"temporary"}]}))
   (root/"b.json").write_text(json.dumps({"complete":False,"segments":[{"text":"partial"}]}))
   saved=worker.checkpoint_after_receipt(state,queue,root,[{"id":"p","episodeGuid":"g"}],now)
   self.assertTrue(verified["processingComplete"]);self.assertFalse((root/"a.json").exists())
   self.assertEqual(set(saved["transcripts"]),{"b"});self.assertNotIn("declarations",queue["g"])
 def test_no_unverified_completion(self):
  ep={"id":"a","guid":"g"}
  self.assertFalse(worker.finish_episode(ep,{"evaluationComplete":True,"autoVerifiedIds":["missing"]},[],dt.datetime.now(dt.timezone.utc)))
  self.assertFalse(worker.finish_episode(ep,{"evaluationComplete":True,"reviewLeadCount":3},[],dt.datetime.now(dt.timezone.utc)))
 def test_requeue_blocked_audio(self):
  ep={"id":"a","guid":"g","eligible":False,"publisherOnly":True,"audioUrl":"https://example.invalid/a","retrievalBlocker":"20-minute explicit-picks fallback","retryAfter":"later"}
  state={"episodes":{"a":ep}};worker.requeue_targeted(state,{})
  self.assertTrue(ep["eligible"]);self.assertFalse(ep["publisherOnly"]);self.assertNotIn("retryAfter",ep)
 def test_true_no_supported_picks(self):
  ep={"id":"a","guid":"g"}
  self.assertTrue(worker.finish_episode(ep,{"evaluationComplete":True,"reviewLeadCount":0,"explicitCandidates":0},[],dt.datetime.now(dt.timezone.utc)))
 def test_large_feed_streams_only_recent_items(self):
  p=worker.module("podcast","transcribe-podcasts.py")
  days=[dt.datetime(2026,12,18,tzinfo=dt.timezone.utc),dt.datetime(2026,12,17,tzinfo=dt.timezone.utc)]+[dt.datetime(2026,9,1,tzinfo=dt.timezone.utc)]*15
  body="<rss><channel>"+"".join("<item><title>"+str(i)+"</title><pubDate>"+email.utils.format_datetime(t)+"</pubDate></item>" for i,t in enumerate(days))+"</channel></rss>"
  rows=p.recent_simplecast_items(io.BytesIO(body.encode()),"2026-10-20")
  self.assertEqual([row.findtext("title") for row in rows],["0","1"])
 def test_large_audio_requeues_existing_revision(self):
  ep={"id":"a","guid":"g","eligible":True,"audioUrl":"https://example.invalid/a","error":"Response exceeds bounded size","retryAfter":"later","targetedRecoveryRevision":1}
  worker.requeue_targeted({"episodes":{"a":ep}}, {})
  self.assertNotIn("retryAfter",ep);self.assertEqual(ep["state"],"queued")
 def test_recap_extracts_named_forward_picks(self):
  p=worker.module("podcast","transcribe-podcasts.py")
  q=worker.module("publisher","publish-transcript.py")
  from unittest.mock import patch
  row={"id":"a","source":"Sports Gambling Podcast","date":"2026-12-19","title":"Sports Gambling Podcast LIVE On VSIN (12-18-26) | SGP Live on VSIN","registeredHosts":["Sean Green","Ryan Kramer"]}
  html=b"<h1>Sports Gambling Podcast LIVE On VSIN (12-18-26)</h1><p>Sean Green backs the Browns +3 against the Giants, and Ryan Kramer lays the 3 with New York.</p><p>Last week Sean Green took the Bills -4.</p>"
  with patch.object(p,"read_url",return_value=html):
   url,segments=p.written_recap(row)
  self.assertTrue(url.endswith("/sports-gambling-podcast-live-on-vsin-12-18-26/"))
  calls=q.declarations({**row,"model":"publisher recap","complete":True,"segments":segments})
  self.assertEqual([(c["recapSpeaker"],c["line"]) for c in calls],[("Sean Green",3),("Ryan Kramer",-3)])
 def test_recap_cleanup_does_not_complete_episode(self):
  now=dt.datetime(2026,12,19,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","recapAttempted":True}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);(root/"a.json").write_text(json.dumps({"complete":True,"model":"publisher recap"}))
   worker.checkpoint_after_receipt({"episodes":{"a":ep}},{"g":{"evaluationComplete":True,"autoVerifiedIds":["p"]}},root,[{"id":"p","episodeGuid":"g"}],now)
   self.assertFalse(ep.get("processingComplete"));self.assertFalse((root/"a.json").exists())
 def test_stream_compressed_chunk(self):
  import shutil,subprocess
  ffmpeg=shutil.which("ffmpeg")
  if not ffmpeg:self.skipTest("ffmpeg unavailable")
  p=worker.module("podcast","transcribe-podcasts.py")
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);source=root/"source.wav"
   subprocess.run([ffmpeg,"-v","error","-f","lavfi","-i","sine=frequency=440:duration=3",str(source)],check=True)
   pcm=p.stream_audio_chunk(source,1,1,ffmpeg,root)
   self.assertAlmostEqual(len(pcm)/64000,1,places=1)
   self.assertFalse((root/"segment.mp3").exists())
if __name__=="__main__":unittest.main()

