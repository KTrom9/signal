import {readPages} from '../api/intelligence.js';
import './ui-icons.js';
// Current, verified SharpAPI quotes; no public historical-price feed.
export const LEAGUES=Object.freeze(['NFL','NCAAF','NBA','NCAAB','NHL','MLB']);
export const BOOKS=Object.freeze(['draftkings','fanduel']);
const markets={moneyline:'h2h',point_spread:'spreads',puck_line:'spreads',run_line:'spreads',total_points:'totals',total_goals:'totals',total_runs:'totals'};
const norm=s=>String(s??'').toLowerCase().replace(/[^a-z0-9]/g,'');
const stamp=x=>Date.parse(x??'');
const teamId=(league,name)=>{
 const t=globalThis.SignalUIIcons.team(league,name);
 if(t)return 'id:'+t.id;
 // Provider sometimes prefixes a nickname with its official league abbreviation.
 const parts=String(name??'').trim().split(/\s+/),a=globalThis.SignalUIIcons.team(league,parts[0]),b=globalThis.SignalUIIcons.team(league,parts.slice(1).join(' '));
 return a&&b&&a.id===b.id?'id:'+a.id:'name:'+norm(name);
};
// Trust the provider's requested pregame/main-market scope when optional flags
// are omitted. Only reject explicit incompatible scope or unusable quote data.
const flag=v=>v===true||v===1||String(v).trim().toLowerCase()==='true'||v==='1'?true:v===false||v===0||String(v).trim().toLowerCase()==='false'||v==='0'?false:null;
const numeric=v=>typeof v==='number'?v:typeof v==='string'&&v.trim()!==''?Number(v):NaN;
const dateValue=v=>{
 if(v==null||v==='')return NaN;
 if(typeof v==='number'||/^\d{10,13}$/.test(String(v))){const n=Number(v);return n<1e12?n*1000:n;}
 // Some feeds serialize UTC offsets as +00 instead of +00:00 and use a space separator.
 const value=String(v).trim().replace(/(T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)[+-]\d{2}$/,(m)=>m+':00');
 return stamp(value);
};
const textName=v=>typeof v==='string'?v.trim():typeof v?.name==='string'?v.name.trim():'';
const marketKey=v=>String(v??'').trim().toLowerCase().replace(/[ -]+/g,'_');
const marketAliases={...markets,h2h:'h2h',money_line:'h2h',spread:'spreads',spreads:'spreads',point_spreads:'spreads',total:'totals',totals:'totals'};
const eventStart=r=>[r.event_start_time,r.eventStartTime,r.start_time,r.startTime,r.start,r.commence_time,r.commenceTime,r.event?.start_time,r.event?.event_start_time,r.event?.startTime,r.event?.commence_time,r.event?.start].map(dateValue).find(Number.isFinite);
const eventIdentity=(sport,id,home,away)=>JSON.stringify([sport,id,teamId(sport,home),teamId(sport,away)]);
const rowIdentity=r=>eventIdentity(String(r.league??'').trim().toUpperCase(),String(r.event_id??r.eventId??'').trim(),textName(r.home)||textName(r.home_team),textName(r.away)||textName(r.away_team));
export function normalizeSharp(rows,now=Date.now(),includeInactive=false,diagnostics=null,knownEvents=[],recovery=null){
 if(!Array.isArray(rows))throw Error('Unexpected SharpAPI response');
 const reject=reason=>{if(diagnostics)diagnostics[reason]=(diagnostics[reason]||0)+1;return [];};
 const starts=new Map(),known=new Map();
 const remember=(map,key,at)=>{if(!Number.isFinite(at))return;if(!map.has(key))map.set(key,at);else if(map.get(key)!==at)map.set(key,null);};
 for(const r of rows)if(r&&typeof r==='object'&&!Array.isArray(r))remember(starts,rowIdentity(r),eventStart(r));
 for(const q of knownEvents)if(q?.eventId&&q.sport&&q.home&&q.away)remember(known,eventIdentity(q.sport,q.eventId,q.home,q.away),dateValue(q.start));
 return rows.flatMap(r=>{
  if(!r||typeof r!=='object'||Array.isArray(r))return reject('invalid_row');
  const bookmaker=norm(textName(r.sportsbook)||textName(r.bookmaker)),sport=String(r.league??'').trim().toUpperCase(),market=marketAliases[marketKey(r.market_type??r.market)],eventId=String(r.event_id??r.eventId??'').trim();
  const providedStart=eventStart(r),identity=rowIdentity(r),startAt=providedStart??(starts.has(identity)?starts.get(identity):known.get(identity)),sourceTime=[r.price_updated_at,r.timestamp,r.updated_at,r.updated].map(dateValue).find(Number.isFinite),updatedAt=sourceTime??now;
  const home=textName(r.home)||textName(r.home_team),away=textName(r.away)||textName(r.away_team);
  const selection=textName(r.selection)||textName(r.team),side=String(r.selection_type??r.side??'').trim().toLowerCase(),direction=['over','under'].includes(side)?side:selection.toLowerCase()||side;
  const team=market==='totals'?(/^(over|under)(?:\s|$)/.exec(direction)?.[1]||null):side==='home'?home:side==='away'?away:home&&selection&&([norm(textName(r.home_team)),norm(home)].includes(norm(selection))||teamId(sport,selection)===teamId(sport,home))?home:away&&selection&&([norm(textName(r.away_team)),norm(away)].includes(norm(selection))||teamId(sport,selection)===teamId(sport,away))?away:null;
  const inactive=flag(r.is_active)===false,price=numeric(r.odds_american??r.american_odds??r.price),line=numeric(r.line??r.point);
  if(!BOOKS.includes(bookmaker)||!LEAGUES.includes(sport)||!market)return reject('unsupported_scope');
  if(flag(r.is_live)===true||flag(r.is_main_line)===false||flag(r.is_alternate_line)===true||flag(r.is_player_prop)===true)return reject('outside_pregame_main_market');
  if(!eventId||!home||!away||!team||norm(home)===norm(away))return reject('missing_event_or_side');
  if(!Number.isFinite(startAt)){
   if(recovery&&!recovery.unresolvedSample)recovery.unresolvedSample={keys:Object.keys(r).slice(0,60),eventKeys:r.event&&typeof r.event==='object'?Object.keys(r.event).slice(0,30):[],timeFields:Object.fromEntries(Object.entries(r).filter(([k,v])=>/start|commence|kickoff|event_date/i.test(k)&&(v==null||typeof v==='string'||typeof v==='number')).slice(0,12).map(([k,v])=>[k,typeof v==='string'?v.slice(0,80):v]))};
   return reject('missing_or_invalid_event_time');
  }
  if(startAt<=now)return reject('started_event');
  if(updatedAt>now)return reject('future_provider_timestamp');
  if(inactive&&!includeInactive)return reject('inactive_market');
  if(!inactive&&(!Number.isFinite(price)||Math.abs(price)<100))return reject('invalid_american_price');
  if(!inactive&&market!=='h2h'&&!Number.isFinite(line))return reject('missing_market_line');
  if(providedStart==null&&recovery)recovery.recoveredEventTimes=(recovery.recoveredEventTimes||0)+1;
  return [{eventId,sport,home,away,start:new Date(startAt).toISOString(),market,team,line:market==='h2h'||!Number.isFinite(line)?null:line,price:Number.isFinite(price)?price:null,updated:new Date(updatedAt).toISOString(),...(sourceTime==null?{updatedSource:'observed'}:{}),bookmaker,provider:'SharpAPI',delaySeconds:60,...(inactive?{inactive:true}:{})}];
 });
}
export function sharpRequest(leagues,books=BOOKS.join(','),limit=200,cursor=null,date=null){
 const ls=String(leagues).toUpperCase().split(','),bs=String(books).split(',');
 if(!ls.length||ls.some(l=>!LEAGUES.includes(l))||bs.some(b=>!BOOKS.includes(b))||!Number.isInteger(limit)||limit<1||limit>200)throw Error('Invalid request');
 const u=new URL('https://api.sharpapi.io/api/v1/odds');
 u.search=new URLSearchParams({league:ls.map(l=>l.toLowerCase()).join(','),sportsbook:bs.join(','),market:'main',is_live:'false',is_main_line:'true',limit:String(limit)});
 if(cursor)u.searchParams.set('cursor',cursor);
 if(date)u.searchParams.set('date',date);
 return u;
}
export function marketCollectionDates(now=Date.now()){return [0,1,2].map(days=>new Date(now+days*86400000).toISOString().slice(0,10));}
export function marketFor(p){const m=String(p.market||'').toLowerCase();return ['spread','spreads','puck line','run line'].includes(m)?'spreads':['total','totals'].includes(m)?'totals':['moneyline','h2h'].includes(m)?'h2h':null;}
export function activePicks(data,now=Date.now()){
 const settled=new Set((data.history||[]).map(p=>p.id));return (data.pendingPicks||[]).filter(p=>p.id&&!settled.has(p.id)&&!p.result&&!/settled|void|cancelled|canceled|win|loss|push/i.test(p.status||'')&&LEAGUES.includes(p.sport)&&marketFor(p)&&p.team&&p.opponent&&stamp(p.startTime)>now&&stamp(p.startTime)<now+8*86400000);
}
// The published view is the source of truth. The collector must fail closed if it cannot
// read it; bundled snapshots must never spend credits on stale or withdrawn selections.
export async function readActivePublishedPicks({url,key,fetcher=fetch},now=Date.now()){
 if(!url||!key)throw Error('published_database_unavailable');
 const rows=await readPages('signal_published_picks',{select:'*',result:'eq.pending',order:'id.asc'},{url,key,fetcher});
 return activePicks({pendingPicks:rows.filter(r=>r.result==='pending').map(r=>({...r,result:undefined,status:'pending'}))},now);
}
export function pickMatches(p,q){
 const market=marketFor(p),both=[teamId(p.sport,q.home),teamId(p.sport,q.away)],pt=teamId(p.sport,p.team),po=teamId(p.sport,p.opponent);
 if(q.sport!==p.sport||market!==q.market||pt===po||!both.includes(pt)||!both.includes(po)||!Number.isFinite(stamp(p.startTime))||Math.abs(stamp(p.startTime)-stamp(q.start))>15*60000)return false;
 return market==='totals'?norm(p.direction)===q.team:teamId(p.sport,q.team)===pt;
}
export function matchQuotes(picks,quotes){
 return picks.flatMap(p=>BOOKS.flatMap(bookmaker=>{
  const matched=quotes.filter(q=>pickMatches(p,q));
  if(new Set(matched.map(q=>q.eventId)).size!==1)return [];
  const found=matched.filter(q=>q.bookmaker===bookmaker);
  const ids=new Set(found.map(q=>q.eventId+'|'+q.line+'|'+q.price));
  if(ids.size!==1)return [];
  const q=found.sort((a,b)=>stamp(b.updated)-stamp(a.updated))[0];
  return [{pickId:p.id,bookmaker,market:q.market,team:q.team,home:q.home,away:q.away,sport:q.sport,start:q.start,eventId:q.eventId,line:q.line,price:q.price,updated:q.updated,...(q.updatedSource?{updatedSource:q.updatedSource}:{}),observedAt:q.observedAt,provider:'SharpAPI',delaySeconds:60}];
 }));
}
export function intervalMinutes(hour){if(!Number.isInteger(hour)||hour<0||hour>23)throw Error('Invalid hour');return hour>=17||hour<=3?15:60;}
export const SLOT_MS=3600000;
const HALF_SLOT_MS=SLOT_MS/2,QUARTER_SLOT_MS=SLOT_MS/4;
// Peak half-hours use separate snapshot names; keep original archive namespace.
export function allowedSlot(now){if(!Number.isFinite(now))return false;const d=new Date(now);return d.getUTCMinutes()<15||intervalMinutes(d.getUTCHours())===15;}
export const slotPath=now=>'odds/sharp/v1/'+String(Math.floor(now/SLOT_MS)*2)+'.json';
export const MARKET_PREFIX='odds/sharp/market-v2/';
export const marketSlotPath=now=>{const d=new Date(now),minute=intervalMinutes(d.getUTCHours())===15?Math.floor(d.getUTCMinutes()/15)*15:0;return MARKET_PREFIX+String(Math.floor(now/SLOT_MS))+(minute?'-'+minute:'')+'.json';};
export const MARKET_RETENTION_MS=6*SLOT_MS;
export const FRESH_MS=3600000;
export const LOOKBACK_HOURS=6;
// The old immutable snapshots remain intact. Search a bounded number of hourly slots.
export async function readLatestSnapshot(read,now=Date.now(),pathFor=slotPath){
 const step=pathFor===marketSlotPath?QUARTER_SLOT_MS:SLOT_MS;
 for(let i=0;i<=LOOKBACK_HOURS*SLOT_MS/step;i++){
  const at=Math.floor(now/step)*step-i*step;
  if(pathFor===marketSlotPath&&!allowedSlot(at))continue;
  try{
   const s=await read(pathFor(at));
   if(s?.status==='available'&&s.provider==='SharpAPI'&&Array.isArray(s.quotes)&&Number.isFinite(stamp(s.fetchedAt))&&stamp(s.fetchedAt)<=now)return s;
  }catch{ /* A failed/missing slot must not conceal the preceding snapshot. */ }
 }
 return null;
}
export function snapshotAvailability(s,now=Date.now()){
 if(!s)return 'unavailable';
 const age=now-stamp(s.fetchedAt);
 if(!Number.isFinite(age)||age<0)return 'unavailable';
 return age>FRESH_MS?'stale':'fresh';
}
export function visibleQuotes(snapshot,now=Date.now()){
 return visibleSnapshotQuotes(snapshot,snapshot?.quotes,now).map(q=>({...q,pickId:q.pickId}));
}
// Event quotes have no pick ID. Deduplicate by the sportsbook's actual main-market side.
const quoteKey=q=>JSON.stringify([q.sport,q.eventId,q.bookmaker,q.market,teamId(q.sport,q.team)]);
export function mainEventQuotes(rows){
 const groups=new Map();
 for(const q of rows){
  const key=quoteKey(q);
  if(!groups.has(key))groups.set(key,[]);
  groups.get(key).push(q);
 }
 return [...groups.values()].flatMap(group=>{
  const latest=Math.max(...group.map(q=>stamp(q.updated))), candidates=group.filter(q=>stamp(q.updated)===latest);
  return new Set(candidates.map(q=>JSON.stringify([q.start,q.home,q.away,q.line,q.price]))).size===1?[candidates[0]]:[];
 });
}
// Carry only from the most recent successful snapshot: explicit withdrawals
// and newer prices cannot be resurrected from earlier snapshots.
export function marketSnapshot({rows,pages,partial=false,picks=[],picksAvailable=true,previous=null,now=Date.now()}){
 const observedAt=new Date(now).toISOString(),rejectionReasons={},recovery={};
 const received=normalizeSharp(rows,now,true,rejectionReasons,[...(previous?.eventQuotes||[]),...(previous?.marketHistory||[])],recovery),normalized=received.filter(q=>!q.inactive),current=mainEventQuotes(received);
 const touched=new Set(current.map(quoteKey));
 const conflicts=new Set(received.map(quoteKey)).size-touched.size;
 if(conflicts)rejectionReasons.conflicting_quote_groups=conflicts;
 const observed=current.filter(q=>!q.inactive).map(q=>({...q,observedAt}));
 const carry=visibleEventQuotes(previous,now).filter(q=>!touched.has(quoteKey(q)));
 const eventQuotes=[...observed,...carry];
 const quotes=matchQuotes(picks,eventQuotes);
 return {status:'available',provider:'SharpAPI',fetchedAt:observedAt,lastSuccessfulAt:observed.length?observedAt:previous?.lastSuccessfulAt??previous?.eventQuotes?.map(q=>q.observedAt).filter(Boolean).sort().at(-1)??null,collectionStatus:observed.length?'updated':'no_new_observations',delaySeconds:60,partial:partial||!picksAvailable,diagnostics:{pages,providerRows:rows.length,validatedRows:normalized.length,rejectionReasons,recoveredEventTimes:recovery.recoveredEventTimes||0,freshQuotes:observed.length,withdrawnQuotes:current.filter(q=>q.inactive).length,marketQuotes:eventQuotes.length,carriedQuotes:carry.length,marketEvents:new Set(eventQuotes.map(q=>q.sport+'|'+q.eventId)).size,matchedQuotes:quotes.length,eligiblePicks:picks.length,picksAvailable},quotes,eventQuotes,...(recovery.unresolvedSample?{unresolvedEventTimeSample:recovery.unresolvedSample}:{})};
}
function visibleSnapshotQuotes(snapshot,rows,now){
 const fetched=stamp(snapshot?.fetchedAt),age=now-fetched;
 if(snapshot?.status!=='available'||!Number.isFinite(age)||age<0)return [];
 return (rows||[]).filter(q=>BOOKS.includes(q.bookmaker)&&LEAGUES.includes(q.sport)&&q.provider==='SharpAPI'&&stamp(q.start)>now&&stamp(q.updated)<=now&&Number.isFinite(q.price)&&Math.abs(q.price)>=100&&['h2h','spreads','totals'].includes(q.market)&&(q.market==='h2h'||Number.isFinite(q.line))).map(q=>{
  const observedAt=q.observedAt||snapshot.fetchedAt;
  return {pickId:q.pickId,eventId:q.eventId,bookmaker:q.bookmaker,market:q.market,team:q.team,home:q.home,away:q.away,sport:q.sport,start:q.start,line:q.line,price:q.price,updated:q.updated,...(q.updatedSource?{updatedSource:q.updatedSource}:{}),observedAt,provider:q.provider,delaySeconds:q.delaySeconds,stale:age>FRESH_MS||now-stamp(observedAt)>FRESH_MS||stamp(observedAt)<fetched};
 });
}
export function visibleEventQuotes(snapshot,now=Date.now()){
 return visibleSnapshotQuotes(snapshot,snapshot?.eventQuotes,now).map(({pickId,...q})=>q);
}
export function expiredMarketPaths(blobs,now=Date.now()){
 return blobs.map(b=>b.pathname).filter(p=>{
  if(typeof p!=='string')return false;
  const current=/^odds\/sharp\/market-v2\/(\d+)(?:-(15|30|45))?\.json$/.exec(p);
  const legacy=/^odds\/sharp\/v1\/(\d+)\.json$/.exec(p);
  const at=current?Number(current[1])*SLOT_MS+Number(current[2]||0)*60000:legacy?Number(legacy[1])*HALF_SLOT_MS:NaN;
  return Number.isFinite(at)&&at+MARKET_RETENTION_MS<=now;
 });
}

