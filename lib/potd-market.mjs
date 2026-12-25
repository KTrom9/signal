import { get } from '@vercel/blob';

import {
  readLatestSnapshot,
  marketSlotPath,
  visibleEventQuotes,
  visibleMarketHistory
} from './market-intelligence.js';

export async function readPOTDMarket(now = Date.now()) {
  const read = async path => {
    const result = await get(path, {
      access: 'private'
    });

    return result?.statusCode === 200
      ? await new Response(result.stream).json()
      : null;
  };

  const snapshot =
    await readLatestSnapshot(read, now, marketSlotPath) ||
    await readLatestSnapshot(read, now);

  return {
    fetchedAt: snapshot?.fetchedAt ?? null,
    quotes: visibleEventQuotes(snapshot, now),
    history: visibleMarketHistory(snapshot, now),
    splits: (snapshot?.marketSplits || [])
      .filter(game => Date.parse(game.start) > now)
  };
}
