"""Approval-gated, database-native written prediction publisher.
The QA branch can preview only. Production requires BOTH an explicit repository
variable and individual database approvals that the service role cannot grant.
"""
import importlib.util
import json
import os
import pathlib
import sys

def main():
    spec=importlib.util.spec_from_file_location("signal_db",pathlib.Path(__file__).with_name("signal-db.py"))
    db=importlib.util.module_from_spec(spec);spec.loader.exec_module(db)
    live="--publish" in sys.argv
    if live and (os.environ.get("GITHUB_REF")!="refs/heads/main" or os.environ.get("SIGNAL_AUTO_PUBLISH_APPROVED")!="true"):
        raise RuntimeError("Live publishing is not approved for this branch")
    limit=50 if live else 250
    # The database also checks each person's authorization, conflict and evidence.
    for i in range(10 if live else 1):
        receipt=db.get_json("rpc/signal_publish_qualified_written",payload={"dry_run":not live,"batch_limit":limit})
        if not isinstance(receipt,dict) or receipt.get("dryRun") is not (not live) or not isinstance(receipt.get("inserted"),int):
            raise RuntimeError("Invalid publication receipt")
        if not live and receipt["inserted"]!=0:raise RuntimeError("Preview wrote selections")
        print("QUALIFIED_PUBLICATION "+json.dumps(receipt,sort_keys=True),flush=True)
        if receipt["inserted"]<limit:break

if __name__=="__main__":main()
