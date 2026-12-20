import test from 'node:test';import assert from 'node:assert/strict';
import {normalizeSharp,sharpRequest,matchQuotes,activePicks,allowedSlot,slotPath,marketSlotPath,visibleQuotes,priorSlotTimes,privateComparisons,readActivePublishedPicks,visibleObservations,readLatestSnapshot,snapshotAvailability} from '../lib/market-intelligence.js';
const now=Date.parse('2026-12-15T19:00:00Z');
const row={sportsbook:'draftkings',league:'nfl',event_id:'e1',home_team:'BUF Bills',away_team:'CHI Bears',home:{name:'Buffalo Bills'},away:{name:'Chicago Bears'},market_type:'point_spread',selection:'BUF Bills',selection_type:'home',line:-3,odds_american:-110,is_live:false,is_main_line:true,event_start_time:'2026-12-15T22:00:00Z',timestamp:'2026-12-15T18:59:00Z'};
const pick={id:'p',sport:'NFL',market:'spreads',team:'Buffalo Bills',opponent:'Chicago Bears',line:-2.5,startTime:row.event_start_time,status:'pending'};
test('documented rows, canonical side and price',()=>{const [q]=normalizeSharp([row],now);assert.equal(q.team,'Buffalo Bills');assert.equal(q.price,-110);assert.equal(q.bookmaker,'draftkings');assert.equal(matchQuotes([pick],[q])[0].pickId,'p')});
test('reject live, suspended, alternate, future-timestamp and unsupported market',()=>{for(const x of [{is_live:true},{is_active:false},{is_main_line:false},{is_alternate_line:true},{timestamp:'2026-12-15T20:00:00Z'},{event_start_time:'2026-12-14T00:00:00Z'},{odds_american:null},{sportsbook:'pinnacle'},{market_type:'unknown'}])assert.equal(normalizeSharp([{...row,...x}],now).length,0)});
test('both books, cursor, and no key in URL',()=>{const u=sharpRequest('NBA,NFL','draftkings,fanduel',200,'next');assert.equal(u.searchParams.get('league'),'nba,nfl');assert.equal(u.searchParams.get('cursor'),'next');assert.equal(u.searchParams.get('is_main_line'),'true');assert.throws(()=>sharpRequest('NBA','pinnacle'));assert.equal(u.searchParams.has('api_key'),false)});
test('no cross-event, cross-market, wrong direction, or conflicting main quote',()=>{const [q]=normalizeSharp([row],now);for(const p of [{...pick,sport:'NBA'},{...pick,opponent:'Detroit Lions'},{...pick,startTime:'2026-12-16T22:00:00Z'},{...pick,market:'totals'}])assert.equal(matchQuotes([p],[q]).length,0);assert.equal(matchQuotes([pick],[q,{...q,price:-105}]).length,0)});
test('slot budget and deterministic private archive',()=>{const day=Date.parse('2026-12-15T00:00:00Z');assert.equal(Array.from({length:96},(_,i)=>day+i*900000).filter(allowedSlot).length,57);assert.equal(slotPath(day),slotPath(day+60000));assert.equal(slotPath(day),slotPath(day+1800000));assert.notEqual(marketSlotPath(day),marketSlotPath(day+1800000));assert.equal(marketSlotPath(day+6*3600000),marketSlotPath(day+6.5*3600000));assert.notEqual(slotPath(day),slotPath(day+3600000));assert(Array.from({length:24},(_,i)=>day+i*3600000+840000).every(allowedSlot))});
test('current display retains older pregame prices and marks delayed retrieval',()=>{const quotes=matchQuotes([pick],normalizeSharp([row],now));assert.equal(visibleQuotes({status:'available',fetchedAt:new Date(now).toISOString(),quotes},now).length,1);assert.equal(visibleQuotes({status:'available',fetchedAt:new Date(now-7200000).toISOString(),quotes},now)[0].stale,true);assert.equal(activePicks({pendingPicks:[pick],history:[{id:'p'}]},now).length,0)});

test('prior lookups bounded and honor allowed slots',()=>{const at=Date.parse('2026-12-15T17:05Z'),slots=priorSlotTimes(at);assert.equal(slots.length,3);assert(slots.every(x=>x<at&&allowedSlot(x)));assert.equal(new Date(slots[0]).getUTCHours(),16)});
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

