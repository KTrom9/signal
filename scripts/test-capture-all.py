"""Regression test: schedule outage and unsupported market preserve source picks."""
import datetime as dt, importlib.util, json, pathlib, tempfile
def module(name,file):
 spec=importlib.util.spec_from_file_location(name,pathlib.Path(__file__).with_name(file))
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
pub=module("publisher","publish-transcript.py")
db=module("db","signal-db.py")
worker=module("worker","signal-worker.py")
now=dt.datetime.now(dt.timezone.utc)
day=now.astimezone(pub.ET).date().isoformat()
episode={"id":"fixture","guid":"fixture-guid","date":day,"publishedAt":now.isoformat(),"source":"Sharp or Square","sourceUrl":"https://example.com/episode","title":"Sunday football conversation","complete":True,"model":"publisher transcript","transcribedAt":now.isoformat(),"segments":[{"start":0,"end":10,"text":"Give me Detroit plus 3.5."},{"start":12,"end":18,"text":"I lean under on the first half."},{"start":20,"end":28,"text":"I will take the Chiefs moneyline and a teaser."}]}
def unavailable(*args):raise OSError("schedule unavailable")
pub.schedule=unavailable
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);transcripts=root/"transcripts";transcripts.mkdir()
 data={"history":[],"pendingPicks":[],"episodes":[]}
 (root/"data.json").write_text(json.dumps(data))
 (root/"index.html").write_text("const SEED="+json.dumps(data)+"; let d=SEED")
 (transcripts/"fixture.json").write_text(json.dumps(episode))
 q=root/"queue.json"
 pub.main(root,transcripts,q)
 data=json.loads((root/"data.json").read_text());picks=data["pendingPicks"]
 assert len(picks)>=3,picks
 assert all(p["id"].startswith("REP-") and p["eventId"] is None for p in picks)
 assert all(db.pick_payload(p,"test",now.isoformat(),{"fixture-guid":"fixture"})["selection"]["verification_status"]=="reported_unverified" for p in picks)
 before={p["id"] for p in picks}
 pub.main(root,transcripts,q)
 assert {p["id"] for p in json.loads((root/"data.json").read_text())["pendingPicks"]}==before
 raw=json.loads(q.read_text())
 state={"episodes":{"fixture":dict(episode)}}
 receipt=worker.checkpoint_after_receipt(state,raw,transcripts,[{"id":p["id"],"episodeGuid":"fixture-guid"} for p in picks],now)
 assert not receipt["transcripts"],receipt
 print("PASS: schedule outage, raw market, repeat dedupe, receipt cleanup")
