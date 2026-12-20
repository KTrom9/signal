# Signal active-worker retention policy

Audio and downloaded media exist only inside ephemeral worker sandboxes, then are removed. Full transcript text is deleted immediately following completed review and verified database persistence. Unresolved or partial text is a temporary checkpoint only: expire after 24 hours from transcription, leaving the episode and retry metadata so it can be retrieved again when due. No seven-day hold on active worker media. Preserve verified selections, reported odds, publication quote evidence, short supporting quotations, episode links, timestamps and graded results. Never mark incomplete work verified just to delete text.

The legacy read-only transcript-retention audit and old Git history are not the active processing path; no automatic history rewrite or Git archive publication is performed.