// Bounded continuity: the raw private snapshots remain the source of truth.
// Never call an observed price a verified opening or closing quote.
export function priorSlotTimes(now,max=3){
 const step=QUARTER_SLOT_MS,first=Math.floor(now/step)*step,slots=[];
 for(let i=1;i<=96&&slots.length<max;i++){
  const at=first-i*step;if(allowedSlot(at))slots.push(at);
 }
 return slots;
}
const american=p=>Number.isFinite(p)&&Math.abs(p)>=100;
const implied=p=>p<0?-p/(-p+100):100/(p+100);
const pointEdge=(market,side,original,current)=>{
 if(!Number.isFinite(original)||!Number.isFinite(current))return null;
 if(market==='spreads')return original-current;
 if(market==='totals')return side==='over'?current-original:side==='under'?original-current:null;
 return null;
};
function observation(q,fetchedAt){
 return {observedAt:fetchedAt,providerUpdatedAt:q.updated,line:q.line,price:q.price};
}
function isObservation(o,start,now){
 return !!o&&Number.isFinite(stamp(o.observedAt))&&stamp(o.observedAt)<start&&stamp(o.observedAt)<=now&&Number.isFinite(stamp(o.providerUpdatedAt))&&stamp(o.providerUpdatedAt)<=stamp(o.observedAt)&&american(o.price)&&(o.line===null||Number.isFinite(o.line));
}
export function privateComparisons(picks,snapshot,previous=[]){
 const now=stamp(snapshot.fetchedAt),byPick=new Map(picks.map(p=>[p.id,p]));
 if(!Number.isFinite(now))return [];
 return (snapshot.quotes||[]).flatMap(q=>{
  const p=byPick.get(q.pickId),start=stamp(q.start),current=observation(q,q.observedAt||snapshot.fetchedAt);
  if(!p||!pickMatches(p,q)||!BOOKS.includes(q.bookmaker)||q.provider!=='SharpAPI'||!isObservation(current,start,now))return [];
  const matches=x=>x.pickId===q.pickId&&x.bookmaker===q.bookmaker&&x.eventId===q.eventId&&x.market===q.market&&norm(x.team)===norm(q.team)&&stamp(x.start)===start;
  const prior=[];
  for(const old of previous){
   if(old?.status!=='available'||old.provider!=='SharpAPI'||stamp(old.fetchedAt)>=now)continue;
   for(const a of old.privateComparisons||[]){
    if(!matches(a))continue;
    for(const o of [a.earliestLinkedObservation,...(Array.isArray(a.observations)?a.observations:[]),a.lastObservedPregame])if(isObservation(o,start,now))prior.push(o);
   }
   for(const a of old.quotes||[]){
    if(matches(a)){const o=observation(a,a.observedAt||old.fetchedAt);if(isObservation(o,start,now))prior.push(o);}
   }
  }
  prior.sort((a,b)=>stamp(a.observedAt)-stamp(b.observedAt));
  const first=prior[0]||current,last=prior.at(-1)||null;
  const unique=[...new Map([...prior,current].map(o=>[o.observedAt,o])).values()];
  const observations=unique.length>48?[unique[0],...unique.slice(-47)]:unique;
  const originalLine=q.market==='h2h'?null:Number.isFinite(p.line)?p.line:null,originalPrice=american(p.quotedPrice)?p.quotedPrice:american(p.reportedOdds)?p.reportedOdds:null;
  const originalBook=typeof p.quotedBookmaker==='string'?p.quotedBookmaker:typeof p.bookmaker==='string'?p.bookmaker:null;
  const sameLine=q.market==='h2h'||(originalLine!==null&&q.line===originalLine);
  return [{pickId:p.id,eventId:q.eventId,bookmaker:q.bookmaker,market:q.market,team:q.team,start:q.start,
   originalPodcast:{line:originalLine,price:originalPrice,bookmaker:originalBook},
   earliestLinkedObservation:first,previousLinkedObservation:last,lastObservedPregame:current,observations,
   minutesBeforeStart:Math.round((start-now)/60000*10)/10,
   pointAdvantageVsLatest:pointEdge(q.market,q.team,originalLine,q.line),
   pointAdvantageVsPrevious:last?pointEdge(q.market,q.team,last.line,q.line):null,
   sameBookSameLineImpliedProbabilityChangePp:sameLine&&originalPrice!==null&&norm(originalBook)===norm(q.bookmaker)?(implied(q.price)-implied(originalPrice))*100:null,
   historyCoverage:'bounded_linked_observations_only',verifiedOpeningLine:null,verifiedClosingLine:null,clv:null,
   status:'observed_pregame_comparison_not_verified_closing'}];
 });
}