test('Supabase collector inventory only returns published pending, scheduled supported markets',async()=>{
 const calls=[];const opts={url:'https://example.supabase.co',key:'sb_publishable_test',fetcher:async(u,o)=>{calls.push([u,o]);return {ok:true,json:async()=>[{...pick,result:'pending'}, {...pick,id:'settled',result:'win'}, {...pick,id:'started',result:'pending',startTime:'2026-12-14T00:00Z'}]}}};
 const rows=await readActivePublishedPicks(opts,now);assert.deepEqual(rows.map(p=>p.id),['p']);assert.equal(calls[0][0].searchParams.get('result'),'eq.pending');assert.equal(calls[0][1].headers.Authorization,undefined);
 await assert.rejects(readActivePublishedPicks({...opts,fetcher:async()=>({ok:false})},now));
 await assert.rejects(readActivePublishedPicks({url:null,key:null},now));
});
test('public history contains only real, matched pregame observations, no private fields',()=>{
 const oldAt=now-1800000, old={status:'available',provider:'SharpAPI',fetchedAt:new Date(oldAt).toISOString(),quotes:matchQuotes([pick],normalizeSharp([{...row,timestamp:new Date(oldAt-1000).toISOString(),line:-2.5}],oldAt))};
 const snap={status:'available',provider:'SharpAPI',fetchedAt:new Date(now).toISOString(),quotes:matchQuotes([pick],normalizeSharp([row],now))};
 snap.privateComparisons=privateComparisons([pick],snap,[old]);
 const publicHistory=visibleObservations(snap,now);assert.equal(publicHistory.length,1);assert.deepEqual(publicHistory[0].points.map(x=>x.line),[-2.5,-3]);assert.equal(publicHistory[0].eventId,'e1');assert.equal(publicHistory[0].clv,undefined);assert.equal(publicHistory[0].originalPodcast,undefined);
 assert.deepEqual(visibleObservations({...snap,privateComparisons:[{...snap.privateComparisons[0],eventId:'another-event'}]},now),[]);
 assert.deepEqual(visibleObservations(snap,now+7200000),[]);
});

test('exact league-scoped verified aliases, no cross-event guesses',()=>{
 const [q]=normalizeSharp([{...row,home:null,away:null}],now);
 assert.equal(matchQuotes([pick],[q]).length,1);
 assert.equal(matchQuotes([{...pick,team:'BUF',opponent:'Bears'}],[q]).length,1);
 assert.equal(matchQuotes([{...pick,team:'Chicago',opponent:'Buffalo'}],[q]).length,0);
 assert.equal(matchQuotes([pick],[q,{...q,eventId:'e2',bookmaker:'fanduel'}]).length,0);
});
test('last successful snapshot survives failed storage read and reservation',async()=>{
 const old=now-3*3600000,snapshot={status:'available',provider:'SharpAPI',fetchedAt:new Date(old).toISOString(),quotes:[]};
 const paths=[];
 const read=async path=>{paths.push(path);if(path===slotPath(now))throw Error('temporary');if(path===slotPath(old))return snapshot;return {status:'reserved'}};
 assert.deepEqual(await readLatestSnapshot(read,now),snapshot);
 assert.equal(paths.length,4);
 assert.equal(snapshotAvailability(snapshot,now),'stale');
 assert.equal(snapshotAvailability(null,now),'unavailable');
 assert.equal(snapshotAvailability({...snapshot,fetchedAt:new Date(now).toISOString()},now),'fresh');
 assert.equal(visibleQuotes(snapshot,now).length,0);
});
test('internal chart uses actual observations for all current games, never inventing carried timestamps',async()=>{
 const {marketSnapshot,internalEventObservations}=await import('../lib/market-intelligence.js');
 const first=marketSnapshot({rows:[row],pages:1,now});
 const later=marketSnapshot({rows:[{...row,line:-3.5,timestamp:new Date(now+1800000).toISOString()},{...row,sportsbook:'fanduel',line:-3}],pages:1,now:now+1800000,previous:first});
 const carried=marketSnapshot({rows:[],pages:0,now:now+3600000,previous:later});
 const result=internalEventObservations(carried,[first,later],now+3600000);
 assert.equal(result.length,2);
 const dk=result.find(q=>q.bookmaker==='draftkings');
 assert.deepEqual(dk.points.map(p=>p.line),[-3,-3.5]);
 assert.equal(dk.points.at(-1).observedAt,later.fetchedAt);
 assert.equal(internalEventObservations(carried,[first,later],Date.parse(row.event_start_time)).length,0);
});

