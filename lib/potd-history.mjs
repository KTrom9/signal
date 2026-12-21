// Signal's daily designation is fixed once recorded; grading remains in the published picks.
import './source-preferences.js';
import './handicapper-profiles.js';
import './sdna-ui.js';

const dayOf=now=>new Date(now).toLocaleDateString('en-CA',{timeZone:'America/Detroit'});
const pickRow=r=>Object.fromEntries(['id','sport','team','opponent','selection','market','direction','line','quotedPrice','reportedOdds','startTime','source','handicapper','host','sourceUrl'].map(k=>[k,r[k]]));
export function choosePOTD(data,now=Date.now()){
 const day=dayOf(now),dna=globalThis.SignalDNA;
 const getQuotes=r=>Array.isArray(r.publicationQuote?.quotes)?r.publicationQuote.quotes:[];
 const top=dna.rankPOTD(data,day,null,now,getQuotes)[0];
 const single=top?.row||dna.featured({...data,pendingPicks:(data.pendingPicks||[]).filter(r=>dayOf(r.startTime)===day)},day,null,now);
 if(!single?.id)return null;
 return {day,selectedAt:new Date(now).toISOString(),row:pickRow(single),items:(top?.items||[]).map(x=>({row:pickRow(x.row)})),opponents:top?.opponents||0};
}
export function gradePOTDs(entries,data,now=Date.now()){
 const settled=new Map((data.history||[]).map(r=>[r.id,r]));
 return entries.map(entry=>{
  const actual=settled.get(entry.row.id),result=String(actual?.result||'').toLowerCase();
  const outcome=['win','loss','push','void','cancelled','canceled'].includes(result)?result:Date.parse(entry.row.startTime)<=now?'awaiting':'upcoming';
  return {...entry,outcome};
 });
}
export async function readPOTDs({data,now=Date.now(),get,put,path}){
 const read=async()=>{const result=await get(path,{access:'private'});if(!result)return {entries:[],etag:null};if(result.statusCode!==200)throw Error('POTD ledger unavailable');const entries=await new Response(result.stream).json();if(!Array.isArray(entries))throw Error('Invalid POTD ledger');return {entries,etag:result.blob?.etag||result.etag};};
 let ledger=await read();
 if(ledger.entries.some(e=>e.day===dayOf(now)))return gradePOTDs(ledger.entries,data,now);
 const chosen=choosePOTD(data,now);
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
