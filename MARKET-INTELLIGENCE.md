# Signal Intelligence release staging

The public market UI is provider-neutral. Existing Pinnacle historical records remain attributed to Pinnacle. The SharpAPI adapter is intentionally not connected to the production collector: authenticated schema, pagination, actual coverage, free plan storage/display permissions, and quota controls must be verified before activation.

Target: 30-minute pregame collection during 08:00–24:00 ET, two-hour overnight checks, discretionary 5–10 minute checks for near-start selections only if operation budget permits. 36 baseline cycles/day, up to 1,116 per 31 days. Two writes per cycle would exceed the 2,000 advanced-operation free allowance; do not enable until a one-write/changed-data strategy and concurrency protection are tested. Preserve provider provenance, no public SharpAPI historical line movement or CLV until licensed. No browser-triggered provider requests. No new paid service or production odds activation.

The podcast pipeline now checks publisher-provided timestamped transcripts before audio, processes multiple checkpointed chunks using one download/model, and uses a 30-minute retry delay. Existing hourly research/publishing automation still validates selections; a workflow success is not proof of publication. No inferred picks.
