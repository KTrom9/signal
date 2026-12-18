import importlib.util, pathlib, tempfile, unittest, datetime as dt, json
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
 def test_true_no_supported_picks(self):
  ep={"id":"a","guid":"g"}
  self.assertTrue(worker.finish_episode(ep,{"evaluationComplete":True,"reviewLeadCount":0,"explicitCandidates":0},[],dt.datetime.now(dt.timezone.utc)))
if __name__=="__main__":unittest.main()
