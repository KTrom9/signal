"""Credential smoke test: no records created, no external providers invoked."""
import importlib.util
import pathlib
spec=importlib.util.spec_from_file_location("signal_db",pathlib.Path(__file__).with_name("signal-db.py"))
db=importlib.util.module_from_spec(spec)
spec.loader.exec_module(db)
if not db.KEY:
    raise SystemExit("Signal repository secret missing")
if db.URL != "https://fczibzjmsmiwiuiifigb.supabase.co":
    raise SystemExit("Unexpected Signal project URL")
private_rows=db.get_json("episode_processing",{"select":"episode_id","limit":1})
if not isinstance(private_rows,list) or not private_rows:
    raise SystemExit("Private metadata read failed")
receipt=db.get_json("rpc/signal_ingest_batch",payload={"batch":{}})
if receipt != {"inserted":0,"settled":0}:
    raise SystemExit("Unexpected empty ingestion receipt")
print("Signal credential validated: private read and server-only transactional RPC passed; no records modified.")
