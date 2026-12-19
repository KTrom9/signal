# Signal live database handoff
- The existing project is Signal (fczibzjmsmiwiuiifigb); no new paid infrastructure.
- The Vercel read API uses SIGNAL_SUPABASE_URL and SIGNAL_SUPABASE_PUBLISHABLE_KEY only.
- Set the GitHub Actions repository secret SIGNAL_SUPABASE_SERVICE_ROLE_KEY using the Signal project server-only key. Never commit it or put it in frontend/Vercel public configuration.
- Database mode is activated only when this secret is set. Until then the previous snapshot publication remains active. In DB mode the existing workflow hydrates from the database, uses the same extractor and grader, archives private files first, then calls the transactional ingest RPC. It does not commit routine data to main. If DB requests fail, it fails closed and retains private transcripts for a later retry.
- Apply pending SQL migrations before deploying matching application code. Source Identity V1 adds `signal_source_intelligence` and `signal_source_intelligence_public`; the migration performs the initial verified backfill and installs publication/settlement refresh triggers. No raw selection copy or scheduled worker is introduced.
- The browser marks fallback data stale and polls the published API; SharpAPI and Pinnacle behavior are unchanged.
- Do not merge until existing pipeline tests, database bridge tests and read adapter tests pass, and concurrent reconciliation is synchronized to Supabase. Source controls and handicapper profiles reuse the separate personalized-sources branch; preferences remain local until Google OAuth and authenticated database synchronization are configured. No unverified candidate is activated by a source preference.

## Source intelligence
- `/api/intelligence` reads the precomputed public intelligence view alongside recent raw published selections. Rolling 7/14/30/60-day statistics are derived in the database from stored daily points so old dates expire without a scheduler.
- Selection publication or grading refreshes only the affected person or unattributed source identity. Multi-host podcast statistics remain separate at the handicapper identity.
- UI code may use the bundled snapshot as a stale fallback, but it does not infer new results or substitute generated records when Supabase is unavailable.

## Account setup
Signal uses the existing RLS-protected user_profiles table to synchronize source preferences. Google sign-in is hidden until the provider is enabled in the dedicated Signal Supabase project. Configure Google OAuth in Supabase Auth > Providers, add the Supabase callback https://fczibzjmsmiwiuiifigb.supabase.co/auth/v1/callback in Google Cloud, and allow https://signal.pourcue.com/api/account?action=callback in Supabase Auth URL configuration. The public API never returns service-role keys or session tokens. After cutover a missing writer secret fails closed; frozen JSON remains a release rollback fallback only.
