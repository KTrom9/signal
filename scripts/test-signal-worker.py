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
 def test_expire_old_cached_text_without_losing_retry_metadata(self):
  now=dt.datetime(2026,12,19,tzinfo=dt.timezone.utc)
  state={"episodes":{"a":{"id":"a","guid":"g","state":"transcribed","recapAttempted":True},"b":{"id":"b","guid":"h","processingComplete":True},"c":{"id":"c","guid":"i","state":"partial"}}}
  queue={"g":{"unresolvedCandidates":[{"reason":"retry"}]}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d)
   for key,age in (("a",48),("b",1),("c",47)):
    (root/(key+".json")).write_text(json.dumps({"transcribedAt":(now-dt.timedelta(hours=age)).isoformat(),"segments":[{"text":"temporary"}]}))
   self.assertEqual(worker.expire_cached_transcripts(state,queue,root,now),2)
   self.assertEqual({f.stem for f in root.glob("*.json")},{"c"})
   self.assertEqual(state["episodes"]["a"]["state"],"queued")
   self.assertEqual(queue["g"]["unresolvedCandidates"][0]["reason"],"retry")
   self.assertFalse(state["episodes"]["a"].get("processingComplete"))
 def test_no_picks_cleanup_and_metadata_retention(self):
  now=dt.datetime(2026,12,19,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","state":"transcribed"}
  queue={"g":{"evaluationComplete":True,"explicitCandidates":0,"reviewLeadCount":0,"transcriptId":"a","transcriptVersion":"v"}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d)
   (root/"a.json").write_text(json.dumps({"complete":True,"segments":[{"text":"temporary"}]}))
   saved=worker.checkpoint_after_receipt({"episodes":{"a":ep}},queue,root,[],now)
   self.assertEqual(saved["transcripts"],{})
   self.assertTrue(ep["processingComplete"])
   self.assertEqual(queue["g"]["state"],"full_review_complete")
   self.assertEqual(queue["g"]["transcriptId"],"a")
   self.assertEqual(queue["g"]["linkedSelectionCount"],0)
 def test_invalid_timestamp_expires_from_first_observation(self):
  now=dt.datetime(2026,12,19,tzinfo=dt.timezone.utc)
  state={"episodes":{"a":{"id":"a","guid":"g","state":"partial","retryAfter":"later"}}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);path=root/"a.json"
   path.write_text(json.dumps({"transcribedAt":"invalid","segments":[{"text":"temporary"}]}))
   (root/"orphan.json").write_text("{}")
   self.assertEqual(worker.expire_cached_transcripts(state,{},root,now),1)
   self.assertEqual(worker.expire_cached_transcripts(state,{},root,now+dt.timedelta(hours=47)),0)
   self.assertEqual(json.loads(path.read_text())["cacheObservedAt"],now.isoformat())
   self.assertEqual(worker.expire_cached_transcripts(state,{},root,now+dt.timedelta(hours=48)),1)
   self.assertEqual(state["episodes"]["a"]["retryAfter"],"later")
   self.assertEqual(state["episodes"]["a"]["state"],"queued")
 def test_keep_complete_transcript_when_review_is_retryable(self):
  now=dt.datetime(2026,12,18,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","state":"transcribed"}
  queue={"g":{"state":"announced_card_reviewed_unresolved","evaluationComplete":True,"retryAfter":now.isoformat(),"unresolvedCandidates":[{"quotation":"temporary evidence","reason":"no_unique_context_supported_event"}],"reviewLeadCount":1}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d)
   (root/"a.json").write_text(json.dumps({"complete":True,"model":"publisher transcript","segments":[{"text":"temporary"}]}))
   saved=worker.checkpoint_after_receipt({"episodes":{"a":ep}},queue,root,[],now)
   self.assertTrue((root/"a.json").exists())
   self.assertIn("a",saved["transcripts"])
   self.assertEqual(queue["g"]["unresolvedCandidates"][0]["reason"],"no_unique_context_supported_event")
 def test_no_unverified_completion(self):
  ep={"id":"a","guid":"g"}
  self.assertFalse(worker.finish_episode(ep,{"evaluationComplete":True,"autoVerifiedIds":["missing"]},[],dt.datetime.now(dt.timezone.utc)))
  self.assertFalse(worker.finish_episode(ep,{"evaluationComplete":True,"unresolvedCandidates":[{"quotation":"ambiguous"}]},[],dt.datetime.now(dt.timezone.utc)))
  self.assertTrue(worker.finish_episode(ep,{"evaluationComplete":True,"expectedAnnouncedCount":5,"reviewLeadCount":3},[],dt.datetime.now(dt.timezone.utc)))
 def test_compacted_title_count_is_not_a_retry_gate(self):
  p=worker.module("publisher","publish-transcript.py")
  item={"expectedAnnouncedCount":5,"linkedSelectionCount":1,"state":"announced_card_reviewed"}
  self.assertFalse(p.retryable(item))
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
 def test_zero_pick_recap_falls_back_to_audio(self):
  now=dt.datetime(2026,12,20,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","recapAttempted":True,"publisherOnly":True,"audioUrl":"https://example.invalid/a"}
  queue={"g":{"evaluationComplete":True,"explicitCandidates":0}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);(root/"a.json").write_text(json.dumps({"complete":True,"model":"publisher recap","segments":[{"text":"Picks discussed"}]}))
   saved=worker.checkpoint_after_receipt({"episodes":{"a":ep}},queue,root,[],now)
   self.assertFalse(ep.get("processingComplete"));self.assertTrue(ep["recapAudioRequired"])
   self.assertFalse(ep["publisherOnly"]);self.assertEqual(ep["state"],"queued")
   self.assertEqual(queue["g"]["state"],"full_review_required");self.assertEqual(saved["transcripts"],{})
   (root/"a.json").write_text(json.dumps({"complete":True,"model":"faster-whisper small.en int8"}))
   queue["g"]={"evaluationComplete":True,"explicitCandidates":0}
   worker.checkpoint_after_receipt({"episodes":{"a":ep}},queue,root,[],now)
   self.assertTrue(ep["processingComplete"]);self.assertNotIn("recapAudioRequired",ep)
 def test_recap_cleanup_completes_after_receipt(self):
  now=dt.datetime(2026,12,19,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","recapAttempted":True}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);(root/"a.json").write_text(json.dumps({"complete":True,"model":"publisher recap"}))
   worker.checkpoint_after_receipt({"episodes":{"a":ep}},{"g":{"evaluationComplete":True,"autoVerifiedIds":["p"]}},root,[{"id":"p","episodeGuid":"g"}],now)
   self.assertTrue(ep.get("processingComplete"));self.assertFalse((root/"a.json").exists())
 def test_recap_retained_while_context_is_unresolved(self):
  now=dt.datetime(2026,12,19,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","recapAttempted":True}
  queue={"g":{"evaluationComplete":True,"unresolvedCandidates":[{"reason":"no_unique_context_supported_event"}],"retryAfter":now.isoformat()}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);(root/"a.json").write_text(json.dumps({"complete":True,"model":"publisher recap"}))
   worker.checkpoint_after_receipt({"episodes":{"a":ep}},queue,root,[],now)
   self.assertFalse(ep.get("processingComplete"));self.assertTrue((root/"a.json").exists())
 def test_recovery_revision_requeues_compacted_blocker(self):
  ep={"id":"a","guid":"g","eligible":True,"audioUrl":"https://example.invalid/a","retryAfter":"later","publisherRetryAfter":"later","recapAttempted":True,"targetedRecoveryRevision":2}
  queue={"g":{"retryAfter":"later","retryReason":"unresolved_evidence","recoveryStatus":"temporarily_blocked"}}
  worker.requeue_targeted({"episodes":{"a":ep}},queue)
  self.assertEqual(ep["targetedRecoveryRevision"],3)
  self.assertNotIn("recapAttempted",ep)
  self.assertNotIn("retryAfter",ep);self.assertNotIn("publisherRetryAfter",ep)
  self.assertNotIn("retryAfter",queue["g"]);self.assertNotIn("recoveryStatus",queue["g"])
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
 def test_stream_resolves_signed_audio_redirect(self):
  p=worker.module("podcast","transcribe-podcasts.py")
  from unittest.mock import patch
  class Response:
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def geturl(self):return "https://cdn.example.invalid/signed.mp3"
  with tempfile.TemporaryDirectory() as d,patch.object(p.urllib.request,"urlopen",return_value=Response()),patch.object(p.subprocess if hasattr(p,"subprocess") else __import__("subprocess"),"run") as run:
   run.return_value=type("Result",(),{"returncode":0,"stderr":b"","stdout":b"\0"*64000})()
   (pathlib.Path(d)/"segment.mp3").write_bytes(b"audio")
   pcm=p.stream_audio_chunk("https://traffic.megaphone.fm/test.mp3",0,1,"ffmpeg",pathlib.Path(d))
   self.assertEqual(len(pcm),64000)
   self.assertIn("https://cdn.example.invalid/signed.mp3",run.call_args_list[0].args[0])
 def test_mixed_closing_card_keeps_props_teaser_and_moneyline(self):
  q=worker.module("publisher","publish-transcript.py")
  ep={"source":"The Daily Juice","complete":True,"segments":[
   {"start":1,"text":"Let's go Boston on the money line."},
   {"start":2,"text":"Then we're going with Alex Smith, over 51.5 rushing yards."},
   {"start":3,"text":"I'll bet the yes on Chris Jones to throw an interception."},
   {"start":4,"text":"I'll do a same game teaser. Chiefs minus four and a half and the under at 42 and a half for minus 125."}]}
  picks=q.declarations(ep)
  self.assertEqual({(c["market"],c.get("player"),c.get("line")) for c in picks},{("moneyline",None,None),("player prop","Alex Smith",51.5),("player prop","Chris Jones",None),("same-game teaser",None,-4.5)})
  teaser=next(c for c in picks if c["market"]=="same-game teaser")
  self.assertEqual((teaser["teaserTotal"],teaser["quotedPrice"]),(42.5,-125))
  self.assertNotEqual(q.semantic({"market":"player prop","player":"Alex Smith","line":51.5}),q.semantic({"market":"player prop","player":"Chris Jones","line":51.5}))
 def test_replay_does_not_republish_unmatched_repeat_of_existing_pick(self):
  from unittest.mock import patch
  q=worker.module("publisher","publish-transcript.py")
  now=q.dt.datetime(2026,12,21,12,tzinfo=q.UTC)
  class Clock(q.dt.datetime):
   @classmethod
   def now(cls,tz=None):return now
  ep={"source":"The Daily Juice","date":"2026-12-21","guid":"g","publishedAt":"2026-12-21T06:00:00Z","transcribedAt":"v1","sourceUrl":"https://example.invalid/episode","title":"NFL best bets","complete":True,"segments":[{"start":1,"text":"Kansas City Chiefs face the New England Patriots."},{"start":10,"text":"I'll do a same game teaser. Chiefs minus four and a half and the under at 42 and a half for minus 125."}]}
  event={"id":"event","date":"2026-12-22T01:00:00Z","competitions":[{"status":{"type":{"state":"pre"}},"competitors":[{"team":{"displayName":"Kansas City Chiefs","name":"Chiefs"}},{"team":{"displayName":"New England Patriots","name":"Patriots"}}]}]}
  schedule=lambda sport,day:([event] if sport=="NFL" else [],"https://example.invalid/schedule")
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);t=root/"transcripts";t.mkdir()
   data={"pendingPicks":[],"history":[],"episodes":[]}
   (root/"data.json").write_text(json.dumps(data));(root/"index.html").write_text("const SEED="+json.dumps(data)+"; let d=SEED")
   with patch.object(q.dt,"datetime",Clock),patch.object(q,"schedule",schedule):
    (t/"g.json").write_text(json.dumps(ep));q.main(root,t,root/"queue.json")
    self.assertEqual(len(json.loads((root/"data.json").read_text())["pendingPicks"]),1)
    ep["transcribedAt"]="v2"
    (t/"g.json").write_text(json.dumps(ep));q.main(root,t,root/"queue.json")
    self.assertEqual(len(json.loads((root/"data.json").read_text())["pendingPicks"]),1)
 def test_first_half_moneyline_is_not_full_game(self):
  q=worker.module("publisher","publish-transcript.py")
  picks=q.declarations({"complete":True,"segments":[{"start":1,"text":"Give me Arizona State first half money line."},{"start":2,"text":"I'll take the Sun Devils to win the first half."}]})
  self.assertEqual({(c["alias"],c["market"]) for c in picks},{("Arizona State","first-half moneyline"),("Sun Devils","first-half moneyline")})
 def test_decoder_crash_falls_back_without_repeat(self):
  from unittest.mock import patch
  p=worker.module("podcast","transcribe-podcasts.py")
  with tempfile.TemporaryDirectory() as d,patch("subprocess.run",return_value=type("Result",(),{"returncode":-11,"stdout":b"","stderr":b""})()) as run,patch.object(p,"decode_audio_pyav",return_value=b"\0"*64000) as fallback:
   self.assertEqual(len(p.stream_audio_chunk("test.mp3",0,1,"ffmpeg",pathlib.Path(d))),64000)
   run.assert_called_once();fallback.assert_called_once()
 def test_repair_reopens_completed_episode_once(self):
  ep={"id":"84e15231fe8cb058438de468","guid":"g","processingComplete":True,"state":"transcribed","eligible":True}
  state={"episodes":{ep["id"]:ep}};queue={"g":{"evaluationComplete":True}}
  worker.requeue_targeted(state,queue)
  self.assertFalse(ep.get("processingComplete"));self.assertEqual(ep["state"],"queued");self.assertNotIn("g",queue)
  ep["processingComplete"]=True
  worker.requeue_targeted(state,queue)
  self.assertTrue(ep["processingComplete"])
if __name__=="__main__":unittest.main()


