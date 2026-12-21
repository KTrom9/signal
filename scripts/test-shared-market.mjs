import test from 'node:test';import assert from 'node:assert/strict';
import {marketSnapshot,visibleEventQuotes,marketSlotPath,slotPath,expiredMarketPaths,readLatestSnapshot,LEAGUES,sharpRequest} from '../lib/market-intelligence.js';
import {collectProvider} from '../lib/provider-collection.js';
import '../lib/source-preferences.js';
import '../lib/handicapper-profiles.js';
import '../lib/market-board.js';
const now=Date.parse('2026-12-19T17:00:00Z'),start='2026-12-19T22:00:00Z';
const row={sportsbook:'draftkings',league:'nfl',event_id:'e1',home_team:'Buffalo Bills',away_team:'Chicago Bears',market_type:'point_spread',selection_type:'home',line:-3,odds_american:-110,is_live:false,is_main_line:true,event_start_time:start,timestamp:new Date(now-60000).toISOString()};
const pick={handicapper:'Alex',sourceUrl:'https://example.com/podcast',attributionVerified:true,selectionVerified:true,id:'p',sport:'NFL',market:'spread',team:'Buffalo Bills',opponent:'Chicago Bears',startTime:start};
const rows=[row,{...row,sportsbook:'fanduel',line:-2.5},{...row,selection_type:'away',line:3},{...row,market_type:'moneyline',line:null,odds_american:-150},{...row,market_type:'total_points',selection_type:'over',line:45.5},{...row,event_id:'e2',league:'nba',home_team:'Boston Celtics',away_team:'Los Angeles Lakers'}];
test('shared collection serves no-pick events and linked personality picks',()=>{
 const empty=marketSnapshot({rows,pages:1,now});assert.equal(empty.quotes.length,0);assert.equal(empty.eventQuotes.length,6);assert.equal(empty.diagnostics.marketEvents,2);
 const full=marketSnapshot({rows,pages:1,picks:[pick],now});assert.equal(full.quotes.length,2);assert.equal(full.eventQuotes.length,6);assert.ok(full.eventQuotes.every(q=>!q.pickId));assert.equal(sharpRequest(LEAGUES.join(',')).searchParams.get('league'),LEAGUES.join(',').toLowerCase());
 const failedDb=marketSnapshot({rows,pages:1,picksAvailable:false,now});assert.equal(failedDb.partial,true);assert.equal(failedDb.eventQuotes.length,6);
});
test('event prices expire at game start; stale pregame snapshots are clearly marked',()=>{
 const s=marketSnapshot({rows,pages:1,picks:[pick],now});assert.equal(visibleEventQuotes(s,now).length,6);assert.ok(visibleEventQuotes(s,now+2*3600000).every(q=>q.stale));assert.equal(visibleEventQuotes(s,Date.parse(start)).length,0);
 assert.equal(visibleEventQuotes({...s,eventQuotes:s.eventQuotes.map(q=>({...q,start:'2026-12-21T22:00:00Z'}))},now+7*3600000).length,6);
});
test('duplicate market rows do not multiply or select conflicting newest data',()=>{
 const s=marketSnapshot({rows:[row,row,{...row,timestamp:new Date(now-120000).toISOString(),line:-4}],pages:1,now});
 assert.equal(s.eventQuotes.length,1);assert.equal(s.eventQuotes[0].line,-3);
 assert.equal(marketSnapshot({rows:[row,{...row,line:-4}],pages:1,now}).eventQuotes.length,0);
});
test('transient storage expiry never includes original archives or current snapshots',async()=>{
 const past=marketSlotPath(now-25*3600000),old=slotPath(now-25*3600000),current=marketSlotPath(now);
 assert.deepEqual(expiredMarketPaths([past,old,current,'odds/sharp/market-v2/other.json'].map(pathname=>({pathname})),now),[past,old]);
 const s=marketSnapshot({rows:rows.map(r=>({...r,timestamp:new Date(now-3660000).toISOString()})),pages:1,now:now-3600000});assert.equal(await readLatestSnapshot(async path=>path===marketSlotPath(now-3600000)?s:null,now,marketSlotPath),s);
});
test('bounded full-market pagination returns validated partial without additional calls',async()=>{
 let calls=0;const account={body:{data:{tier:'free',features:['odds'],rate_limit:{requests_per_minute:12}}},remaining:'11'};
 const page={body:{data:rows,pagination:{has_more:true,next_cursor:'next'}},remaining:'8'};
 const r=await collectProvider({request:async()=>++calls===1?account:page,accountUrl:'account',urlFor:()=>'',maxPages:1,allowPartial:true});
 assert.equal(calls,2);assert.equal(r.partial,true);assert.equal(r.rows.length,6);
});
test('Market excludes provider games without verified picks or featured status',()=>{
 const s=marketSnapshot({rows,pages:1,now}),element={innerHTML:'',addEventListener(){},querySelectorAll(){return []}};
 globalThis.SignalMarketBoard.mount({element,getData:()=>({}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>s.eventQuotes,getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>now}).render();
 assert.match(element.innerHTML,/No matchups available/);assert.doesNotMatch(element.innerHTML,/class="market-game"/);
});

test('unchanged old odds stay available, omitted quotes carry, explicit withdrawals and replacements win',()=>{ 
 const old=marketSnapshot({rows:[{...row,timestamp:new Date(now-8*3600000).toISOString()},{...row,sportsbook:'fanduel'}],pages:1,picks:[pick],now});
 assert.equal(old.eventQuotes.length,2);assert.equal(visibleEventQuotes(old,now)[0].stale,false);
 const later=now+3600000;
 const merged=marketSnapshot({rows:[{...row,line:-4,timestamp:new Date(later-60000).toISOString()}],pages:1,picks:[pick],previous:old,now:later});
 assert.equal(merged.eventQuotes.length,2);assert.equal(merged.eventQuotes.find(q=>q.bookmaker==='draftkings').line,-4);assert.equal(merged.diagnostics.carriedQuotes,1);
 assert.equal(visibleEventQuotes(merged,later).find(q=>q.bookmaker==='fanduel').stale,true);
 assert.equal(merged.quotes.length,2);
 const withdrawn=marketSnapshot({rows:[{...row,sportsbook:'fanduel',is_active:false,odds_american:null,line:null,timestamp:new Date(later+60000).toISOString()}],pages:1,picks:[pick],previous:merged,now:later+60000});
 assert.deepEqual(withdrawn.eventQuotes.map(q=>q.bookmaker),['draftkings']);
 const next=marketSnapshot({rows:[],pages:1,previous:withdrawn,now:later+2*60000});assert.deepEqual(next.eventQuotes.map(q=>q.bookmaker),['draftkings']);
 assert.equal(visibleEventQuotes(next,Date.parse(start)).length,0);
});

test('Market board shows best line first and preserves both books on expansion',()=>{
 const s=marketSnapshot({rows:rows.slice(0,2),pages:1,now}),element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 globalThis.SignalMarketBoard.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>s.eventQuotes,getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>now}).render();
 assert.match(element.innerHTML,/data-book="fanduel"[^>]+aria-label="FanDuel Spread Buffalo Bills -2.5 at -110"/);
 assert.doesNotMatch(element.innerHTML,/DraftKings Spread Buffalo Bills -3 at -110/);
 element.click({target:{closest:()=>({dataset:{marketGame:globalThis.SignalMarketBoard.groupPicks({pendingPicks:[pick]})[0].key}})}});
 assert.match(element.innerHTML,/data-book="draftkings"[^>]+aria-label="DraftKings Spread Buffalo Bills -3 at -110"/);
 assert.match(element.innerHTML,/data-book="fanduel"[^>]+aria-label="FanDuel Spread Buffalo Bills -2.5 at -110"/);
});

