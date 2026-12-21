import {get} from '@vercel/blob';
import {readLatestSnapshot,snapshotAvailability,visibleQuotes,visibleObservations,marketSlotPath,visibleEventQuotes,priorSlotTimes,MARKET_RETENTION_MS,internalEventObservations,visibleMarketHistory,HISTORY_WINDOW_MS} from '../lib/market-intelligence.js';
export default async function handler(req,res){
 res.setHeader('X-Content-Type-Options','nosniff');
 res.setHeader('Cache-Control','public, max-age=60, s-maxage=300, stale-while-revalidate=30');
 if(req.method!=='GET'&&req.method!=='HEAD'){res.setHeader('Allow','GET, HEAD');return res.status(405).json({error:'Read only'});}
 const now=Date.now(),read=async path=>{
  const result=await get(path,{access:'private'});
  return result?.statusCode===200?await new Response(result.stream).json():null;
 };
 const o=await readLatestSnapshot(read,now,marketSlotPath)||await readLatestSnapshot(read,now);
 const quotes=visibleQuotes(o,now),eventQuotes=visibleEventQuotes(o,now),availability=snapshotAvailability(o,now);
 const status=o?.collectionStatus==='no_new_observations'?(quotes.length||eventQuotes.length?'stale':'unavailable'):availability==='fresh'&&(eventQuotes.some(q=>q.stale)||(!quotes.length&&!eventQuotes.length&&(o.quotes.length||o.eventQuotes?.length)))?'stale':availability;
 return res.status(200).json({status,provider:'SharpAPI',fetchedAt:o?.collectionStatus==='no_new_observations'?(o.lastSuccessfulAt??null):(o?.fetchedAt??null),delaySeconds:60,partial:!!o?.partial,collectionEnabled:process.env.SIGNAL_SHARP_COLLECTION_ENABLED==='true',lastSnapshotCount:o?.quotes.length??0,quotes,eventQuotes,marketSplits:(o?.marketSplits||[]).filter(g=>Date.parse(g.start)>now),observations:[]});
}


// Called only after server-side administrator authentication via /api/account.
export async function readInternalMarketHistory(now=Date.now()){
 const read=async path=>{try{const r=await get(path,{access:'private'});return r?.statusCode===200?await new Response(r.stream).json():null}catch{return null}};
 const o=await readLatestSnapshot(read,now,marketSlotPath)||await readLatestSnapshot(read,now);
 if(!o)return {observations:[]};
 const linked=visibleObservations(o,now).map(r=>({...r,points:r.points.filter(p=>Date.parse(p.observedAt)>=now-HISTORY_WINDOW_MS)})).filter(r=>r.points.length);
 if(Array.isArray(o.marketHistory))return {observations:[...linked,...visibleMarketHistory(o,now)]};
 const paths=priorSlotTimes(now,24).filter(t=>t>=now-MARKET_RETENTION_MS).map(marketSlotPath).filter(p=>p!==marketSlotPath(Date.parse(o.fetchedAt)));
 const prior=await Promise.all(paths.map(read));
 return {observations:[...linked,...internalEventObservations(o,prior,now)]};
}


// Private snapshot lookup for an explicitly requested Market tile; no new collection.
export async function readMarketSlipQuotes(now=Date.now()){
 const read=async path=>{const r=await get(path,{access:'private'});return r?.statusCode===200?await new Response(r.stream).json():null};
 const o=await readLatestSnapshot(read,now,marketSlotPath)||await readLatestSnapshot(read,now);
 return [...visibleEventQuotes(o,now),...visibleQuotes(o,now)];
}
