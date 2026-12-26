import {gradeIndependentPOTDs} from './potd-settlement.mjs';
import {marketCandidates} from './potd-candidates.mjs';
import {scorePOTD} from './potd-intelligence.mjs';
// Signal's daily designation is fixed once recorded; grading remains in the published picks.
import './source-preferences.js';
import './handicapper-profiles.js';
import './sdna-ui.js';

const dayOf=now=>new Date(now).toLocaleDateString('en-CA',{timeZone:'America/Detroit'});
const pickRow=r=>Object.fromEntries(['id','eventId','gameDate','independentPOTD','sport','team','opponent','selection','market','direction','line','quotedPrice','reportedOdds','startTime','source','handicapper','host','sourceUrl'].map(k=>[k,r[k]]));

export function potdDue(now=Date.now()){
 const hour=Number(new Intl.DateTimeFormat('en-US',{
  timeZone:'America/New_York',
  hour:'2-digit',hourCycle:'h23'
 }).format(new Date(now)));

 return hour>=10;
}

// Rank on observed weighted evidence, not a normalized score from a tiny sample.
// Keep the original displayed score, coverage and factor breakdown untouched.
const rankPoints=i=>Object.values(i.breakdown||{}).reduce((sum,f)=>sum+(f.available?f.points:0),0);

export function choosePOTD(data,now=Date.now(),market={}){
 if(!potdDue(now))return null;
 const day=dayOf(now),dna=globalThis.SignalDNA;
 const supported=dna.rankPOTD(data,day,null,now);

 const normalize=v=>String(v??'').toLowerCase().trim();

 const teamKey=(sport,name)=>{
  const t=globalThis.SignalUIIcons?.team(sport,name);
  return t?.id!=null
   ?'id:'+t.id
   :normalize(name).replace(/[^a-z0-9]/g,'');
 };

 const teams=r=>[
  teamKey(r.sport,r.team),
  teamKey(r.sport,r.opponent)
 ].sort().join('|');

 const sameEvent=(a,b)=>
  normalize(a.sport)===normalize(b.sport)
  &&teams(a)===teams(b)
  &&Math.abs(Date.parse(a.startTime)-Date.parse(b.startTime))<=900000;

 const marketType=r=>({
  spreads:'spread',
  totals:'total',
  h2h:'moneyline'
 }[normalize(r.market)]||normalize(r.market));

 const sameMarket=(a,b)=>marketType(a)===marketType(b);

 const sameSelection=(a,b)=>
  sameEvent(a,b)&&sameMarket(a,b)
  &&(marketType(a)==='moneyline'||a.line===b.line)
  &&(marketType(a)==='total'
   ?normalize(a.direction)===normalize(b.direction)
   :teamKey(a.sport,a.team)===teamKey(b.sport,b.team));

 const independent=marketCandidates(market,now)
  .filter(g=>!supported.some(h=>sameSelection(g.row,h.row)));

 const profiles=globalThis.SignalProfiles.collect(data);

 for(const g of independent){
  const opposing=new Set();

  for(const x of profiles){
   if(x.settled||x.quality!=='verified'||!x.key)continue;

   const a=g.row,b=x.row;
   if(!sameEvent(a,b)||!sameMarket(a,b))continue;

   const opposite=marketType(a)==='total'
    ?a.line===b.line
      &&['over','under'].includes(normalize(b.direction))
      &&normalize(a.direction)!==normalize(b.direction)
    :teamKey(a.sport,a.team)===teamKey(b.sport,b.opponent)
      &&(marketType(a)==='moneyline'||a.line===-b.line);

   if(opposite)opposing.add(x.id);
  }

  g.opponents=opposing.size;
 }

 const candidates=[...supported,...independent]
  .map(g=>({...g,intelligence:scorePOTD(g,data,market,now)}))
  .filter(g=>g.intelligence&&g.row?.id&&Date.parse(g.row.startTime)>now)
  .sort((a,b)=>
   rankPoints(b.intelligence)-rankPoints(a.intelligence)||
   b.intelligence.coverage-a.intelligence.coverage||
   (b.intelligence.score??-1)-(a.intelligence.score??-1)||
   Date.parse(a.row.startTime)-Date.parse(b.row.startTime)||
   a.key.localeCompare(b.key)
  );

 const top=candidates[0];
 if(!top?.row?.id)return null;

 return {
  day,
  selectedAt:new Date(now).toISOString(),
  row:pickRow(top.row),
  items:top.items.map(x=>({row:pickRow(x.row)})),
  opponents:top.opponents||0,
  intelligence:top.intelligence
 };
}

