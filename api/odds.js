import {get} from '@vercel/blob';
import {readLatestSnapshot,snapshotAvailability,visibleQuotes,visibleObservations,marketSlotPath,visibleEventQuotes} from '../lib/market-intelligence.js';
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
 const status=availability==='fresh'&&(eventQuotes.some(q=>q.stale)||(!quotes.length&&!eventQuotes.length&&(o.quotes.length||o.eventQuotes?.length)))?'stale':availability;
 return res.status(200).json({status,provider:'SharpAPI',fetchedAt:o?.fetchedAt??null,delaySeconds:60,partial:!!o?.partial,collectionEnabled:process.env.SIGNAL_SHARP_COLLECTION_ENABLED==='true',lastSnapshotCount:o?.quotes.length??0,quotes,eventQuotes,observations:visibleObservations(o,now)});
}
