# Signal podcast publishing
The existing Python extraction and schedule-verification engine runs inside an ephemeral Vercel Sandbox. Supabase is the durable source of truth. GitHub contains source code and a manually triggered regression-test workflow, not the operating pipeline.

## Schedules
- Fresh episodes: every 15 minutes, within the enabled source registry.
- Independent recent recovery and grading: every two hours, limited to the last 7 Eastern calendar days.
- Existing market collection: hourly. A separate publication-time quote attempt runs only for genuinely new pending selections, using the existing SharpAPI free-tier validation.

This is 4,092 configured schedule starts in a 31-day month across Signal's three schedules, before other applications or retries. It is not a measured account-wide usage estimate. The 15-minute Schedule jitter and long audio episodes mean the 30-minute publication target is not a guaranteed SLA.

## Processing
1. Discover relevant enabled RSS episodes from the last 7 days and reuse conditional HTTP validators. Older historical selections and results remain in Supabase but are not reprocessed.
2. Retrieve a publisher transcript first; otherwise transcribe public audio temporarily using CPU Whisper. Stable partial chunks are reviewed and can publish explicit selections immediately; the newest 10-second overlap is withheld until resumed transcription confirms it. Audio is always ephemeral.
3. Extract explicit selections with independent event verification; preserve reported terms and use show-level attribution when a named speaker cannot be verified.
4. Write through the signed Vercel identity bridge to the existing Supabase ingestion RPC. Verify the receipt against the published view, compact review metadata, and remove complete transcript text. Partial or incomplete review evidence is temporary.
5. The application reads the published database view. Publication quotes have their actual capture timestamp and are unavailable when no valid match exists.
6. Recent grading and recovery run without blocking fresh reporting. Failed audio is retired after three attempts; unrelated metadata is never transcribed.

## Operations
The Supabase migrations create service-only checkpoint leases and immutable publication-quote rows. The Edge Function `signal-worker` accepts only the signed production Signal project identity; the service key remains inside Supabase. The schedule endpoint requires CRON_SECRET; previews never process production data. Inspect Vercel runtime logs for `Signal worker complete` and Supabase `signal_worker_state` for actual ingestion receipts. The legacy private transcript branch is retired; the worker does not read or write it. Completed review (including zero-selection episodes) removes raw text after persistence. Dormant retry text expires after 48 hours; episode IDs and retry metadata remain in Supabase. See TRANSCRIPT-RETENTION.md.

Local checks: `python scripts/test-signal-worker.py`, all `scripts/test-*.py`, `node --test scripts/test-*.mjs`, and `node scripts/check-release.mjs`.
