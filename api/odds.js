import {get} from '@vercel/blob';
import {slotPath,SLOT_MS,allowedSlot,visibleQuotes,visibleObservations} from '../lib/market-intelligence.js';
export default async function handler(req,res){
 res.setHeader('X-Content-Type-Options','nosniff');
 res.setHeader('Cache-Control','public, max-age=120, s-maxage=900, stale-while-revalidate=30');
 if(req.method!=='GET'&&req.method!=='HEAD'){res.setHeader('Allow','GET, HEAD');return res.status(405).json({error:'Read only'});}
 const now=Date.now();
 try{
  // At most two cache-backed reads; never list private historical files.
  for(let i=0;i<2;i++){
   const t=now-i*SLOT_MS;if(!allowedSlot(t))continue;
   const result=await get(slotPath(t),{access:'private'});
   if(!result||result.statusCode!==200)continue;
   const o=await new Response(result.stream).json();
   if(o.status!=='available'||!Number.isFinite(Date.parse(o.fetchedAt))||now-Date.parse(o.fetchedAt)>3600000)continue;
   return res.status(200).json({status:'available',provider:'SharpAPI',fetchedAt:o.fetchedAt,delaySeconds:60,partial:!!o.partial,quotes:visibleQuotes(o,now),observations:visibleObservations(o,now)});
  }
  return res.status(200).json({status:process.env.SIGNAL_SHARP_COLLECTION_ENABLED==='true'?'awaiting_snapshot':'paused',provider:'SharpAPI',fetchedAt:null,delaySeconds:60,quotes:[],observations:[]});
 }catch{res.setHeader('Cache-Control','no-store');return res.status(503).json({error:'Market snapshot temporarily unavailable'});}
}
