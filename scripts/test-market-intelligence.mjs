import test from 'node:test';import assert from 'node:assert/strict';
import {normalizeSharp,sharpRequest,matchQuotes,activePicks,allowedSlot,slotPath,visibleQuotes,priorSlotTimes,privateComparisons} from '../lib/market-intelligence.js';
const now=Date.parse('2026-12-15T19:00:00Z');
const row={sportsbook:'draftkings',league:'nfl',event_id:'e1',home_team:'BUF Bills',away_team:'CHI Bears',home:{name:'Buffalo Bills'},away:{name:'Chicago Bears'},market_type:'point_spread',selection:'BUF Bills',selection_type:'home',line:-3,odds_american:-110,is_live:false,is_main_line:true,event_start_time:'2026-12-15T22:00:00Z',timestamp:'2026-12-15T18:59:00Z'};
const pick={id:'p',sport:'NFL',market:'spreads',team:'Buffalo Bills',opponent:'Chicago Bears',line:-2.5,startTime:row.event_start_time,status:'pending'};
test('documented rows, canonical side and price',()=>{const [q]=normalizeSharp([row],now);assert.equal(q.team,'Buffalo Bills');assert.equal(q.price,-110);assert.equal(q.bookmaker,'draftkings');assert.equal(matchQuotes([pick],[q])[0].pickId,'p')});
test('reject live, suspended, alternate, stale and unsupported market',()=>{for(const x of [{is_live:true},{is_active:false},{is_main_line:false},{is_alternate_line:true},{timestamp:'2026-12-15T16:00:00Z'},{event_start_time:'2026-12-14T00:00:00Z'},{odds_american:null},{sportsbook:'pinnacle'},{market_type:'unknown'}])assert.equal(normalizeSharp([{...row,...x}],now).length,0)});
test('both books, cursor, and no key in URL',()=>{const u=sharpRequest('NBA,NFL','draftkings,fanduel',200,'next');assert.equal(u.searchParams.get('league'),'nba,nfl');assert.equal(u.searchParams.get('cursor'),'next');assert.equal(u.searchParams.get('is_main_line'),'true');assert.throws(()=>sharpRequest('NBA','pinnacle'));assert.equal(u.searchParams.has('api_key'),false)});
test('no cross-event, cross-market, wrong direction, or conflicting main quote',()=>{const [q]=normalizeSharp([row],now);for(const p of [{...pick,sport:'NBA'},{...pick,opponent:'Detroit Lions'},{...pick,startTime:'2026-12-16T22:00:00Z'},{...pick,market:'totals'}])assert.equal(matchQuotes([p],[q]).length,0);assert.equal(matchQuotes([pick],[q,{...q,price:-105}]).length,0)});
test('slot budget and deterministic private archive',()=>{const day=Date.parse('2026-12-15T00:00:00Z');assert.equal(Array.from({length:48},(_,i)=>day+i*1800000).filter(allowedSlot).length,24);assert.equal(slotPath(day),slotPath(day+60000));assert.notEqual(slotPath(day),slotPath(day+1800000))});
test('current display excludes started, stale and non-Sharp quotes',()=>{const quotes=matchQuotes([pick],normalizeSharp([row],now));assert.equal(visibleQuotes({status:'available',fetchedAt:new Date(now).toISOString(),quotes},now).length,1);assert.equal(visibleQuotes({status:'available',fetchedAt:new Date(now-7200000).toISOString(),quotes},now).length,0);assert.equal(activePicks({pendingPicks:[pick],history:[{id:'p'}]},now).length,0)});

test('prior lookups bounded and honor allowed slots',()=>{const at=Date.parse('2026-12-15T17:05Z'),slots=priorSlotTimes(at);assert.equal(slots.length,3);assert(slots.every(x=>x<at&&allowedSlot(x)));assert.equal(new Date(slots[0]).getUTCHours(),11)});
test('private linked history, signed point movement and missing original price',()=>{
 const oldAt=now-1800000,oldQ={...row,timestamp:new Date(oldAt-1000).toISOString(),line:-2.5};
 const old={status:'available',provider:'SharpAPI',fetchedAt:new Date(oldAt).toISOString(),quotes:matchQuotes([pick],normalizeSharp([oldQ],oldAt))};
 const snap={status:'available',provider:'SharpAPI',fetchedAt:new Date(now).toISOString(),quotes:matchQuotes([pick],normalizeSharp([row],now))};
 const [x]=privateComparisons([pick],snap,[old]);assert.equal(x.earliestLinkedObservation.line,-2.5);assert.equal(x.lastObservedPregame.line,-3);assert.equal(x.pointAdvantageVsLatest,0.5);assert.equal(x.sameBookSameLineImpliedProbabilityChangePp,null);assert.equal(x.clv,null);assert.equal(x.verifiedClosingLine,null);
 snap.privateComparisons=[x];assert.equal(visibleQuotes(snap,now)[0].privateComparisons,undefined);
});
test('same book and same line are required for price comparison; no post-start history',()=>{
 const p={...pick,line:-3,quotedPrice:-110,quotedBookmaker:'DraftKings'},q={...row,odds_american:-120};
 const snap={status:'available',provider:'SharpAPI',fetchedAt:new Date(now).toISOString(),quotes:matchQuotes([p],normalizeSharp([q],now))};
 assert(privateComparisons([p],snap)[0].sameBookSameLineImpliedProbabilityChangePp>0);
 assert.equal(privateComparisons([{...p,quotedBookmaker:'FanDuel'}],snap)[0].sameBookSameLineImpliedProbabilityChangePp,null);
 assert.equal(privateComparisons([{...p,line:-2.5}],snap)[0].sameBookSameLineImpliedProbabilityChangePp,null);
 assert.equal(privateComparisons([p],{...snap,fetchedAt:row.event_start_time}).length,0);
});
test('totals comparison sign and private fields never leak to read-only feed',()=>{
 for(const side of ['over','under']){
 const p={...pick,market:'totals',direction:side,line:44.5},q={...row,market_type:'total_points',selection_type:side,line:45.5};
 const snap={status:'available',provider:'SharpAPI',fetchedAt:new Date(now).toISOString(),quotes:matchQuotes([p],normalizeSharp([q],now))};
 assert.equal(privateComparisons([p],snap)[0].pointAdvantageVsLatest,side==='over'?1:-1);
 snap.quotes[0].privateNote='never exposed';assert.equal(visibleQuotes(snap,now)[0].privateNote,undefined);
 }
});
