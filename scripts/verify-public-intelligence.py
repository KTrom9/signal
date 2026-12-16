"""Verify the real public Signal endpoint against the database read model.
Read-only; no production activation, source approvals, or selection mutations."""
import importlib.util
import json
import pathlib
import time
import urllib.request

def main():
    spec=importlib.util.spec_from_file_location("signal_db",pathlib.Path(__file__).with_name("signal-db.py"))
    db=importlib.util.module_from_spec(spec);spec.loader.exec_module(db)
    endpoint="https://signal.pourcue.com/api/intelligence"
    for attempt in range(3):
        expected={p["id"]:p for p in db.rows("signal_published_picks")}
        req=urllib.request.Request(endpoint,headers={"Accept":"application/json","Cache-Control":"no-cache","User-Agent":"SignalQA/1.0"})
        with urllib.request.urlopen(req,timeout=20) as response:
            if response.status!=200:raise RuntimeError("Unexpected public response")
            raw=response.read(16*1024*1024+1)
            if len(raw)>16*1024*1024:raise RuntimeError("Public response exceeds bound")
            data=json.loads(raw)
        if data.get("dataSource")!="supabase":raise RuntimeError("Public site is not using Supabase")
        records=data.get("history",[])+data.get("pendingPicks",[])
        actual={p["id"]:p for p in records}
        if len(actual)!=len(records):raise RuntimeError("Duplicate public IDs")
        if set(actual)==set(expected):
            for pid,p in actual.items():
                want=expected[pid]
                if str(p.get("result") or "pending").lower()!=want["result"]:break
                if p.get("handicapper")!=want.get("handicapper"):break
            else:
                private=db.rows("qualification_evidence","evidence_id","evidence_id.asc")
                receipt={"endpointStatus":200,"dataSource":data["dataSource"],"publicRows":len(records),"historicalRows":len(data["history"]),"pendingRows":len(data["pendingPicks"]),"privateEvidenceRows":len(private),"databaseParity":True,"duplicatePublicIds":0}
                print("PUBLIC_READ_TEST "+json.dumps(receipt,sort_keys=True),flush=True)
                return
        if attempt<2:time.sleep(16)
    raise RuntimeError("Public website and Supabase read model diverged")
if __name__=="__main__":main()
