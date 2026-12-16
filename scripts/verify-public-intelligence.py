"""Verify the real public Signal endpoint against the database read model.
Read-only; no production activation, source approvals, or selection mutations."""
import importlib.util
import json
import pathlib
import time
import sys
from decimal import Decimal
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
                if "--pilot" in sys.argv:
                    pilot=[p for p in records if p.get("handicapper") in ("Sean Green","Ryan Kramer")]
                    assert len(pilot)==5 and all(p["id"].startswith("qualified:") for p in pilot)
                    approved=db.rows("qualification_pilot_approvals","selection_key","selection_key.asc")
                    assert {p["id"] for p in pilot}=={"qualified:"+a["selection_key"] for a in approved}
                    stats={}
                    for name,wins,losses in [("Sean Green",1,1),("Ryan Kramer",1,2)]:
                        picks=[p for p in pilot if p["handicapper"]==name]
                        assert all(str(p.get("result")).lower() in ("win","loss") and p.get("quotedPrice") is None and p.get("reportedUnits") is None and p.get("actualUnits") is None and p.get("sourceUrl") and p.get("scoreUrl") for p in picks)
                        assert sum(str(p["result"]).lower()=="win" for p in picks)==wins
                        assert sum(str(p["result"]).lower()=="loss" for p in picks)==losses
                        units=sum(Decimal(str(p["simulatedUnits"])) for p in picks)
                        assert abs(units-(Decimal(wins)*Decimal(100)/Decimal(110)-losses))<Decimal("0.000001")
                        daily=db.get_json("signal_performance_daily",{"handicapper":"eq."+name})
                        assert sum(int(x["wins"]) for x in daily)==wins and sum(int(x["losses"]) for x in daily)==losses
                        assert sum(int(x["actual_count"]) for x in daily)==0
                        assert abs(sum(Decimal(str(x["simulated_units"])) for x in daily)-units)<Decimal("0.000001")
                        stats[name]={"wins":wins,"losses":losses,"simulatedUnits":round(float(units),4),"actualUnits":None}
                    print("PILOT_PUBLIC_TEST "+json.dumps({"verifiedSelections":len(pilot),"allSettled":True,"individualStats":stats},sort_keys=True),flush=True)
                return
        if attempt<2:time.sleep(16)
    raise RuntimeError("Public website and Supabase read model diverged")
if __name__=="__main__":main()
