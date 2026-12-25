import {gradeIndependentPOTDs} from './potd-settlement.mjs';
import {marketCandidates} from './potd-candidates.mjs';
import {scorePOTD} from './potd-intelligence.mjs';
// Signal's daily designation is fixed once recorded; grading remains in the published picks.
import './source-preferences.js';
import './handicapper-profiles.js';
import './sdna-ui.js';

const dayOf=now=>new Date(now).toLocaleDateString('en-CA',{timeZone:'America/Detroit'});
const pickRow=r=>Object.fromEntries(['id','eventId','gameDate','independentPOTD','sport','team','opponent','selection','market','direction','line','quotedPrice','reportedOdds','startTime','source','handicapper','host','sourceUrl'].map(k=>[k,r[k]]));

export function choosePOTD(data,now=Date.now(),market={}){
 const day=dayOf(now),dna=globalThis.SignalDNA;

 const hour=Number(new Intl.DateTimeFormat('en-US',{
  timeZone:'America/New_York',
  hour:'2-digit',hourCycle:'h23'
 }).format(new Date(now)));

 if(hour<7)return null;

 const minimum=hour<10?85:70;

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
  .filter(g=>g.intelligence&&
   Number.isFinite(g.intelligence.score)&&
   g.intelligence.score>=minimum
   &&g.intelligence.coverage>=55
   &&(!g.row.independentPOTD||[
    'marketMovement','lineValue','bettingSplits'
   ].every(key=>g.intelligence.breakdown[key]?.available)))
  .sort((a,b)=>
   b.intelligence.score-a.intelligence.score||
   b.intelligence.coverage-a.intelligence.coverage||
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
export async function readPOTDs({data,now=Date.now(),get,put,path,market={},publish=true}){
 const read=async()=>{const result=await get(path,{access:'private'});if(!result)return {entries:[],etag:null};if(result.statusCode!==200)throw Error('POTD ledger unavailable');const entries=await new Response(result.stream).json();if(!Array.isArray(entries))throw Error('Invalid POTD ledger');return {entries,etag:result.blob?.etag||result.etag};};
 let ledger=await read();

 if(publish){
  const graded=await gradeIndependentPOTDs(ledger.entries,now);

  if(graded.some((e,i)=>e!==ledger.entries[i])){
   if(!ledger.etag)throw Error('POTD ledger ETag unavailable');

   try{
    await put(path,JSON.stringify(graded),{
     access:'private',
     addRandomSuffix:false,
     contentType:'application/json',
     cacheControlMaxAge:60,
     allowOverwrite:true,
     ifMatch:ledger.etag
    });
   }catch{
    // Retry on the next scheduled cycle.
   }

   ledger=await read();
  }
 }
 if(ledger.entries.some(e=>e.day===dayOf(now)))return gradePOTDs(ledger.entries,data,now);
 if(!publish)return gradePOTDs(ledger.entries,data,now);
 const chosen=choosePOTD(data,now,market);
 if(!chosen)return gradePOTDs(ledger.entries,data,now);
 const entries=[...ledger.entries,chosen];
 try{
  if(ledger.entries.length&&!ledger.etag)throw Error('POTD ledger ETag unavailable');
  await put(path,JSON.stringify(entries),{access:'private',addRandomSuffix:false,contentType:'application/json',cacheControlMaxAge:60,...(ledger.etag?{allowOverwrite:true,ifMatch:ledger.etag}:{allowOverwrite:false})});
  return gradePOTDs(entries,data,now);
 }catch(err){
  // Concurrent readers can designate only one pick for a day.
  ledger=await read();if(ledger.entries.some(e=>e.day===chosen.day))return gradePOTDs(ledger.entries,data,now);throw err;
 }
}
