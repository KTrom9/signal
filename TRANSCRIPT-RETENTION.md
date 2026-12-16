# Signal transcript retention policy

Approved policy: retain temporary audio only while transcribing; retain full transcripts only until complete contextual review and verified database persistence, then for a seven-day safety hold. Preserve permanently verified selections, reported lines/odds/units when known, summarized reasoning, short supporting quotations, episode links/timestamps, results, provenance and performance. Do not invent missing values.

## Read-only eligibility gate

`scripts/transcript-retention.py` runs after successful database persistence in the production workflow, using existing service credentials. It verifies an explicit full-episode review receipt (not announced-card review), same transcript ID/version, zero unresolved work, matching database review date, seven elapsed days, and all linked verified selection IDs present in the published view with original evidence. Zero-selection episodes require explicit reviewer confirmation. Missing evidence, timestamps or database links fail closed. Existing records without a full review date are held, not retroactively marked complete.

## Storage limitation and next steps

A git deletion does not remove content from prior commits, forks, cached views, or clones. No automatic deletion from the current transcript branch is enabled by this change. Before enabling expiration, use private mutable object storage for raw transcript content with service-only access, verified uploads/downloads, and a durable metadata-only retention receipt that prevents re-fetching purged episodes. Keep the review queue metadata-only after expiration. Confirm storage limits and a safe coordinated history-cleanup plan before removing existing git objects; never rewrite shared history automatically. No public storage, no paid plan, no change to published intelligence. Do not mark a partial/card-only review as a complete full review merely to trigger cleanup.
