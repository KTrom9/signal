import {put,get,list,del} from '@vercel/blob';
import {collectMarketSplits} from '../lib/market-splits.js';
import {readMarketCompletions} from './market-games.js';
import {collectPicks} from '../lib/market-intelligence.js';
import {timingSafeEqual} from 'node:crypto';
import {readActivePublishedPicks,allowedSlot,slotPath,marketSlotPath,LEAGUES,sharpRequest,marketCollectionDates,marketSnapshot,priorSlotTimes,privateComparisons,expiredMarketPaths,readLatestSnapshot,advanceMarketHistory,MARKET_RETENTION_MS} from '../lib/market-intelligence.js';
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
 const now=Number.isFinite(req.signalScheduledAt)?req.signalScheduledAt:Date.now();
 if(!allowedSlot(now))return res.status(200).json({status:'skipped',reason:'Outside budgeted slot'});
 let picks=[],picksAvailable=true;
 try{picks=await readActivePublishedPicks({url:process.env.SIGNAL_SUPABASE_URL,key:process.env.SIGNAL_SUPABASE_PUBLISHABLE_KEY},now)}
 catch{picksAvailable=false;console.warn('Signal published selections unavailable; market collection continues');}
 const path=marketSlotPath(now);
 // Avoid a second Blob write: precheck and conditionally create the completed snapshot.
 try{const existing=await get(path,{access:'private'});if(existing?.statusCode===200)return res.status(409).json({status:'skipped',reason:'Slot already attempted'});}
 catch{return res.status(503).json({status:'unavailable',reason:'Storage unavailable'});}
 try{
  const key=process.env.SHARP_API_KEY,leagues=LEAGUES.join(',');
  const previous=await Promise.all(priorSlotTimes(now).map(async at=>{
   try{const r=await get(marketSlotPath(at),{access:'private'})||await get(slotPath(at),{access:'private'});return r?.statusCode===200?await new Response(r.stream).json():null;}catch{return null;}
  }));
  const latest=previous.find(s=>s?.status==='available'&&s.provider==='SharpAPI')||await readLatestSnapshot(async path=>{const r=await get(path,{access:'private'});return r?.statusCode===200?await new Response(r.stream).json():null;},now,marketSlotPath);
  const {rows,pages,partial,pageIssue,special,priority}=await collectPicks({picks,previous:latest,now,request:u=>request(u,key),accountUrl:'https://api.sharpapi.io/api/v1/account',urlFor:(cursor,date)=>sharpRequest(leagues,'draftkings,fanduel',200,cursor,date),dates:marketCollectionDates(now),allowPartial:true});
  const snapshot=marketSnapshot({rows,special,pages,partial,picks,picksAvailable,previous:latest,now:Date.now()});
  const unresolvedEventTimeSample=snapshot.unresolvedEventTimeSample;delete snapshot.unresolvedEventTimeSample;
  if(unresolvedEventTimeSample)console.warn('Signal SharpAPI unresolved event time sample',JSON.stringify(unresolvedEventTimeSample));
  snapshot.privateComparisons=privateComparisons(picks,snapshot,previous.filter(Boolean));
  const at=Date.parse(snapshot.fetchedAt);
  let seed=previous.filter(Boolean);
  if(!Array.isArray(latest?.marketHistory)){
   const times=priorSlotTimes(now,24).filter(t=>t>=now-MARKET_RETENTION_MS).slice(3);
   seed.push(...(await Promise.all(times.map(async t=>{try{const r=await get(marketSlotPath(t),{access:'private'});return r?.statusCode===200?await new Response(r.stream).json():null}catch{return null}}))).filter(Boolean));
  }
  const pending=Array.isArray(latest?.marketHistory)?latest.marketHistory:seed.flatMap(s=>s.eventQuotes||[]);
  const previousSplits=latest?.marketSplits||[];
  const collectSplits=new Date(now).getUTCMinutes()<15;
  const [completed,splits]=await Promise.all([readMarketCompletions(pending,at),collectSplits?collectMarketSplits({key:process.env.PROPLINE_API_KEY,leagues:[...new Set(snapshot.eventQuotes.map(q=>q.sport))],previous:previousSplits,now:at}).catch(()=>previousSplits):previousSplits]);
  snapshot.marketSplits=splits.filter(g=>Date.parse(g.start)>at);
  const history=advanceMarketHistory(snapshot,latest,seed,completed,at);
  snapshot.marketHistory=history.records;
  await put(path,JSON.stringify(snapshot),{...opts,allowOverwrite:false});
  // Earlier immutable copies may contain newly expired games. The new slot already
  // contains all retained history; remove only older market snapshots.
  if(history.expiredEvents)try{await cleanupMarketSnapshots(now,path)}catch{console.warn('Signal market history expiry cleanup will retry') }

  const {quotes,eventQuotes}=snapshot;
  const diagnostic={priority,specialMatched:quotes.filter(q=>q.market==='player_prop'||q.market==='first_half_moneyline').length,count:quotes.length,...(pageIssue?{pageIssue}:{}),...snapshot.diagnostics,privateComparisons:snapshot.privateComparisons.length,historySeries:snapshot.marketHistory.length,historyPoints:snapshot.marketHistory.reduce((n,r)=>n+r.points.length,0),books:[...new Set(eventQuotes.map(q=>q.bookmaker))],fetchedAt:snapshot.fetchedAt,lastSuccessfulAt:snapshot.lastSuccessfulAt};
  if(snapshot.diagnostics.freshQuotes)console.info('Signal market snapshot verified',JSON.stringify(diagnostic));
  else console.warn('Signal market refresh no new observations',JSON.stringify(diagnostic));
  return res.status(200).json({status:snapshot.diagnostics.freshQuotes?'saved':'no_new_observations',count:quotes.length,diagnostics:snapshot.diagnostics,fetchedAt:snapshot.fetchedAt,partial:snapshot.partial,eventQuoteCount:eventQuotes.length,provider:'SharpAPI',tier:'free'});
 }catch(err){console.warn('Signal SharpAPI collection blocked',JSON.stringify({slot:path,reason:String(err.message).slice(0,100)}));return res.status(503).json({status:'unavailable',reason:'Free-tier validation, provider response or storage failed'});}
}

// Called once per day by the central scheduler, independently of provider success.
export async function cleanupMarketSnapshots(now=Date.now(),keepPath=null){
 let cursor,deleted=0;
 do{
  const page=await list({prefix:'odds/sharp/',limit:1000,...(cursor?{cursor}:{})});
  const paths=expiredMarketPaths(page.blobs,keepPath?now+MARKET_RETENTION_MS-1:now).filter(p=>p!==keepPath);
  if(paths.length){await del(paths);deleted+=paths.length;}
  cursor=page.hasMore?page.cursor:null;
 }while(cursor);
 console.info('Signal expired market snapshots removed',deleted);
 return deleted;
}

