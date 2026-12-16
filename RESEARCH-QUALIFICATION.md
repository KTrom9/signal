# Phase 5 — Research qualification and private QA intake

No new source is authorized. Registry lifecycle: candidate → validation → QA → active; hold is a fail-closed screening state. Seven prior candidates are held following publishing-channel promotion screening; Eric Wright is in validation only. These are internal screening decisions, not accusations of misconduct. Existing three podcast feeds and all production jobs remain unchanged.

## Source qualification
Before QA, document identity, freely accessible source, public losing-day recaps, pregame evidence, and independence from selling picks, premium memberships and promotional products/affiliate activity. Set approved HTTPS origins only after manual validation. Owner approval of publication is separate from following. Candidates are never activated through the UI.

## Intake contract
Existing scheduled research task can later POST to the private preview /api/research-qa endpoint with action observe, observation {personId,url,documentId,channel,publishedAt,capturedAt,access:'public-free',promotional:false,attributionVerified:true,excerpt,selections:[{eventId,sport,market,selectionKey,selection,kind,explicit:true,eventVerified:true,startTime,line,odds,units,evidence,reason}]}. Missing prices/stakes stay null. Exact excerpt containment is checked. Explicit flags must be set only by reviewed external evidence; the code does not independently prove their truth. Use stable event and outcome IDs; distinct lines stay distinct. No automatically inferred picks from headlines. Review action requires key, decision and reason; status returns counts.

Private Vercel Blob queue uses conditional writes, bounded capacity, source origin allowlist and an independent QA secret. Endpoint is disabled unless SIGNAL_RESEARCH_QA_ENABLED=true in preview and SIGNAL_RESEARCH_SECRET is configured. Do not enable without reviewing included Blob usage and access. No new cron, paid APIs or Actions jobs. No public endpoint exposes queue contents. No actual production publisher is connected; QA state cannot write data.json or affect the existing pipeline.

## Rollout
First qualify one written source. Observe seven days with at least five verified selections, no unresolved/rejected items, and review full wins/losses coverage. The computed gate is necessary, not sufficient; explicit owner approval required. No guaranteed timing. Backfill up to 90 days, never live; only with original pregame timestamp and evidence. Connect scheduler discovery and reviewed publication in a separate approved step. Provider adapters and automated score matching for new markets remain to be implemented and validated. Current market and existing podcast processing are unchanged.

## Tests
Vercel build executes existing market, preference, personalized view, profile, research gate tests and release syntax/seed consistency. Preview build is the deployment authority; no new GitHub Actions.

## Screening audit — 2026-12-15
Evidence links are recorded in the registry. Channel promotion does not prove individual compensation. Eric Wright's historical losing record is self-reported. No activation, scheduler modification, production publishing or data import is authorized. Existing podcast backfill stays outside this change.
