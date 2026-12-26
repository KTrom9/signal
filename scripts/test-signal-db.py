import importlib.util, pathlib, unittest
p=pathlib.Path(__file__).with_name("signal-db.py")
spec=importlib.util.spec_from_file_location("db",p)
db=importlib.util.module_from_spec(spec);spec.loader.exec_module(db)
class DatabaseBridgeTests(unittest.TestCase):
 def test_confirmed_publications_excludes_unpublished_ids(self):
  from unittest.mock import patch
  with patch.object(db,"get_json",return_value=[{"id":"a"}]) as get:
   self.assertEqual(db.confirmed_publications(["a","b"]),{"a"})
   self.assertEqual(get.call_args.args[0],"signal_published_picks")
   self.assertEqual(db.confirmed_publications([]),set())
 def test_financial_unknown(self):
  self.assertEqual(db.financial("win",None,None),(None,100/110))
  self.assertEqual(db.financial("pending",-110,1),(None,None))
 def test_financial_reported(self):
  self.assertEqual(db.financial("win",150,2),(3,100/110))
  self.assertEqual(db.financial("loss",-110,2),(-2,-1))
 def test_pick_payload_preserves_explicit_person_attribution(self):
  pick={"id":"x-1","source":"Lucy Burdge","handicapper":"Lucy Burdge","sport":"NBA","eventId":"123","team":"Memphis Grizzlies","opponent":"Miami Heat","line":-3.5,"quotedPrice":-110,"firstPublishedAt":"2026-12-17T18:00:00+00:00"}
  payload=db.pick_payload(pick,"revision","2026-12-17T00:00:00Z",{})
  self.assertEqual(payload["selection"]["handicapper_id"],"Lucy Burdge")
  self.assertEqual(payload["selection"]["quoted_line"],-3.5)
  self.assertEqual(payload["selection"]["quoted_odds"],-110)
  self.assertEqual(payload["selection"]["first_published_at"],pick["firstPublishedAt"])
 def test_delta_preserves_final(self):
  b={"db":{"a":"win","b":"pending"},"baseline":{"a":{},"b":{}}}
  d={"history":[{"id":"a","result":"Loss"},{"id":"b","result":"Win"}],"pendingPicks":[{"id":"c"}]}
  self.assertEqual([p["id"] for p in db.delta(d,b)],["b","c"])
 def test_link_delta_only_explicit_reconciliation(self):
  old={"id":"p","source":"Daily","date":"2026-12-16"}
  b={"db":{"p":"win"},"baseline":{"p":{"record":old,"result":"win"}}}
  d={"history":[dict(old,episodeGuid="g",result="Win")]}
  inv={"episodes":{"e":{"guid":"g"}}}
  self.assertEqual(db.link_delta(d,b,inv,{}),[])
  self.assertEqual(db.link_delta(d,b,inv,{"g":{"reconciledIds":["p"]}}),[("p","e","Daily","2026-12-16")])
 def test_metadata_normalized(self):
  d={"history":[],"pendingPicks":[]}
  b={"db":{},"baseline":{}}
  inv={"episodes":{"episode":{"guid":"guid","source":"source","state":"transcribed","processingStages":{"feed_discovery":{"status":"indexed"}}}}}
  q={"guid":{"transcriptId":"episode","reviewLeads":[{"startIndex":1,"endIndex":3,"cueIndexes":[1,2]}],"processingStages":{"contextual_review":{"status":"completed"}}}}
  batch=db.build_batch(d,b,inv,q,"rev","2026-01-01T00:00:00Z",{})
  self.assertEqual(batch["episodes"][0]["published"],False)
  self.assertEqual(batch["candidates"][0]["candidate_key"],"lead:1")
  self.assertEqual(len(batch["cues"]),2)
  self.assertIsNone(batch["processing"][0]["private_ref"])
  self.assertEqual(batch["processing"][0]["inventory"]["processingStages"]["feed_discovery"]["status"],"indexed")
  self.assertEqual(batch["processing"][0]["review"]["processingStages"]["contextual_review"]["status"],"completed")
if __name__=="__main__":unittest.main()

