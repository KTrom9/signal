# Signal live database handoff
- The existing project is Signal (fczibzjmsmiwiuiifigb); no new paid infrastructure.
- The Vercel read API uses SIGNAL_SUPABASE_URL and SIGNAL_SUPABASE_PUBLISHABLE_KEY only.
- Set the GitHub Actions repository secret SIGNAL_SUPABASE_SERVICE_ROLE_KEY using the Signal project server-only key. Never commit it or put it in frontend/Vercel public configuration.
- Database mode is activated only when this secret is set. Until then the previous snapshot publication remains active. In DB mode the existing workflow hydrates from the database, uses the same extractor and grader, archives private files first, then calls the transactional ingest RPC. It does not commit routine data to main. If DB requests fail, it fails closed and retains private transcripts for a later retry.
- Apply the two SQL migrations before deploying this application code. They were applied to the connected Signal database during migration.
- The browser marks fallback data stale and polls the published API; SharpAPI and Pinnacle behavior are unchanged.
- Do not merge until existing pipeline tests, database bridge tests and read adapter tests pass, and concurrent reconciliation is synchronized to Supabase. Source controls and handicapper profiles reuse the separate personalized-sources branch; preferences remain local until Google OAuth and authenticated database synchronization are configured. No unverified candidate is activated by a source preference.

## Account setup
Signal uses the existing RLS-protected user_profiles table to synchronize source preferences. Google sign-in is hidden until the provider is enabled in the dedicated Signal Supabase project. Configure Google OAuth in Supabase Auth > Providers, add the Supabase callback https://fczibzjmsmiwiuiifigb.supabase.co/auth/v1/callback in Google Cloud, and allow https://signal.pourcue.com/api/account?action=callback in Supabase Auth URL configuration. The public API never returns service-role keys or session tokens. After cutover a missing writer secret fails closed; frozen JSON remains a release rollback fallback only.
