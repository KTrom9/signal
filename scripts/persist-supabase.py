"""Persist graded publication records through a restricted server-side RPC."""
import json
import os
import sys
import urllib.request

def publish(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    url = os.environ["SIGNAL_SUPABASE_URL"].rstrip("/")
    key = os.environ["SIGNAL_SUPABASE_SERVICE_ROLE_KEY"]
    if not url.startswith("https://") or not key:
        raise ValueError("Invalid database configuration")
    rows = []
    for group in ("history", "pendingPicks"):
        for item in data[group]:
            rows.append({"record": item, "pending": group == "pendingPicks"})
    payload = json.dumps({"records": rows, "snapshot_at": data["asOf"],
                          "revision": os.environ.get("GITHUB_SHA", "manual")}).encode()
    request = urllib.request.Request(url + "/rest/v1/rpc/ingest_signal_selections",
        data=payload, headers={"apikey": key, "Authorization": "Bearer " + key,
        "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.load(response)
    print("Database persistence:", result)

if __name__ == "__main__":
    publish(sys.argv[1])