test('private 48-hour history compacts unchanged observations, retains actual changes and recent samples',async()=>{
 const {marketSnapshot,advanceMarketHistory,visibleMarketHistory,HISTORY_WINDOW_MS,COMPLETED_HISTORY_MS}=await import('../lib/market-intelligence.js');
 const start=now+60*3600000;let previous=null;
 for(let i=0;i<=52;i++){
  const at=now+i*3600000,changed=i>=30;
  const snapshot=marketSnapshot({rows:[{...row,event_start_time:new Date(start).toISOString(),timestamp:new Date(at-1000).toISOString(),line:changed?-3.5:-3}],pages:1,previous,now:at});
  snapshot.marketHistory=advanceMarketHistory(snapshot,previous,[],[],at).records;
  previous=snapshot;
 }
 const at=now+52*3600000,r=visibleMarketHistory(previous,at)[0];
 assert.ok(r.points.length<20);assert.ok(r.points.length>=3);
 assert.ok(r.points.every(p=>Date.parse(p.observedAt)>=at-HISTORY_WINDOW_MS));
 assert.ok(r.points.some(p=>p.line===-3)&&r.points.some(p=>p.line===-3.5));
 assert.equal(r.points.at(-1).observedAt,new Date(at).toISOString());
 assert.equal(r.points.at(-2).observedAt,new Date(at-3600000).toISOString());
 const finalAt=start+3*3600000,empty=marketSnapshot({rows:[],pages:1,now:finalAt});
 const wrong={sport:r.sport,home:r.home,away:'Detroit Lions',start:r.start};
 assert.equal(advanceMarketHistory(empty,previous,[],[wrong],finalAt).records[0].completedAt,undefined);
 const completed=advanceMarketHistory(empty,previous,[],[{sport:r.sport,home:r.home,away:r.away,start:r.start}],finalAt);
 assert.equal(completed.records[0].completedAt,finalAt);
 const final={...empty,marketHistory:completed.records};
 assert.equal(visibleMarketHistory(final,finalAt+COMPLETED_HISTORY_MS-1).length,1);
 assert.equal(visibleMarketHistory(final,finalAt+COMPLETED_HISTORY_MS).length,0);
 const expired=advanceMarketHistory(marketSnapshot({rows:[],pages:1,now:finalAt+COMPLETED_HISTORY_MS}),final,[],[],finalAt+COMPLETED_HISTORY_MS);
 assert.equal(expired.records.length,0);assert.equal(expired.expiredEvents,1);
});

test('retention status uses only confirmed ESPN finals and groups requests by league/date',async()=>{
 const {readMarketCompletions}=await import('../api/market-games.js');
 const started=[{sport:'NFL',start:new Date(now-3600000).toISOString()},{sport:'NFL',start:new Date(now-3600000).toISOString()}];let calls=0;
 const e={date:started[0].start,competitions:[{status:{type:{completed:true}},competitors:[{homeAway:'home',team:{displayName:'Buffalo Bills'}},{homeAway:'away',team:{displayName:'Chicago Bears'}}]}]};
 const result=await readMarketCompletions(started,now,async()=>{calls++;return new Response(JSON.stringify({events:[e,{...e,competitions:[{...e.competitions[0],status:{type:{completed:false}}}]}]}))});
 assert.equal(calls,1);assert.equal(result.length,1);assert.equal(result[0].home,'Buffalo Bills');
});

