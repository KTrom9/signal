"""Focused regression tests for native/audio separation."""
import datetime as dt
import importlib.util
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch

HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("worker",HERE/"signal-worker.py")
worker=importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)

class ComputeTests(unittest.TestCase):
 def test_audio_only_due_and_still_in_lane(self):
  p=worker.module("podcast","transcribe-podcasts.py")
  now=dt.datetime(2026,12,27,18,tzinfo=dt.timezone.utc)
  base={"eligible":True,"audioUrl":"https://example.org/audio","date":"2026-12-27","source":"Test"}
  rows={key:dict(base,id=key,**extra) for key,extra in [
    ("fresh",{}),("done",{"processingComplete":True}),("text",{"publisherOnly":True}),
    ("retry",{"retryAfter":"2026-12-28"}),("old",{"date":"2026-12-18"}),("archive",{"date":"2026-12-24"})]}
  with tempfile.TemporaryDirectory() as d:
   p.ROOT=pathlib.Path(d)
   self.assertEqual([r["id"] for r in worker.audio_candidates({"episodes":rows},p,now,"fresh")],["fresh"])
   self.assertEqual([r["id"] for r in worker.audio_candidates({"episodes":rows},p,now,"archive")],["archive"])
   p.save(p.ROOT/"fresh.json",{"status":"machine_transcript_unreviewed","complete":True})
   self.assertFalse(worker.audio_candidates({"episodes":rows},p,now,"fresh"))
 def test_thread_cap(self):
  with patch.dict(os.environ,{"SIGNAL_SANDBOX_VCPUS":"2"}),patch("os.sched_getaffinity",return_value={0,1,2,3}):
   self.assertEqual(worker.audio_threads(),2)
  with patch.dict(os.environ,{"SIGNAL_SANDBOX_VCPUS":"4"}),patch("os.sched_getaffinity",return_value={0}):
   self.assertEqual(worker.audio_threads(),1)
 def test_busy_lease_avoids_work(self):
  from unittest.mock import MagicMock
  db=MagicMock();db.get_json.return_value=None
  original=worker.module
  with patch.object(worker,"module",side_effect=lambda name,file:db if name=="db" else original(name,file)):
   self.assertEqual(worker.process("fresh","text"),{"status":"busy","audioRequired":False})
   db.get_json.assert_called_once()

if __name__=="__main__":unittest.main()
