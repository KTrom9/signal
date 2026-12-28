import importlib.util, pathlib, tempfile, unittest, datetime as dt, json, io, email.utils
spec=importlib.util.spec_from_file_location("worker",pathlib.Path(__file__).with_name("signal-worker.py"))
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
class WorkerTests(unittest.TestCase):
 def test_archive_rotation_and_short_episode_priority(self):
  p=worker.module("audio_fairness","transcribe-podcasts.py")
  now=dt.datetime(2026,12,26,16,tzinfo=dt.timezone.utc)
  old={"id":"long","source":"Coast","date":"2026-12-22","publishedAt":"2026-12-22T15:00:00+00:00","priority":0,"durationSeconds":3600,"lastAttempt":"2026-12-26T15:00:00+00:00"}
  short=dict(old,id="short",source="Morning",durationSeconds=600,lastAttempt="")
  other=dict(short,id="longer",durationSeconds=1800)
  state={"lastAttempt":{"Coast":old["lastAttempt"]}}
  self.assertIs(p.choose_next([old,other,short],state,now,lambda r:r is old),short)
  state["lastAttempt"]["Morning"]="2026-12-26T16:00:00+00:00"
  self.assertIs(p.choose_next([old,short],state,now,lambda r:r is old),old)
  fresh=dict(short,date="2026-12-26",publishedAt="2026-12-26T12:00:00+00:00")
  self.assertIs(p.choose_next([old,fresh],state,now,lambda r:r is old),fresh)
 def test_rss_duration_metadata(self):
  import xml.etree.ElementTree as ET
  p=worker.module("audio_duration","transcribe-podcasts.py")
  self.assertEqual(p.rss_duration_seconds(ET.fromstring('<item xmlns:i="urn:test"><i:duration>09:30</i:duration></item>')),570)
  self.assertIsNone(p.rss_duration_seconds(ET.fromstring('<item/>')))
 def test_receipt_failure_does_not_delete_transcript(self):
  now=dt.datetime(2026,12,26,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","state":"transcribed"}
  queue={"g":{"evaluationComplete":True,"autoVerifiedIds":["missing"],"unresolvedCandidates":[{"reason":"ambiguous"}]}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);(root/"a.json").write_text(json.dumps({"complete":True}))
   worker.checkpoint_after_receipt({"episodes":{"a":ep}},queue,root,[],now)
   self.assertFalse(ep.get("processingComplete"))
   self.assertTrue((root/"a.json").exists())
 def test_reset_publication_snapshot_discards_unpersisted_pass(self):
  with tempfile.TemporaryDirectory() as d:
   seed=pathlib.Path(d)/"seed";seed.mkdir()
   snapshot=pathlib.Path(d)/"snapshot";snapshot.mkdir()
   for name in ("data.json","index.html"):(seed/name).write_text("original")
   worker.reset_publication_snapshot(snapshot,seed)
   (snapshot/"data.json").write_text("unconfirmed")
   worker.reset_publication_snapshot(snapshot,seed)
   self.assertEqual((snapshot/"data.json").read_text(),"original")
 def test_audio_checkpoint_skips_redundant_transcript_fetch(self):
  p=worker.module("audio_checkpoint","transcribe-podcasts.py")
  with tempfile.TemporaryDirectory() as d:
   p.ROOT=pathlib.Path(d)
   row={"id":"episode","audioUrl":"https://example.org/audio"}
   self.assertFalse(p.audio_checkpoint_in_progress(row))
   p.save(p.ROOT/"episode.json",{"status":"machine_transcript_partial","nextOffset":90})
   self.assertTrue(p.audio_checkpoint_in_progress(row))
   self.assertFalse(p.audio_checkpoint_in_progress(dict(row,publisherOnly=True)))
 def test_audio_continues_past_two_chunks_and_resumes(self):
  from unittest.mock import patch,MagicMock
  p=worker.module("audio","transcribe-podcasts.py")
  p.CHUNK=90
  model=MagicMock();model.transcribe.return_value=([],None)
  np=MagicMock();np.frombuffer.return_value.copy.return_value.size=16000*100
  row={"id":"audio","audioUrl":"https://example.org/audio"}
  with tempfile.TemporaryDirectory() as d,patch.dict("sys.modules",{"numpy":np,"faster_whisper":MagicMock(),"imageio_ffmpeg":MagicMock()}),patch.object(p,"stream_audio_chunk") as stream:
   p.ROOT=pathlib.Path(d)
   offsets=[]
   def saved():offsets.append(p.load(p.ROOT/"audio.json",{})["nextOffset"])
   with patch.object(p.time,"monotonic",side_effect=lambda:len(offsets)*10):
    self.assertFalse(p.transcribe(row,saved,deadline=35,models={"whisper":model}))
    self.assertEqual(offsets,[90,180,270])
    self.assertFalse(p.transcribe(row,saved,deadline=40,models={"whisper":model}))
    self.assertEqual(stream.call_args.args[1],270-p.OVERLAP)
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
 def test_ambiguous_review_completes_and_keeps_only_metadata(self):
  now=dt.datetime(2026,12,18,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","state":"transcribed"}
  queue={"g":{"state":"announced_card_reviewed_unresolved","evaluationComplete":True,"retryAfter":now.isoformat(),"unresolvedCandidates":[{"quotation":"temporary evidence","reason":"no_unique_context_supported_event"}],"reviewLeadCount":1}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d)
   (root/"a.json").write_text(json.dumps({"complete":True,"model":"publisher transcript","segments":[{"text":"temporary"}]}))
   saved=worker.checkpoint_after_receipt({"episodes":{"a":ep}},queue,root,[],now)
   self.assertFalse((root/"a.json").exists())
   self.assertNotIn("a",saved["transcripts"])
   self.assertTrue(ep["processingComplete"])
   self.assertEqual(queue["g"]["recoveryStatus"],"unresolved_evidence_retained")
   self.assertNotIn("retryAfter",queue["g"])
   self.assertEqual(queue["g"]["unresolvedCandidates"][0]["reason"],"no_unique_context_supported_event")
 def test_no_unverified_completion(self):
  ep={"id":"a","guid":"g"}
  self.assertFalse(worker.finish_episode(ep,{"evaluationComplete":True,"autoVerifiedIds":["missing"]},[],dt.datetime.now(dt.timezone.utc)))
  self.assertFalse(worker.finish_episode(ep,{"evaluationComplete":False},[],dt.datetime.now(dt.timezone.utc)))
  self.assertFalse(worker.finish_episode(ep,{"evaluationComplete":True,"scheduleErrors":[{"error":"offline"}]},[],dt.datetime.now(dt.timezone.utc)))
  self.assertTrue(worker.finish_episode(ep,{"evaluationComplete":True,"unresolvedCandidates":[{"quotation":"ambiguous"}]},[],dt.datetime.now(dt.timezone.utc)))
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
 def test_legacy_metadata_filter_allows_audio_fallback(self):
  ep={"id":"a","guid":"g","eligible":False,"publisherOnly":True,"audioUrl":"https://example.invalid/a","metadataRelevant":False,"state":"metadata_filtered","targetedRecoveryRevision":2}
  worker.requeue_targeted({"episodes":{"a":ep}}, {})
  self.assertTrue(ep["eligible"]);self.assertFalse(ep["publisherOnly"])
 def test_audio_failure_stops_after_five_attempts(self):
  now=dt.datetime(2026,12,21,tzinfo=dt.timezone.utc);ep={"eligible":True}
  self.assertFalse(worker.record_audio_failure(ep,RuntimeError("one"),now))
  self.assertEqual(ep["retryAfter"],(now+dt.timedelta(minutes=15)).isoformat())
  self.assertFalse(worker.record_audio_failure(ep,RuntimeError("two"),now))
  self.assertEqual(ep["retryAfter"],(now+dt.timedelta(minutes=30)).isoformat())
  self.assertFalse(worker.record_audio_failure(ep,RuntimeError("three"),now))
  self.assertFalse(worker.record_audio_failure(ep,RuntimeError("four"),now))
  self.assertTrue(worker.record_audio_failure(ep,RuntimeError("five"),now))
  self.assertFalse(ep["eligible"]);self.assertEqual(ep["state"],"audio_unavailable");self.assertNotIn("retryAfter",ep)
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
 def test_recap_without_audio_closes_ambiguous_review(self):
  now=dt.datetime(2026,12,19,tzinfo=dt.timezone.utc)
  ep={"id":"a","guid":"g","recapAttempted":True}
  queue={"g":{"evaluationComplete":True,"unresolvedCandidates":[{"reason":"no_unique_context_supported_event"}],"retryAfter":now.isoformat()}}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);(root/"a.json").write_text(json.dumps({"complete":True,"model":"publisher recap"}))
   worker.checkpoint_after_receipt({"episodes":{"a":ep}},queue,root,[],now)
   self.assertTrue(ep.get("processingComplete"));self.assertFalse((root/"a.json").exists())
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
  ep["audioUrl"]="https://example.invalid/audio"
  row={"worker_completed_at":"done","unresolved_count":1}
  self.assertTrue(worker.requeue_quality_repair(ep,row,queue["g"],set(),21))
  queue.pop("g")
  self.assertFalse(ep.get("processingComplete"));self.assertEqual(ep["state"],"queued");self.assertNotIn("g",queue)
  ep["processingComplete"]=True
  self.assertFalse(worker.requeue_quality_repair(ep,row,{},set(),21))
  self.assertTrue(ep["processingComplete"])
 def test_valid_short_transcript(self):
  from unittest.mock import patch
  p=worker.module("podcast","transcribe-podcasts.py")
  row={"transcriptLinks":[{"url":"https://omny.fm/transcript"}]}
  with patch.object(p,"read_url",return_value=b"WEBVTT\n\n00:00:01.000 --> 00:00:05.000\nGive me the Chiefs minus three.\n"):
   self.assertEqual(len(p.publisher_transcript(row)[1]),1)
 def test_context_and_side(self):
  q=worker.module("publisher","publish-transcript.py")
  ep={"complete":True,"source":"The Daily Juice","segments":[{"start":1,"text":"Give me the Lions."},{"start":3,"text":"Minus three."}]}
  self.assertEqual(q.context_pass(ep,[])[0]["line"],-3)
  self.assertTrue(q.explicit_side({"alias":"Lions","quotation":"Give me the Lions."}))
  self.assertFalse(q.explicit_side({"alias":"Lions","quotation":"I love the Lions defense."}))
 def test_player_prop_requires_one_schedule_match_with_context(self):
  q=worker.module("publisher","publish-transcript.py")
  c=dict(player="Ramondre Stevenson",alias="Ramondre Stevenson",market="player prop",propMetric="rushing yards",line=51.5,direction="over")
  teams=[{"team":{"name":"Patriots","displayName":"New England Patriots","id":"17"},"leaders":[{"leaders":[{"athlete":{"displayName":"Rhamondre Stevenson"},"team":{"id":"17"}}]}]},{"team":{"name":"Chiefs","displayName":"Kansas City Chiefs"}}]
  e={"id":"1","date":"2026-12-22T01:15Z","competitions":[{"competitors":teams,"status":{"type":{"state":"pre"}}}]}
  events=[("NFL",e,"schedule")]
  rows=[(5,"The Chiefs play the Patriots."),(30,"Let's talk about Ramondre Stevenson."),(400,"Ramondre Stevenson over 51.5 rushing yards.")]
  pub=q.iso("2026-12-21T10:00Z")
  game=q.prop_match(c,events,rows,pub)
  self.assertEqual((game["team"],game["selection"],game["gameDate"]),("New England Patriots","Rhamondre Stevenson Over 51.5 rushing yards","2026-12-21"))
  self.assertIsNone(q.prop_match(c,events,rows[1:],pub))
  self.assertIsNone(q.prop_match(c,events+[("NFL",dict(e,id="2"),"schedule")],rows,pub))
  self.assertIsNone(q.prop_match(c,events,rows,pub-dt.timedelta(days=1)))
 def test_schedule_recovery_in_place(self):
  from unittest.mock import patch
  q=worker.module("publisher","publish-transcript.py")
  db=worker.module("db","signal-db.py")
  stamp=dt.datetime.now(dt.timezone.utc)-dt.timedelta(minutes=5)
  ep={"source":"The Daily Juice","title":"NFL Picks","guid":"g","date":stamp.astimezone(q.ET).date().isoformat(),"publishedAt":stamp.isoformat(),"sourceUrl":"https://example.invalid/ep","transcribedAt":"v","complete":True,"segments":[{"start":1,"text":"Give me the Lions minus three against Chicago."}]}
  event={"id":"1","date":(stamp+dt.timedelta(minutes=1)).isoformat(),"competitions":[{"status":{"type":{"state":"pre"}},"competitors":[{"team":{"name":"Lions","displayName":"Detroit Lions"}},{"team":{"name":"Bears","location":"Chicago","displayName":"Chicago Bears"}}]}]}
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);t=root/"transcripts";t.mkdir()
   (t/"ep.json").write_text(json.dumps(ep))
   seed=json.dumps({"history":[],"episodes":[],"pendingPicks":[]})
   (root/"data.json").write_text(seed);(root/"index.html").write_text("const SEED="+seed+"; let d=SEED")
   with patch.object(q,"schedule",side_effect=RuntimeError("offline")):q.main(root,t,root/"queue.json")
   before=json.loads((root/"data.json").read_text());pid=before["pendingPicks"][0]["id"]
   self.assertTrue(pid.startswith("REP-"));self.assertTrue(json.loads((root/"queue.json").read_text())["g"]["retryAfter"])
   with patch.object(q,"schedule",lambda sport,day:([event] if sport=="NFL" else [],"https://example.invalid/schedule")):q.main(root,t,root/"queue.json")
   after=json.loads((root/"data.json").read_text())
   self.assertEqual([(x["id"],x.get("eventId")) for x in after["pendingPicks"]],[(pid,"1")])
   self.assertEqual(len(db.delta(after,{"baseline":db.history_state(before),"db":{pid:"pending"}})),1)

if __name__=="__main__":unittest.main()



