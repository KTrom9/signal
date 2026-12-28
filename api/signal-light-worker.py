"""Authenticated native Python phase; no audio packages or sandbox allocation."""
import hmac
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parents[1]

class handler(BaseHTTPRequestHandler):
    def reply(self, status, payload):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def do_GET(self):
        secret = os.environ.get("CRON_SECRET")
        if not secret or not hmac.compare_digest(self.headers.get("Authorization", "").encode(), ("Bearer " + secret).encode()):
            return self.reply(401, {"error": "Unauthorized"})
        if os.environ.get("VERCEL_ENV") != "production":
            return self.reply(409, {"error": "Preview disabled"})
        lane = parse_qs(urlparse(self.path).query).get("lane", [""])[0]
        if lane not in ("fresh", "archive"):
            return self.reply(400, {"error": "Invalid lane"})
        oidc = self.headers.get("x-signal-worker-identity") or self.headers.get("x-vercel-oidc-token") or os.environ.get("VERCEL_OIDC_TOKEN")
        revision = os.environ.get("VERCEL_GIT_COMMIT_SHA")
        if not oidc or not revision or not os.environ.get("SIGNAL_SUPABASE_URL"):
            return self.reply(503, {"error": "Worker identity unavailable"})
        started = time.monotonic()
        try:
            # Isolate cwd, imports and environment from concurrent Fluid requests.
            env = dict(os.environ, SIGNAL_WORKER_OIDC_TOKEN=oidc,
                       SIGNAL_SOURCE_REVISION=revision, SIGNAL_WORKER_BUDGET_SECONDS="150", PYTHONUNBUFFERED="1")
            proc = subprocess.run([sys.executable, str(ROOT / "scripts/signal-worker.py"), lane, "text"],
                                  env=env, capture_output=True, text=True, timeout=220)
            print("Signal native worker", lane, proc.stdout[-6000:], flush=True)
            if proc.returncode:
                print("Signal native worker failed", lane, proc.returncode, proc.stderr[-1000:], flush=True)
                return self.reply(503, {"status": "retry"})
            marker = next((line for line in reversed(proc.stdout.splitlines()) if line.startswith("SIGNAL_WORKER_RESULT ")), "")
            result = json.loads(marker.removeprefix("SIGNAL_WORKER_RESULT "))
            if not isinstance(result.get("audioRequired"), bool):
                raise ValueError("Invalid worker result")
            return self.reply(200, {**result, "revision": revision, "durationMs": int((time.monotonic()-started)*1000)})
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            print("Signal native worker retry", lane, type(exc).__name__, flush=True)
            return self.reply(503, {"status": "retry"})