// Internal current-event history only; never expose private comparison or opening/closing fields.
export function visibleObservations(snapshot,now=Date.now()){
 const current=visibleQuotes(snapshot,now),valid=new Set(current.map(q=>q.pickId+'|'+q.eventId+'|'+q.bookmaker+'|'+q.market+'|'+q.team+'|'+q.start));
 return (snapshot?.privateComparisons||[]).filter(a=>valid.has(a.pickId+'|'+a.eventId+'|'+a.bookmaker+'|'+a.market+'|'+a.team+'|'+a.start)).map(a=>{
  const start=stamp(a.start),items=[a.earliestLinkedObservation,...(Array.isArray(a.observations)?a.observations:[]),a.previousLinkedObservation,a.lastObservedPregame].filter(o=>isObservation(o,start,now));
  if(now-stamp(snapshot.fetchedAt)>FRESH_MS)return null;
  const points=[...new Map(items.map(o=>[o.observedAt,{observedAt:o.observedAt,line:o.line,price:o.price}])).values()].sort((x,y)=>stamp(x.observedAt)-stamp(y.observedAt));
  return {pickId:a.pickId,eventId:a.eventId,bookmaker:a.bookmaker,market:a.market,team:a.team,start:a.start,points:points.length>48?[points[0],...points.slice(-47)]:points};
 }).filter(a=>a?.points.length);
}

