# Signal 2.0 QA release
The user-provided mockups are the visual target. This is an incremental release on the current application, not a replacement or a production promotion.

- Daily Board: restrained black and gold surfaces, tighter matchup card layout, team identity fallback, evidence-backed verification and distinct-source agreement labels, original/observed line comparison, current sportsbook prices. No simulated quote rendered as a current price.
- Results / Performance: retain historical result verification, simulated-risk labeling, gold chart styling, calendar and date scrubbers.
- Market: published pending selections from Supabase, two-book price filter, tracked market type filters, actual recorded observation history from the bounded private archive; two-point reported/latest comparison when no history exists. Missing actual CLV or split data remains unavailable.
- Signals: group personalities into compact, expandable show cards while preserving individual follow settings and individual performance attribution, and retain the existing profile and account flow.
- Navigation: modal edge-swipe tray with keyboard, backdrop and reduced-motion handling.
- Team catalog: read-only metadata API, local fallback, and reviewed migration draft; do not execute the draft in production. Third-party logo binaries are not mirrored without permission.
- Evidence: original publisher links and verified timestamp text. No source-provided playable audio URL currently exists in the published contract; do not fabricate an audio player, waveform, quote, or clip.
- Free odds collection: no new provider or paid plan; no provider call if Supabase pending selection read fails. No provider collection in QA/preview.

Release checks: run the full Node test suite and check-release; then inspect all five views on 360–430px and desktop, verify drawer, source follow, profile navigation, bookmark, authenticated account sync, and market chart using real current observations. Confirm production database migration separately; require owner approval before merging to main.