export function gradePOTDs(entries,data,now=Date.now()){
 const settled=new Map((data.history||[]).map(r=>[r.id,r]));
 return entries.map(entry=>{
  const actual=settled.get(entry.row.id),result=String(entry.settlement?.result||actual?.result||'').toLowerCase();
  const outcome=['win','loss','push','void','cancelled','canceled'].includes(result)?result:Date.parse(entry.row.startTime)<=now?'awaiting':'upcoming';
  return {...entry,outcome};
 });
}
// Retry transient Blob version conflicts without losing history.
function isBlobConflict(error){
 return /etag mismatch|precondition failed|already exists/i.test(
  String(error?.message||error)
 )||error?.status===412||error?.statusCode===412;
}

const retryDelay=ms=>new Promise(resolve=>setTimeout(resolve,ms));

export async function readPOTDs({
 data,now=Date.now(),get,put,head,path,market={},publish=true
}){
 let stage='initializing';

 const read=async()=>{
  let before=null;

  // Obtain authoritative storage metadata before reading.
  if(publish&&head){
   stage='ledger metadata before read';

   try{
    before=await head(path);
   }catch(error){
    if(error?.name!=='BlobNotFoundError')throw error;
   }
  }

  stage='ledger download';

  const result=await get(path,{
   access:'private',
   useCache:false
  });

  if(!result){
   if(before)throw Error('POTD ledger precondition failed');
   return {entries:[],etag:null};
  }

  if(result.statusCode!==200)
   throw Error('POTD ledger unavailable');

  stage='ledger decode';

  const entries=await new Response(result.stream).json();

  if(!Array.isArray(entries))
   throw Error('Invalid POTD ledger');

  // Read-only API requests do not require a write ETag.
  if(!publish)return {entries,etag:null};

  let etag=result.blob?.etag||result.etag;

  if(head){
   stage='ledger metadata after read';

   const after=await head(path);

   if(!before?.etag||before.etag!==after.etag)
    throw Error('POTD ledger precondition failed: version changed');

   console.info('POTD metadata checked',JSON.stringify({
    downloadTagMatchesMetadata:etag===after.etag,
    entries:entries.length
   }));

   // Use the storage API's authoritative version.
   etag=after.etag;
  }

  if(!etag)
   throw Error('POTD ledger ETag unavailable');

  return {entries,etag};
 };

 for(let attempt=0;attempt<4;attempt++){
  try{
   const ledger=await read();

   if(!publish)
    return gradePOTDs(ledger.entries,data,now);

   stage='POTD settlement';
   let entries=await gradeIndependentPOTDs(
    ledger.entries,now
   );

   let changed=entries.some(
    (entry,i)=>entry!==ledger.entries[i]
   );

   const today=dayOf(now);

   if(potdDue(now)&&!entries.some(e=>e.day===today)){
    stage='POTD candidate evaluation';
    const availableMarket=typeof market==='function'?await market(now):market;
    const chosen=choosePOTD(data,now,availableMarket);

    if(chosen){
     entries=[...entries,chosen];
     changed=true;
    }
   }

   if(changed){
    stage='conditional ledger write';
    await put(path,JSON.stringify(entries),{
     access:'private',
     addRandomSuffix:false,
     contentType:'application/json',
     cacheControlMaxAge:60,
     ...(ledger.etag
      ?{allowOverwrite:true,ifMatch:ledger.etag}
      :{allowOverwrite:false})
    });

    console.info(
     'POTD ledger saved',
     JSON.stringify({
      entries:entries.length,
      day:entries.at(-1)?.day,
      selection:entries.at(-1)?.row?.selection
     })
    );
   }

   return gradePOTDs(entries,data,now);

  }catch(error){
   console.warn('POTD operation failed',JSON.stringify({
    stage,
    attempt:attempt+1,
    message:String(error?.message||error)
   }));

   if(!isBlobConflict(error)||attempt===3)
    throw error;

   console.warn(
    'POTD Blob conflict; refreshing ledger',
    attempt+1
   );

   await retryDelay(250*(attempt+1));
  }
 }
}