// Internal only: use already stored snapshots, and do not invent observations for carried quotes.
export function internalEventObservations(snapshot,prior=[],now=Date.now()){
 const active=visibleEventQuotes(snapshot,now),groups=new Map(active.map(q=>[quoteKey(q),{eventId:q.eventId,bookmaker:q.bookmaker,market:q.market,team:q.team,start:q.start,points:[] }]));
 for(const source of [...prior,snapshot]){
  if(source?.provider!=='SharpAPI'||source.status!=='available'||stamp(source.fetchedAt)>now||stamp(source.fetchedAt)<now-MARKET_RETENTION_MS)continue;
  for(const q of visibleEventQuotes(source,now)){
   const item=groups.get(quoteKey(q)),at=q.observedAt;
   if(!item||stamp(item.start)!==stamp(q.start)||stamp(at)<now-MARKET_RETENTION_MS||!isObservation(observation(q,at),stamp(q.start),now))continue;
   item.points.push({observedAt:at,line:q.line,price:q.price});
  }
 }
 return [...groups.values()].filter(x=>x.points.length).map(x=>({...x,points:[...new Map(x.points.map(p=>[JSON.stringify(p),p])).values()].sort((a,b)=>stamp(a.observedAt)-stamp(b.observedAt))}));
}

// Keep a rolling, private, change-only history in the existing successful slot.
// No extra provider pulls, storage namespace or change to the collection cadence.
export const HISTORY_WINDOW_MS=48*SLOT_MS;
export const COMPLETED_HISTORY_MS=12*SLOT_MS;
const historyKey=q=>JSON.stringify([quoteKey(q),stamp(q.start)]);
const samePrice=(a,b)=>a?.line===b?.line&&a?.price===b?.price;
function pruneHistoryPoints(points,now){
 return points.filter(p=>stamp(p.observedAt)>=now-HISTORY_WINDOW_MS&&stamp(p.observedAt)<=now);
}
function appendHistoryPoint(points,point){
 const last=points.at(-1);
 if(last&&stamp(point.observedAt)<=stamp(last.observedAt))return;
 const continuous=last&&samePrice(last,point)&&stamp(point.observedAt)-stamp(last.observedAt)<=4500000;
 if(continuous){
  point.sameRun=true;
  // Keep the last two genuine samples for short ranges, plus a six-hour
  // anchor during long unchanged runs. Never synthesize a boundary quote.
  const middle=points.at(-2),anchor=points.at(-3);
  if(last.sameRun&&middle?.sameRun&&samePrice(anchor,middle)&&samePrice(middle,last)&&stamp(middle.observedAt)-stamp(anchor.observedAt)<6*SLOT_MS)points.splice(points.length-2,1);
 }
 points.push(point);
}
export function historyCompletionMatches(q,e){
 return q.sport===e.sport&&Math.abs(stamp(q.start)-stamp(e.start))<=15*60000&&
  teamId(q.sport,q.home)===teamId(e.sport,e.home)&&teamId(q.sport,q.away)===teamId(e.sport,e.away);
}
export function visibleMarketHistory(snapshot,now=Date.now()){
 return (snapshot?.marketHistory||[]).flatMap(r=>{
  if(Number.isFinite(r.completedAt)&&r.completedAt+COMPLETED_HISTORY_MS<=now)return [];
  const points=pruneHistoryPoints(r.points||[],now);
  if(!points.length)return [];
  return [{...r,points:points.map(p=>({...p}))}];
 });
}
export function advanceMarketHistory(snapshot,previous,seed=[],completed=[],now=Date.now()){
 const groups=new Map(),expiredEvents=new Set();
 for(const r of previous?.marketHistory||[]){
  if(Number.isFinite(r.completedAt)&&r.completedAt+COMPLETED_HISTORY_MS<=now){
   expiredEvents.add(r.sport+'|'+r.eventId);continue;
  }
  const points=pruneHistoryPoints(r.points||[],now).map(p=>({...p}));
  if(points.length)groups.set(historyKey(r),{...r,points});
 }
 const sources=Array.isArray(previous?.marketHistory)?[snapshot]:[...seed,previous,snapshot].filter(Boolean).sort((a,b)=>stamp(a.fetchedAt)-stamp(b.fetchedAt));
 for(const source of sources){
  const fetched=stamp(source.fetchedAt);
  if(source.status!=='available'||source.provider!=='SharpAPI'||!Number.isFinite(fetched)||fetched>now||fetched<now-HISTORY_WINDOW_MS)continue;
  for(const q of visibleEventQuotes(source,fetched)){
   const at=q.observedAt||source.fetchedAt,when=stamp(at);
   if(when<now-HISTORY_WINDOW_MS||!isObservation(observation(q,at),stamp(q.start),now))continue;
   const key=historyKey(q);
   if(!groups.has(key))groups.set(key,{sport:q.sport,eventId:q.eventId,home:q.home,away:q.away,start:q.start,market:q.market,team:q.team,bookmaker:q.bookmaker,updated:q.updated,points:[]});
   const record=groups.get(key);
   if(record.completedAt!=null)continue;
   appendHistoryPoint(record.points,{observedAt:at,line:q.line,price:q.price});
   if(record.points.at(-1)?.observedAt===at)record.updated=q.updated;
  }
 }
 for(const r of groups.values()){
  if(r.completedAt==null&&stamp(r.start)<=now){
   const matches=completed.filter(e=>historyCompletionMatches(r,e));
   // When the scoreboard has no reliable final timestamp, retain from the first confirmed final observation.
   if(matches.length===1)r.completedAt=now;
  }
 }
 return {records:[...groups.values()].filter(r=>r.points.length),expiredEvents:expiredEvents.size};
}

