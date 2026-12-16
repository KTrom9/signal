# Team asset catalog (QA draft)
- Existing league-scoped identity resolver remains the offline and failure fallback.
- Read once per page load at /api/team-assets; CDN cache for six hours; no per-selection image API calls.
- Seed one row per existing provider team identifier, grouped by NFL/NBA/NHL/MLB/NCAA; aliases are exact and collisions are never guessed.
- Asset URLs are currently existing ESPN CDN references only, not mirrored logo binaries. Store image files in a shared Supabase Storage team-logos bucket only where reuse rights permit; set an approved_storage record after verification. No new bucket or downloads included.
- Public clients may SELECT active metadata only; no user writes. Secret/service-role key is not exposed.
- The draft SQL must be generated as a reviewed versioned migration and tested on an isolated database (including RLS, both roles, seed count, duplicate checks, and API response) before production. The local workspace lacks a Supabase CLI/Postgres instance, so no live DB mutation was performed.
