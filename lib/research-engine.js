import {createHash} from 'node:crypto';
import './research-registry.js';
export const registry=globalThis.SignalResearchRegistry;
export const stages=['candidate','validation','hold','qa','active'];
const channelOrder=['publisher-transcript','explicit-rss','written','newsletter','public-caption','audio'];
const day=86400000;
const sha=s=>createHash('sha256').update(s).digest('hex');
const str=(v,n=250)=>typeof v==='string'?v.trim().slice(0,n):'';
const timestamp=v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?Date.parse(v):NaN;
const number=v=>typeof v==='number'&&Number.isFinite(v);
const idPattern=/^[a-z0-9:_-]{1,120}$/i;
const required=['identity','freeAccess','publicLosses','pregameEvidence','commercialIndependent'];
export function eligible(source){
 return !!source&&['qa','active'].includes(source.stage)&&source.commercial==='clear'&&source.qaApproved===true&&required.every(k=>source.qualification?.[k]===true)&&Array.isArray(source.approvedOrigins)&&source.approvedOrigins.length>0;
}
export function safeSourceUrl(value,source){
 try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&source.approvedOrigins.includes(u.origin)?u.href:null}catch{return null}
}
export function newQueue(){return {version:1,items:[],documents:[],reviews:[]}}
export function validateQueue(q){return q?.version===1&&Array.isArray(q.items)&&q.items.length<=2000&&Array.isArray(q.documents)&&q.documents.length<=2000&&Array.isArray(q.reviews)&&q.reviews.length<=2000}
export function applyObservation(q,input,now=Date.now(),sources=registry){
 if(!validateQueue(q))throw Error('invalid_queue');
 const source=sources.find(s=>s.id===input?.personId);if(!eligible(source))throw Error('source_not_qualified');
 const url=safeSourceUrl(input.url,source);if(!url)throw Error('source_url_not_approved');
 const type=str(input.channel,40);if(!channelOrder.includes(type))throw Error('unsupported_channel');
 const published=timestamp(input.publishedAt),captured=timestamp(input.capturedAt);
 if(!Number.isFinite(published)||!Number.isFinite(captured)||published>captured||captured>now+60000||now-captured>day||now-published>90*day)throw Error('invalid_evidence_time');
 if(input.access!=='public-free'||input.promotional!==false||input.attributionVerified!==true)throw Error('unqualified_evidence');
 const documentId=str(input.documentId,180),excerpt=str(input.excerpt,1000);
 if(!documentId||!excerpt)throw Error('missing_document_evidence');
 const documentKey=sha(source.id+'|'+url+'|'+documentId+'|'+published+'|'+sha(excerpt));
 if(q.documents.some(d=>d.key===documentKey))return {queue:q,status:'duplicate_document'};
 if(!Array.isArray(input.selections)||input.selections.length>30)throw Error('invalid_selections');
 const next=structuredClone(q);let accepted=0,duplicates=0,rejected=0;
 for(const x of input.selections){
  const eventId=str(x.eventId,120),sport=str(x.sport,20).toUpperCase(),market=str(x.market,60).toLowerCase(),selectionKey=str(x.selectionKey,120).toLowerCase(),label=str(x.selection,180),evidence=str(x.evidence,500),start=timestamp(x.startTime);
  const isPick=['reported_wager','official_pick'].includes(x.kind);
  if(!isPick||x.explicit!==true||x.eventVerified!==true||!idPattern.test(eventId)||!idPattern.test(selectionKey)||!['NFL','NCAAF','NBA','NCAAB','NHL','MLB'].includes(sport)||!['spread','total','moneyline','team total','first-half spread','first-half total','player prop'].includes(market)||!label||!evidence||!excerpt.includes(evidence)||!Number.isFinite(start)||published>=start){rejected++;continue}
  const line=x.line??null,odds=x.odds??null,units=x.units??null;
  if((market!=='moneyline'&&!number(line))||(line!==null&&!number(line))||(odds!==null&&(!number(odds)||!Number.isInteger(odds)||Math.abs(odds)<100))||(units!==null&&(!number(units)||units<=0||units>100))){rejected++;continue}
  const key=sha(JSON.stringify([source.id,eventId,sport,market,selectionKey,line]));
  const evidenceRow={url,documentId,publishedAt:new Date(published).toISOString(),capturedAt:new Date(captured).toISOString(),channel:type,excerpt:evidence};
  const old=next.items.find(i=>i.key===key);
  if(old){if(!old.evidence.some(e=>e.url===url&&e.documentId===documentId)&&old.evidence.length<12)old.evidence.push(evidenceRow);duplicates++;continue}
  next.items.push({key,personId:source.id,eventId,sport,market,selectionKey,selection:label,line,reportedOdds:odds,reportedUnits:units,startTime:new Date(start).toISOString(),publishedAt:new Date(published).toISOString(),reason:str(x.reason,500)||null,kind:x.kind,mode:captured<start?'pregame':'backfill',status:'qa_pending',evidence:[evidenceRow]});accepted++;
 }
 next.documents.push({key:documentKey,personId:source.id,url,documentId,publishedAt:new Date(published).toISOString(),capturedAt:new Date(captured).toISOString(),channel:type,accepted,duplicates,rejected});
 if(!validateQueue(next))throw Error('queue_capacity_reached');
 return {queue:next,status:'queued',accepted,duplicates,rejected};
}
export function reviewItem(q,{key,decision,reason},now=Date.now()){
 if(!validateQueue(q)||!['pass','fail'].includes(decision)||!str(reason,500))throw Error('invalid_review');
 const next=structuredClone(q),item=next.items.find(i=>i.key===key);
 if(!item||item.status!=='qa_pending')throw Error('item_not_pending');
 item.status=decision==='pass'?'qa_verified':'qa_rejected';
 next.reviews.push({key,personId:item.personId,decision,reason:str(reason,500),reviewedAt:new Date(now).toISOString()});
 if(!validateQueue(next))throw Error('queue_capacity_reached');
 return next;
}
export function qualificationStatus(q,source,now=Date.now()){
 const items=q.items.filter(i=>i.personId===source.id),docs=q.documents.filter(d=>d.personId===source.id);
 const days=new Set(docs.map(d=>d.capturedAt.slice(0,10))).size,first=docs.length?Math.min(...docs.map(d=>timestamp(d.capturedAt))):now;
 const verified=items.filter(i=>i.status==='qa_verified').length,pending=items.filter(i=>i.status==='qa_pending').length,failed=items.filter(i=>i.status==='qa_rejected').length;
 const ready=eligible(source)&&now-first>=7*day&&days>=7&&verified>=5&&pending===0&&failed===0;
 return {personId:source.id,stage:source.stage,days,verified,pending,failed,ready,ownerApproved:source.ownerApproved===true,publishAllowed:ready&&source.stage==='active'&&source.ownerApproved===true};
}
export function prioritize(rows,now=Date.now()){
 return [...rows].sort((a,b)=>{const fresh=x=>timestamp(x.publishedAt)>=now-2*day?0:1;return fresh(a)-fresh(b)||channelOrder.indexOf(a.channel)-channelOrder.indexOf(b.channel)||timestamp(b.publishedAt)-timestamp(a.publishedAt)});
}