test('half-hour market slots stay distinct and readers prefer latest peak snapshot',async()=>{
 const at=Date.parse('2026-12-19T18:35:00Z'),first=at-1800000,older=marketSnapshot({rows,pages:1,now:first}),latest=marketSnapshot({rows,pages:1,now:at});
 assert.notEqual(marketSlotPath(at),marketSlotPath(first));
 assert.equal(await readLatestSnapshot(async path=>path===marketSlotPath(at)?latest:path===marketSlotPath(first)?older:null,at,marketSlotPath),latest);
 assert.equal(await readLatestSnapshot(async path=>path===marketSlotPath(first)?older:null,at,marketSlotPath),older);
 const expired=marketSlotPath(at-25*3600000);assert.deepEqual(expiredMarketPaths([{pathname:expired}],at),[expired]);
});

test('expiry covers only old market namespaces and preserves all other objects',()=>{
 const at=Date.parse('2026-12-19T18:45:00Z'),expired=marketSlotPath(at-7*3600000),legacy=slotPath(at-7*3600000),current=marketSlotPath(at),unrelated='podcast/archive.json';
 assert.deepEqual(expiredMarketPaths([expired,legacy,current,unrelated,'odds/sharp/v1/metadata.json'].map(pathname=>({pathname})),at),[expired,legacy]);
});

test('collects UTC upcoming dates with independent cursors and the existing total page budget',async()=>{
 const account={body:{data:{tier:'free',features:['odds'],rate_limit:{requests_per_minute:12}}},remaining:'11'},calls=[];
 const dateList=['2026-12-19','2026-12-20','2026-12-21'];
 const result=await collectProvider({accountUrl:'account',dates:dateList,maxPages:4,allowPartial:true,urlFor:(cursor,date)=>sharpRequest('NFL','draftkings,fanduel',200,cursor,date),request:async url=>{
 if(url==='account')return account;
 const date=url.searchParams.get('date'),cursor=url.searchParams.get('cursor');calls.push([date,cursor]);
 return {body:{data:[{...row,event_start_time:date+'T22:00:00Z'}],pagination:{has_more:!cursor&&date===dateList[0],next_cursor:'next'}},remaining:'8'};
 }});
 assert.deepEqual(calls,[[dateList[0],null],[dateList[0],'next'],[dateList[1],null],[dateList[2],null]]);
 assert.equal(result.pages,4);assert.equal(result.rows.length,4);assert.equal(result.partial,undefined);
});
