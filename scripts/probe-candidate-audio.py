"""Bounded, non-publishing audio proof of concept using the existing CPU model."""
import datetime as dt
import json
import pathlib
import re
import subprocess
import tempfile
import urllib.parse
import imageio_ffmpeg
import numpy as np
from faster_whisper import WhisperModel
import importlib.util

spec=importlib.util.spec_from_file_location("probe",pathlib.Path(__file__).with_name("probe-candidates.py"))
probe=importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

def run(person, config, model, extractor):
    show, feed, domains = config
    title, rows = probe.parse_feed(probe.fetch(feed,domains),dt.datetime.now(probe.UTC))
    if re.sub(r"[^a-z0-9]","",title.lower()) != re.sub(r"[^a-z0-9]","",show.lower()):
        raise ValueError("Publisher identity mismatch")
    if person=="Eric Wright":
        rows=[x for x in rows if re.search(r"Week \d+ NFL Bets",x["title"],re.I)]
    if not rows:
        return {"person":person,"status":"no eligible episode"}
    row=rows[0]
    host=urllib.parse.urlsplit(row["audio"]).hostname
    # Public publisher or well-known podcast delivery domains only; no credentials.
    audio_domains=domains+("podtrac.com","pdst.fm","chartable.com","chtbl.com","megaphone.fm","podcastcdn.com")
    probe.LIMIT=110*1024*1024
    try:
        raw=probe.fetch(row["audio"],audio_domains)
    finally:
        probe.LIMIT=12*1024*1024
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    report={"person":person,"source":row["link"],"published":row["published"],"episode":row["title"],"audioHost":host,"status":"sampled","publishedSelections":0,"samples":[]}
    with tempfile.TemporaryDirectory() as tmp:
        path=pathlib.Path(tmp)/"audio"
        path.write_bytes(raw)
        info=subprocess.run([ffmpeg,"-nostdin","-hide_banner","-i",str(path)],capture_output=True,timeout=30).stderr.decode(errors="replace")
        m=re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",info)
        if not m: raise ValueError("Audio duration unavailable")
        duration=3600*int(m[1])+60*int(m[2])+float(m[3])
        report["durationSeconds"]=round(duration)
        windows=[(0,min(duration,90)),(max(90,duration-480),min(480,max(0,duration-90)))]
        for offset,length in windows:
            if length<5:continue
            pcm=subprocess.run([ffmpeg,"-nostdin","-v","error","-ss",str(offset),"-i",str(path),"-map","0:a:0","-t",str(length),"-ac","1","-ar","16000","-f","f32le","pipe:1"],check=True,capture_output=True,timeout=90).stdout
            segments,_=model.transcribe(np.frombuffer(pcm,dtype="<f4").copy(),language="en",beam_size=3,vad_filter=True,condition_on_previous_text=False)
            cues=[{"start":round(offset+s.start,2),"end":round(offset+s.end,2),"text":s.text.strip()} for s in segments if s.text.strip()]
            leads=extractor.declarations({"complete":True,"segments":cues})
            report["samples"].append({"offset":round(offset),"seconds":round(length),"cues":len(cues),"candidateCount":len(leads),"candidateReview":[{"seconds":c["seconds"],"market":c["market"],"alias":c["alias"],"line":c["line"],"direction":c["direction"],"quotedPrice":c["quotedPrice"],"reportedUnits":c["reportedUnits"]} for c in leads[:8]],"attributionVerified":False})
    return report

if __name__=="__main__":
    extractor=probe.module("publish-transcript.py","publisher")
    model=WhisperModel("small.en",device="cpu",compute_type="int8",cpu_threads=4)
    for person,config in probe.SOURCES.items():
        try:
            report=run(person,config,model,extractor)
        except Exception as exc:
            report={"person":person,"status":"unavailable","error":type(exc).__name__+": "+str(exc)[:200],"publishedSelections":0}
        print("CANDIDATE_AUDIO "+json.dumps(report),flush=True)
