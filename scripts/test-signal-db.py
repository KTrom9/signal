import importlib.util, pathlib, unittest
p=pathlib.Path(__file__).with_name("signal-db.py")
spec=importlib.util.spec_from_file_location("db",p)
db=importlib.util.module_from_spec(spec);spec.loader.exec_module(db)
class DatabaseBridgeTests(unittest.TestCase):
 def test_financial_unknown(self):
  self.assertEqual(db.financial("win",None,None),(None,100/110))
  self.assertEqual(db.financial("pending",-110,1),(None,None))
 def test_financial_reported(self):
  self.assertEqual(db.financial("win",150,2),(3,100/110))
  self.assertEqual(db.financial("loss",-110,2),(-2,-1))
 def test_delta_preserves_final(self):
  b={"db":{"a":"win","b":"pending"},"baseline":{"a":{},"b":{}}}
  d={"history":[{"id":"a","result":"Loss"},{"id":"b","result":"Win"}],"pendingPicks":[{"id":"c"}]}
  self.assertEqual([p["id"] for p in db.delta(d,b)],["b","c"])
 def test_readback_protects_existing_finals(self):
  b={"db":{"a":"win","b":"pending"}}
  batch={"picks":[{"selection":{"id":"b"},"result":{"result":"loss"}}]}
  self.assertEqual(db.confirm_publication(batch,b,[{"id":"a","result":"win"},{"id":"b","result":"loss"}])["verified_records"],2)
  with self.assertRaises(RuntimeError):db.confirm_publication(batch,b,[{"id":"a","result":"loss"},{"id":"b","result":"loss"}])
  with self.assertRaises(RuntimeError):db.confirm_publication(batch,b,[{"id":"a","result":"win"}])
 def test_batch_missing_evidence(self):
  batch={"picks":[{"selection":{"id":"a","verification_status":"explicit_transcript_schedule_match"},"result":{"selection_id":"a","result":"pending"},"event":{}}]}
  with self.assertRaises(ValueError):db.validate_batch(batch,{"db":{}})
 def test_metadata_normalized(self):
  d={"history":[],"pendingPicks":[]}
  b={"db":{},"baseline":{}}
  inv={"episodes":{"episode":{"guid":"guid","source":"source","state":"transcribed"}}}
  q={"guid":{"transcriptId":"episode","reviewLeads":[{"startIndex":1,"endIndex":3,"cueIndexes":[1,2]}]}}
  batch=db.build_batch(d,b,inv,q,"rev","2026-01-01T00:00:00Z",{})
  self.assertEqual(batch["episodes"][0]["published"],False)
  self.assertEqual(batch["candidates"][0]["candidate_key"],"lead:1")
  self.assertEqual(len(batch["cues"]),2)
  self.assertTrue(batch["processing"][0]["private_ref"].startswith("signal-transcripts:"))
if __name__=="__main__":unittest.main()
