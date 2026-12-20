// Verified sportsbook links: use free odds and one-leg endpoints only on owner request.
const sports={NFL:'football_nfl',NCAAF:'football_ncaaf',NBA:'basketball_nba',NCAAB:'basketball_ncaab',NHL:'hockey_nhl',MLB:'baseball_mlb'};
const books=new Set(['draftkings','fanduel']),markets=new Set(['h2h','spreads','totals']);
const norm=v=>String(v??'').toLowerCase().replace(/[^a-z0-9]/g,'');
const identity=(sport,name)=>{const t=globalThis.SignalUIIcons?.team?.(sport,name);return t?'id:'+t.id:norm(name)};
const same=(s,a,b)=>!!a&&!!b&&identity(s,a)===identity(s,b);
const eqLine=(m,a,b)=>m==='h2h'?a==null&&b==null:Number.isFinite(a)&&a===b;
const strId=v=>typeof v==='string'&&v.length>0&&v.length<250?v:Number.isSafeInteger(v)?String(v):null;
export function selectOutcome(events,q){
 if(!Array.isArray(events))return null;
 const event=events.filter(e=>e&&!e.live&&e.sport_key===sports[q.sport]&&Math.abs(Date.parse(e.commence_time)-Date.parse(q.start))<=15*60000&&((same(q.sport,e.home_team,q.home)&&same(q.sport,e.away_team,q.away))||(same(q.sport,e.home_team,q.away)&&same(q.sport,e.away_team,q.home))));
 if(event.length!==1)return null;
 const e=event[0],found=[];
 for(const book of e.bookmakers||[])if(book.key===q.bookmaker)for(const m of book.markets||[])if(m.key===q.market&&!m.period&&!m.team)for(const o of m.outcomes||[]){
  if(o.description||!eqLine(q.market,o.point,q.line)||!(q.market==='totals'?norm(o.name)===norm(q.team):same(q.sport,o.name,q.team)))continue;
  const id=strId(o.outcome_id),native=strId(o.book_outcome_id),eventId=strId(e.id);
  if(id&&native&&eventId&&Number.isFinite(o.price)&&Math.abs(o.price)>=100)found.push({id,native,eventId,price:o.price,...(strId(o.book_market_id)?{national:strId(o.book_market_id)}:{})});
 }
 return found.length===1?found[0]:null;
}
// FanDuel state-board IDs have a different market prefix from its national 42.x link.
// The numeric selection suffix remains the same; never guess a national market ID.
function fdSelection(native){const x=/^(?:\d+\.\d+:)?(\d+)$/.exec(native||'');return x?.[1]||null}
export function nativeLink(q,match){
 if(q.bookmaker==='draftkings'&&/^[A-Za-z0-9_.#:-]{1,249}$/.test(match.native||'')){
  const u=new URL('https://sportsbook.draftkings.com/');u.searchParams.set('outcomes',match.native);return u.href;
 }
 if(q.bookmaker==='fanduel'&&/^42\.\d+$/.test(match.national||'')){
  const selection=fdSelection(match.native);if(!selection)return null;
  const u=new URL('https://sportsbook.fanduel.com/addToBetslip');u.searchParams.set('marketId',match.national);u.searchParams.set('selectionId',selection);return u.href;
 }
 return null;
}
export function verifiedLink(body,q,match){
 if(body?.book!==q.bookmaker||body.legs?.length!==1)return null;
 const leg=body.legs[0];
 if(strId(leg.outcome_id)!==match.id||strId(leg.event_id)!==match.eventId||strId(leg.book_outcome_id)!==match.native||leg.market_key!==q.market||leg.period||leg.description||!eqLine(q.market,leg.point,q.line)||!(q.market==='totals'?norm(leg.name)===norm(q.team):same(q.sport,leg.name,q.team)))return null;
 try{
  const u=new URL(body.bet_link);
  if(u.protocol!=='https:'||u.username||u.password||u.port||u.hash)return null;
  if(q.bookmaker==='draftkings'){
   if(u.hostname!=='sportsbook.draftkings.com'||u.searchParams.getAll('outcomes').length!==1||u.searchParams.get('outcomes')!==match.native)return null;
  }else{
   if(u.hostname!=='sportsbook.fanduel.com'||u.pathname!=='/addToBetslip')return null;
   const ids=[...u.searchParams].filter(([k])=>/^marketId(?:\[0\])?$/.test(k)),sels=[...u.searchParams].filter(([k])=>/^selectionId(?:\[0\])?$/.test(k));
   if(ids.length!==1||sels.length!==1||[...u.searchParams].some(([k])=>/^(marketId|selectionId)/.test(k)&&!(/^(marketId|selectionId)(?:\[0\])?$/.test(k))))return null;
   const mk=ids[0][1],sel=sels[0][1];
   if(!/^42\.\d+$/.test(mk)||mk!==strId(leg.book_market_id)||(match.national&&mk!==match.national)||fdSelection(match.native)!==sel)return null;
  }
  return u.href;
 }catch{return null}
}
// Resolve only an exact, still-upcoming tile from the trusted SharpAPI snapshot.
export function marketTileQuote(rows,b,now=Date.now()){
 if(!b||typeof b.eventId!=='string'||!b.eventId||b.eventId.length>200||!sports[b.sport]||!books.has(b.book)||!markets.has(b.market)||typeof b.team!=='string'||!b.team||b.team.length>200||typeof b.start!=='string'||!(Date.parse(b.start)>now)||(b.market==='h2h'?b.line!==null:!Number.isFinite(b.line)))return null;
 const found=rows.filter(q=>q.provider==='SharpAPI'&&q.eventId===b.eventId&&q.sport===b.sport&&q.bookmaker===b.book&&q.market===b.market&&q.team===b.team&&q.line===b.line&&q.start===b.start&&Date.parse(q.start)>now&&!q.frozen&&q.home&&q.away);
 const unique=new Map(found.map(q=>[JSON.stringify([q.home,q.away]),q]));
 if(unique.size!==1)return null;
 const q=unique.values().next().value;
 return {sport:q.sport,home:q.home,away:q.away,start:q.start,bookmaker:q.bookmaker,market:q.market,team:q.team,line:q.line};
}
export function createResolver({fetcher=fetch,clock=Date.now,key=()=>process.env.PROPLINE_API_KEY}={}){
 const cache=new Map(),pending=new Map();
 async function request(path,params){
  const apiKey=key();if(!apiKey)throw Error('PropLine is not configured');
  const u=new URL('https://api.prop-line.com/v1/'+path);u.search=new URLSearchParams(params);
  const r=await fetcher(u,{headers:{'X-API-Key':apiKey,Accept:'application/json','Accept-Encoding':'gzip'},signal:AbortSignal.timeout(10000),redirect:'error'});
  if(!r.ok)throw Error(r.status===429?'PropLine request limit reached':'PropLine unavailable');
  return r.json();
 }
 return async function resolve(q){
  const now=clock(),start=Date.parse(q?.start);
  if(!q||!sports[q.sport]||!books.has(q.bookmaker)||!markets.has(q.market)||!Number.isFinite(start)||start<=now||q.stale)throw Error('No current exact-line quote');
  const k=JSON.stringify([q.sport,[identity(q.sport,q.home),identity(q.sport,q.away)].sort(),q.start,q.bookmaker,q.market,identity(q.sport,q.team),q.line]);
  for(const [id,v] of cache)if(v.expiresAt<=now)cache.delete(id);
  if(cache.has(k))return cache.get(k);
  if(pending.has(k))return pending.get(k);
  const work=(async()=>{
   const odds=await request('sports/'+sports[q.sport]+'/odds',{markets:q.market,bookmakers:q.bookmaker,includeBookIds:'true',oddsFormat:'american'});
   const match=selectOutcome(odds,q);
   if(!match)throw Error('No exact sportsbook selection found');
   let url=nativeLink(q,match);
   if(!url){const slip=await request('bet-links/parlay',{outcome_ids:match.id});url=verifiedLink(slip,q,match);}
   // Recheck after network calls; never offer a link at or after start.
   const end=clock();if(!url||start<=end)throw Error('Verified bet-slip link unavailable');
   const result={url,price:match.price,expiresAt:Math.min(start,end+90000)};
   if(cache.size>=100)cache.delete(cache.keys().next().value);cache.set(k,result);return result;
  })();
  pending.set(k,work);try{return await work}finally{pending.delete(k)}
 };
}
export const resolvePOTDLink=createResolver();

