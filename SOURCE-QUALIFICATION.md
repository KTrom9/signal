# Candidate qualification — 2026-12-16

Owner requested qualification and activation of qualifying candidates. No candidate has passed all gates. No new source, production deployment, data ingestion, or paid service was enabled. Existing three feeds unchanged.

## Priority validation
- Eric Wright (Free NFL Bets): Apple Podcasts identifies host, recent Dec 3 and Dec 10 weekly releases, and distinction between own selections and leans. Public listings show self-reported losses, not independently graded results. Direct RSS and official-plays landing page were not accessible in research tooling; no evidence that all selections are freely accessible. No exact pregame selection sample verified. https://podcasts.apple.com/us/podcast/free-nfl-bets/id1578985617 ; https://podcasts.apple.com/ie/podcast/week-14-nfl-bets-2026-free-nfl-picks/id1578985617?i=1000806705374 ; https://easymoneywins.systeme.io/4bf1bae4
- Matt Watson (Bettor's Last Stand): radio station identifies host; publisher includes losing-week summaries. Most recent index entry located Nov 6; no December archive verified. Direct RSS access and individual pregame evidence unresolved. https://watchdognetwork.com/ ; https://rss.com/podcasts/bettors-last-stand/ ; https://specstream.ai/data/podcasts/show/bettor-s-last-stand-6750197

## Commercial holds
- Brad Powers: sells newsletter and selection-related products; public subset may exist but not qualified. https://www.bradpowerssports.com/services-store.html
- Ian Cameron: show advertises paid membership for full daily selections; personal paid picks offering. https://podcasts.apple.com/us/podcast/the-ice-guys/id1551866118 ; https://www.patreon.com/iceguys/posts/for-patreon-ice-157828778
- Joe Dellera: recent active podcast but personal promotional code and AI product link. https://podcasts.apple.com/us/podcast/cash-that/id1602245050 ; https://linktr.ee/joedellera
- Malcolm Bamford: shared show promotions and paid bonus material; individual independence unresolved. https://podcasts.apple.com/us/podcast/mlb-gambling-podcast/id1570352899
- Sean Green and Ryan Kramer: shared show promotes paid subscriptions and partner products; personal independence unresolved. https://podcasts.apple.com/ca/podcast/sports-gambling-podcast-live-on-vsin-8-14-26/id464722938?i=1000783448260
- Existing registry holds retained: Andy Molitor, Drew Dinsick, Greg Peterson, Rob Donaldson, Colby Dant, Alex Christenson, Ryan Gilbert. Prior screening evidence in lib/research-registry.js; no new independent clearance.

## Activation gate
Validate free permitted direct retrieval, exact attributed pregame samples with timestamps and independent matchup/result corroboration, evidence of losing selections, and commercial independence. Do not use promotional records or self-reported aggregate records as picks. Test duplicate detection and source isolation before enabling. The current transcribe-podcasts.py FEEDS dictionary is fixed; registry entries alone do not activate collection. Add a shared gated feed adapter only after qualification; do not modify active feed automation for speculative candidates. Initial backfill window Oct 18–Dec 16 inclusive, with new releases first. Preserve original selection IDs and existing records. No additional services. Separate production approval required.
