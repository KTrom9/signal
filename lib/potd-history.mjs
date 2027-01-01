import {buildEVIndex} from './expected-value.mjs';
import {gradeIndependentPOTDs} from './potd-settlement.mjs';
import {marketCandidates,eligiblePOTDPrice} from './potd-candidates.mjs';
import {scorePOTD} from './potd-intelligence.mjs';
// Signal's daily designation is fixed once recorded; grading remains in the published picks.
import './source-preferences.js';
import './handicapper-profiles.js';
import './sdna-ui.js';

const dayOf=now=>new Date(now).toLocaleDateString('en-CA',{timeZone:'America/Detroit'});
const pickRow=r=>Object.fromEntries(['id','eventId','gameDate','independentPOTD','sport','team','opponent','selection','market','direction','line','quotedPrice','reportedOdds','originalQuotedPrice','startTime','source','handicapper','host','sourceUrl'].map(k=>[k,r[k]]));

export function potdDue(now=Date.now()){
 const hour=Number(new Intl.DateTimeFormat('en-US',{
  timeZone:'America/New_York',
  hour:'2-digit',hourCycle:'h23'
 }).format(new Date(now)));

 return hour>=10;
}

export function choosePOTD(data,now=Date.now(),market={},onRanked=null){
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

 const index=buildEVIndex(market.quotes||[],now);
 const all=[...supported,...independent];
 const eligible=all
  .map(g=>({...g,intelligence:scorePOTD(g,data,market,now)}))
  .filter(g=>g.intelligence&&g.row?.id&&Date.parse(g.row.startTime)>now&&dayOf(Date.parse(g.row.startTime))===day)
  .map(g=>{
   const current=g.intelligence.bestPrice;
   const price=current??g.row.quotedPrice??g.row.reportedOdds;
   if(!eligiblePOTDPrice(price))return null;
   const row={...g.row,quotedPrice:price};
   if(!row.independentPOTD)row.originalQuotedPrice=g.row.quotedPrice??g.row.reportedOdds;
   const publicationEV=selectionEV(row,market,now,null,index);
   return {...g,row,intelligence:{...g.intelligence,publicationEV,priceSource:current!=null?'market':'reported'}};
  }).filter(Boolean);
 // Prefer actionable sportsbook prices. Only fall back to a verified source
 // quote if the entire eligible slate lacks a current price.
 const live=eligible.filter(g=>g.intelligence.priceSource==='market');
 const candidates=(live.length?live:eligible).sort((a,b)=>
   b.intelligence.rankingScore-a.intelligence.rankingScore||
   (b.intelligence.publicationEV?.ev??0)-(a.intelligence.publicationEV?.ev??0)||
   b.intelligence.coverage-a.intelligence.coverage||
   Date.parse(a.row.startTime)-Date.parse(b.row.startTime)||
   a.key.localeCompare(b.key)
  );

 const top=candidates[0];
 // Keep the existing evaluation counts with the designation for display.
 const evaluation={
  marketEvents:new Set((market.quotes||[]).filter(q=>dayOf(Date.parse(q.start))===day&&Date.parse(q.start)>now).map(q=>q.sport+'|'+q.eventId)).size,
  evaluated:all.length,eligible:eligible.length,liveEligible:live.length,
  ranked:candidates.length
 };
 console.info('POTD evaluation',JSON.stringify({
  day,...evaluation,
  top:candidates.slice(0,10).map(g=>({selection:g.row.selection,id:g.row.id,price:g.row.quotedPrice,score:g.intelligence.score,coverage:g.intelligence.coverage,ev:g.intelligence.publicationEV?.ev??null}))
 }));
 if(!top?.row?.id)return null;
 if(onRanked)onRanked(candidates);
 return {
  day,
  selectedAt:new Date(now).toISOString(),
  evaluation,
  row:pickRow(top.row),
  items:top.items.map(x=>({row:pickRow(x.row)})),
  opponents:top.opponents||0,
  intelligence:top.intelligence
 };
}

// Use the same exact selection and current best offered price, never the
// personality's historic quote as though it were still available.
export function selectionEV(row,market,now=Date.now(),book=null,evIndex=null){
 const key=(sport,name)=>{const t=globalThis.SignalUIIcons?.team(sport,name);return t?.id!=null?'id:'+t.id:String(name??'').toLowerCase().replace(/[^a-z0-9]/g,'');};
 const m=String(row.market??'').toLowerCase();
 const type=/^(moneyline|money line|h2h|ml)$/.test(m)?'h2h':/^(spread|spreads|puck line|run line)$/.test(m)?'spreads':/^(total|totals|over under)$/.test(m)?'totals':null;
 if(!type)return null;
 const quotes=market.quotes||[],index=evIndex||buildEVIndex(quotes,now);
 const teams=[key(row.sport,row.team),key(row.sport,row.opponent)].sort().join('|');
 if(!row.team||!row.opponent||!row.startTime)return null;
 const selected=type==='totals'?String(row.direction??'').toLowerCase():key(row.sport,row.team);
 const matches=quotes.filter(q=>q.sport===row.sport&&q.market===type&&
  (!book||q.bookmaker===book)&&
  Math.abs(Date.parse(q.start)-Date.parse(row.startTime))<=900000&&
  [key(row.sport,q.home),key(row.sport,q.away)].sort().join('|')===teams&&
  (type==='totals'?String(q.team).toLowerCase():key(row.sport,q.team))===selected&&
  (type==='h2h'?q.line===null:q.line===row.line));
 // Never substitute a lower price with an estimate for the selected best price.
 const best=matches.filter(q=>!q.stale&&!q.frozen&&Number.isFinite(q.price)&&Math.abs(q.price)>=100).sort((a,b)=>b.price-a.price)[0];
 return best?index.get(best):null;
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
 data,now=Date.now(),get,put,head,path,market={},publish=true,onPublished=null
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
   // Reuse the existing snapshot reader, once at most per scheduled invocation.
   // Capture only the last observed pregame price for EV-tracked POTDs.
   // Do not alter their original designation, publication estimate or odds.
   const pending=entries.filter(e=>e.intelligence?.publicationEV&&Date.parse(e.row.startTime)>now);
   const due=potdDue(now)&&!entries.some(e=>e.day===today);
   let availableMarket;
   if(due||pending.length)availableMarket=typeof market==='function'?await market(now):market;
   if(pending.length){
    entries=entries.map(entry=>{
     if(!pending.includes(entry))return entry;
     const published=entry.intelligence.publicationEV;
     const latest=selectionEV(entry.row,availableMarket,now,published.book);
     if(!latest||Date.parse(latest.observedAt)<=Date.parse(entry.lastPregameEV?.observedAt||published.observedAt))return entry;
     changed=true;
     return {...entry,lastPregameEV:latest};
    });
   }
   let publication=null;
   if(due){
    stage='POTD candidate evaluation';
    let ranked;
    const chosen=choosePOTD(data,now,availableMarket,onPublished?candidates=>{ranked=candidates}:null);

    if(chosen){
     entries=[...entries,chosen];
     if(onPublished)publication={chosen,ranked,market:availableMarket,now};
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

   // Only notify after a successful immutable public write. No shadow work on the public read path.
   if(publication)onPublished(publication);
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


