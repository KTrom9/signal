import {put,get} from '@vercel/blob';
import {collectProvider} from '../lib/provider-collection.js';
import {timingSafeEqual} from 'node:crypto';
import {readActivePublishedPicks,allowedSlot,slotPath,normalizeSharp,sharpRequest,matchQuotes,priorSlotTimes,privateComparisons} from '../lib/market-intelligence.js';
const opts={access:'private',addRandomSuffix:false,contentType:'application/json',cacheControlMaxAge:60};
const equal=(a,b)=>{const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y)};
async function request(url,key){
 const r=await fetch(url,{headers:{'X-API-Key':key,'Accept':'application/json'},signal:AbortSignal.timeout(8000)});
 if(!r.ok)throw Error('provider_'+r.status);
 return {body:await r.json(),remaining:r.headers.get('x-ratelimit-remaining')};
}
export default async function handler(req,res){
 res.setHeader('Cache-Control','no-store');
 if(req.method!=='GET')return res.status(405).json({error:'Method not allowed'});
 if(!process.env.CRON_SECRET||!equal(String(req.headers.authorization||''),'Bearer '+process.env.CRON_SECRET))return res.status(401).json({error:'Unauthorized'});
 if(process.env.SIGNAL_SHARP_COLLECTION_ENABLED!=='true'||process.env.VERCEL_ENV!=='production')return res.status(409).json({status:'paused'});
 if(!process.env.SHARP_API_KEY)return res.status(503).json({error:'SharpAPI not configured'});
 const now=Date.now();
 if(!allowedSlot(now))return res.status(200).json({status:'skipped',reason:'Outside budgeted slot'});
 let picks;
 try{picks=await readActivePublishedPicks({url:process.env.SIGNAL_SUPABASE_URL,key:process.env.SIGNAL_SUPABASE_PUBLISHABLE_KEY},now)}
 catch{return res.status(503).json({status:'unavailable',reason:'Published selections unavailable; no provider calls made'})}
 if(!picks.length){console.info('Signal market collection skipped: no eligible published selections');return res.status(200).json({status:'skipped',reason:'No eligible published pending selections'});}
 const path=slotPath(now);
 let reservation;
 try{reservation=await put(path,JSON.stringify({status:'reserved',startedAt:new Date(now).toISOString()}),{...opts,allowOverwrite:false});if(!reservation.etag)throw Error('conditional write unsupported');}
 catch{return res.status(409).json({status:'skipped',reason:'Slot already attempted or storage unavailable'});}
 try{
  const key=process.env.SHARP_API_KEY,leagues=[...new Set(picks.map(p=>p.sport))].join(',');
  const {rows,pages}=await collectProvider({request:u=>request(u,key),accountUrl:'https://api.sharpapi.io/api/v1/account',urlFor:cursor=>sharpRequest(leagues,'draftkings,fanduel',200,cursor)});
  const partial=false;
  const finished=Date.now(),normalized=normalizeSharp(rows,finished),quotes=matchQuotes(picks,normalized);
  if(rows.length&&!normalized.length)throw Error('no_valid_provider_rows');
  const snapshot={status:'available',provider:'SharpAPI',fetchedAt:new Date(finished).toISOString(),delaySeconds:60,partial,diagnostics:{pages,providerRows:rows.length,validatedRows:normalized.length,matchedQuotes:quotes.length,eligiblePicks:picks.length},quotes};
  const previous=await Promise.all(priorSlotTimes(now).map(async at=>{
   try{const r=await get(slotPath(at),{access:'private'});return r?.statusCode===200?await new Response(r.stream).json():null;}catch{return null;}
  }));
  snapshot.privateComparisons=privateComparisons(picks,snapshot,previous.filter(Boolean));
  await put(path,JSON.stringify(snapshot),{...opts,allowOverwrite:true,ifMatch:reservation.etag});
  console.info('Signal market snapshot verified',JSON.stringify({count:quotes.length,...snapshot.diagnostics,privateComparisons:snapshot.privateComparisons.length,books:[...new Set(quotes.map(q=>q.bookmaker))],fetchedAt:snapshot.fetchedAt}));
  return res.status(200).json({status:'saved',count:quotes.length,diagnostics:snapshot.diagnostics,fetchedAt:snapshot.fetchedAt,partial,provider:'SharpAPI',tier:'free'});
 }catch(err){console.warn('Signal SharpAPI collection blocked',JSON.stringify({slot:path,reason:String(err.message).slice(0,100)}));return res.status(503).json({status:'unavailable',reason:'Free-tier validation, provider response or storage failed'});}
}
