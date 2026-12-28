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
episode={"id":"fixture","guid":"fixture-guid","date":day,"publishedAt":now.isoformat(),"source":"Sharp or Square","sourceUrl":"https://example.com/episode","title":"Sunday football conversation","complete":True,"model":"publisher transcript","transcribedAt":now.isoformat(),"segments":[{"start":0,"end":10,"text":"Give me Detroit plus 3.5."},{"start":12,"end":18,"text":"I lean under 22.5 in the first half of Lions vs Bears."},{"start":20,"end":28,"text":"I will take the Chiefs moneyline and a teaser."}]}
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
 assert "fixture" in receipt["transcripts"] and not state["episodes"]["fixture"].get("processingComplete")
 raw["fixture-guid"].pop("scheduleErrors",None)
 receipt=worker.checkpoint_after_receipt(state,raw,transcripts,picks,now)
 assert not receipt["transcripts"],receipt
 print("PASS: schedule outage, raw market, repeat dedupe, receipt cleanup")

# Today's reported wording: use explicitly available context, preserve uncertain
# picks, and do not mistake thrown interceptions for wagering.
rows=["The Giants are getting three and a half.","I'm taking the points.","I bet them again at four and a half.","I love Houston.","Kirk threw two picks and was horrible against the Patriots.","I'm taking the worst of the number."]
case=dict(episode,segments=[dict(start=i*5,end=i*5+4,text=t) for i,t in enumerate(rows)])
found={c["quotation"]:c for c in pub.discussion_declarations(case,[])}
assert found[rows[1]]["alias"]=="Giants" and found[rows[1]]["line"]==3.5,found
assert found[rows[2]]["line"]==4.5,found # prior signed line identifies side and sign
assert found[rows[3]]["alias"]=="Houston",found
assert rows[4] not in found,found
assert rows[5] in found and pub.reported_label(found[rows[5]]) is None,found
c=found[rows[1]]
assert pub.reported_call(case,c,"fixture","v1")["selection"]=="Giants +3.5"
assert pub.reported_label(found[rows[3]])=="Houston — side"
assert pub.reported_call(case,c,"fixture","v1")["id"]==pub.reported_call(case,c,"fixture","v2")["id"]
assert {p["selection"] for p in picks}=={"Detroit +3.5","Lions vs Bears first half total Under 22.5","Chiefs moneyline"},picks
print("PASS: contextual side and line, unresolved wording retained, stable IDs, interception distinction")

import subprocess, shutil
from unittest.mock import patch
audio=module("audio","transcribe-podcasts.py")
ffmpeg=shutil.which("ffmpeg")
if ffmpeg:
 with tempfile.TemporaryDirectory() as tmp:
  folder=pathlib.Path(tmp);wav=folder/"fixture.wav"
  subprocess.run([ffmpeg,"-v","error","-f","lavfi","-i","sine=frequency=440:duration=3","-y",str(wav)],check=True)
  pcm=audio.stream_audio_chunk(wav,1,1,ffmpeg,folder)
  assert len(pcm)==16000*4,len(pcm)
  real_run=subprocess.run
  calls=[]
  def fail_first(*args,**kwargs):
   calls.append(args)
   if len(calls)==1:return subprocess.CompletedProcess(args,1,b"",b"")
   return real_run(*args,**kwargs)
  with patch("subprocess.run",side_effect=fail_first):
   assert len(audio.stream_audio_chunk(wav,1,1,ffmpeg,folder))==16000*4
  assert len(calls)==2 and list(folder.iterdir())==[wav]
 print("PASS: direct PCM, retry on empty-error failure, no temporary audio")

recap=dict(episode,model="publisher recap",registeredHosts=["Sean Green","Ryan Kramer"],segments=[{"start":0,"text":"Sean takes Browns +3, since he likes Shedeur Sanders using his legs."}])
r=pub.discussion_declarations(recap,[])[0]
assert pub.reported_label(r)=="Browns +3" and r["recapSpeaker"]=="Sean Green",r
assert pub.reported_label(dict(alias="New York",market="spreads",line=-3))=="New York -3"
print("PASS: screenshot regression — named recap spread and speaker; no paragraph title")