test('optional provider flags and numeric strings are normalized without rejecting a usable quote',()=>{
 const {is_live,is_main_line,...optional}=row;
 const rejected={};
 const [q]=normalizeSharp([{...optional,odds_american:'-110',line:'-3',sportsbook:'DraftKings'},null,{...row,line:null}],now,true,rejected);
 assert.equal(q.price,-110);assert.equal(q.line,-3);assert.equal(q.bookmaker,'draftkings');
 assert.deepEqual(rejected,{invalid_row:1,missing_market_line:1});
 assert.equal(normalizeSharp([{...row,is_live:'false',is_main_line:'true'}],now).length,1);
 assert.equal(normalizeSharp([{...row,is_live:'true'}],now).length,0);
 assert.equal(normalizeSharp([{...row,is_main_line:'false'}],now).length,0);
});
test('actual capture time is labelled observed if provider omits timestamp',()=>{
 const {timestamp,...rest}=row;
 const [q]=normalizeSharp([rest],now);
 assert.equal(q.updated,new Date(now).toISOString());
 assert.equal(q.updatedSource,'observed');
});
test('bad rows do not discard usable observations, and zero fresh quotes preserve last successful observation',async()=>{
 const {marketSnapshot,advanceMarketHistory}=await import('../lib/market-intelligence.js');
 const initial=marketSnapshot({rows:[row,{...row,odds_american:null}],pages:1,now});
 assert.equal(initial.diagnostics.freshQuotes,1);assert.equal(initial.diagnostics.rejectionReasons.invalid_american_price,1);
 initial.marketHistory=advanceMarketHistory(initial,null,[],[],now).records;
 const next=marketSnapshot({rows:[{...row,odds_american:null}],pages:1,previous:initial,now:now+900000});
 assert.equal(next.collectionStatus,'no_new_observations');assert.equal(next.lastSuccessfulAt,initial.fetchedAt);
 assert.equal(next.eventQuotes[0].observedAt,initial.fetchedAt);
 const recovered=marketSnapshot({rows:[{...row,is_main_line:undefined,is_live:undefined,line:'-3.5',odds_american:'-115'}],pages:1,previous:next,now:now+1800000});
 assert.equal(recovered.collectionStatus,'updated');assert.equal(recovered.lastSuccessfulAt,recovered.fetchedAt);assert.equal(recovered.eventQuotes[0].line,-3.5);
 const history=advanceMarketHistory(recovered,initial,[],[],now+1800000);
 assert.equal(history.records[0].points.length,2);
});

test('event time diagnosis distinguishes malformed and started records and keeps valid nested starts',()=>{
 const reasons={};const future=new Date(now+3600000).toISOString();
 const q=normalizeSharp([{...row,event_start_time:null,event:{start_time:future}},{...row,event_start_time:'bad'},{...row,event_start_time:new Date(now-1).toISOString()}],now,true,reasons);
 assert.equal(q.length,1);assert.equal(q[0].start,future);assert.deepEqual(reasons,{missing_or_invalid_event_time:1,started_event:1});
});


test('missing provider event time recovers using exact existing event identity and preserves fresh odds',async()=>{
 const {marketSnapshot,advanceMarketHistory,visibleEventQuotes}=await import('../lib/market-intelligence.js');
 const old=marketSnapshot({rows:[row],pages:1,now});
 const next=marketSnapshot({rows:[{...row,event_start_time:null,line:-4,odds_american:-115}],pages:1,previous:old,now:now+900000});
 assert.equal(next.diagnostics.recoveredEventTimes,1);
 assert.equal(next.diagnostics.freshQuotes,1);
 assert.equal(next.eventQuotes[0].line,-4);
 assert.equal(next.eventQuotes[0].start,row.event_start_time.replace('Z','.000Z'));
 assert.equal(visibleEventQuotes(next,now+900000)[0].stale,false);
 assert.equal(advanceMarketHistory(next,old,[],[],now+900000).records[0].points.length,2);
 const unknown=marketSnapshot({rows:[{...row,event_id:'different',event_start_time:null}],pages:1,previous:old,now:now+900000});
 assert.equal(unknown.diagnostics.freshQuotes,0);
 assert.equal(unknown.diagnostics.rejectionReasons.missing_or_invalid_event_time,1);
 assert.ok(unknown.unresolvedEventTimeSample.keys.includes('event_start_time'));
 const started=marketSnapshot({rows:[{...row,event_start_time:new Date(now-1).toISOString()}],pages:1,previous:old,now:now+900000});
 assert.equal(started.diagnostics.rejectionReasons.started_event,1);
});
test('missing event time recovers from verified sibling row but never from another matchup',()=>{
 const missing={...row,event_start_time:null,sportsbook:'fanduel'};
 const r=normalizeSharp([missing,row,{...missing,away:'Detroit Lions',away_team:'Detroit Lions'}],now);
 assert.equal(r.length,2);
 assert.equal(r[0].bookmaker,'fanduel');
});
