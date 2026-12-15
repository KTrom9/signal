# Signal — Sports Intelligence
Imported from SharpEdge V2 with Concept 1-inspired vector branding. The 25-pick archive is provisional, reconstructed from third-party summaries and NFL results. All simulated returns assume -110. Original prices and EV are unknown. No live candidates are verified. The DraftKings split snapshot is dated December 15, 2026, not live.

## Vercel
Import this repository with Framework Preset Other, root directory unchanged, no build command. Add server-only ODDS_API_KEY and a separate strong random SIGNAL_REFRESH_TOKEN. Do not commit either. The refresh password is entered only when requesting odds, not persisted in browser storage. The initial endpoint retrieves NFL spreads only (one credit per upstream request) because these are the only recovered active callouts. It uses a 15-minute per-instance cache and no automatic polling. This is not a global quota limiter; add durable shared caching and authentication before opening the site broadly. No automatic wagering. Actual API access, deployment, and browser testing are pending.

## Data
The snapshot is embedded in index.html and also served from data.json. The browser reloads data.json every minute, but does not collect new episodes or results. Manual source-verified updates must retain the original picks and timestamps. Automated ingestion, database storage, historical Pinnacle prices, and live EV validation are not yet implemented. Domain setup is separate.
