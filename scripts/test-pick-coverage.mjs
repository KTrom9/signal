import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {activePicks,collectPicks,marketSnapshot,publicAvailability,sharpRequest,visibleQuotes} from '../lib/market-intelligence.js';
import '../lib/sdna-ui.js';
const now=Date.parse('2031-01-01T14:00Z'),startTime='2031-01-01T20:00Z';
const game={sport:'NBA',team:'Detroit Pistons',opponent:'Chicago Bulls',startTime};
const prop={...game,id:'prop',player:'Example Name',market:'player prop',direction:'over',line:20.5,selection:'Example Name Over 20.5 points'};
const half={...game,id:'half',market:'first-half moneyline',line:null};
const main={...game,id:'main',market:'moneyline',line:null};
const picks=[prop,half,main];
const row={league:'nba',sportsbook:'draftkings',event_id:'game',event_start_time:startTime,home_team:game.team,away_team:game.opponent,market_type:'moneyline',selection_type:'home',odds_american:-145,is_main_line:true};
const points={...row,player_name:prop.player,market_type:'player_points',line:20.5,selection_type:'over',odds_american:-108};
const first={...row,market_type:'1st_half_moneyline',odds_american:-121};
function run(special){return marketSnapshot({rows:[row],picks,special,now,pages:1})}
test('specialty prices are scoped to the correct pick and stay out of full-game history',()=>{
 const s=run([points,first]);
 assert.deepEqual(visibleQuotes(s,now).map(r=>[r.pickId,r.price]),[['main',-145],['prop',-108],['half',-121]]);
 assert.equal(s.eventQuotes.length,1);
 assert.equal(activePicks({pendingPicks:[...picks,{...prop,market:'same-game teaser'}]},now).length,3);
 for(const change of [{line:21.5},{event_id:'other'},{player_name:'Other Name'},{selection_type:'under'},{market_type:'player_rebounds'},{is_live:true},{is_active:false},{odds_american:null}]){
  assert.equal(run([{...points,...change}]).quotes.length,1);
 }
 assert.equal(run([points,{...points,is_active:false}]).quotes.length,1);
 assert.equal(run([points,{...points,odds_american:-114}]).quotes.length,1);
});
test('interception yes only matches the equivalent half-interception threshold',()=>{
 const p={...prop,selection:'Example Name Yes interception',sport:'NFL',direction:'yes',line:null};
 const fixture=line=>marketSnapshot({picks:[p],rows:[{...row,league:'nfl'}],special:[{...points,league:'nfl',market_type:'player_passing_interceptions',line}],now});
 assert.equal(fixture(0.5).quotes.length,1);
 assert.equal(fixture(1.5).quotes.length,0);
});
test('priority uses verified free plan, event and catalog before paging and respects reserve',async()=>{
 const calls=[];
 const result=await collectPicks({now,picks,accountUrl:'account',urlFor:c=>sharpRequest('NBA',undefined,200,c),request:async url=>{
  calls.push(String(url));
  const remaining=String(12-calls.length);
  if(url==='account')return {body:{data:{tier:'free',features:['odds'],rate_limit:{requests_per_minute:12}}},remaining};
  if(url.pathname.endsWith('/markets'))return {body:{data:[{id:'player_points'},{id:'1st_half_moneyline'},{id:'player_other'}]},remaining};
  if(url.searchParams.has('event_id'))return {body:{data:[points,first],pagination:{has_more:false}},remaining};
  return {body:{data:[row],pagination:{has_more:true,next_cursor:'next'+remaining}},remaining};
 }});
 assert.equal(calls.length,10);assert.equal(result.partial,true);
 assert.equal(new URL(calls[3]).searchParams.get('event_id'),'game');
 assert(!calls[3].includes('player_other'));assert.equal(result.special.length,2);
});
test('specialty failure preserves the broad feed',async()=>{
 const r=await collectPicks({now,picks,accountUrl:'account',urlFor:()=> 'main',request:async url=>{
  if(url==='account')return {body:{data:{tier:'free',features:['odds'],rate_limit:{requests_per_minute:12}}},remaining:'11'};
  if(url==='main')return {body:{data:[row],pagination:{has_more:false}},remaining:'10'};
  throw Error('unavailable');
 }});
 assert.deepEqual(r.rows,[row]);assert(r.partial);
});
test('carried odds are stale individually and all-stale feeds stay stale',()=>{
 const s=run([]);
 assert.equal(publicAvailability(s,[],[{stale:true},{stale:false}],now),'fresh');
 assert.equal(publicAvailability(s,[],[{stale:true}],now),'stale');
 assert.equal(publicAvailability(s,[],[{stale:false}],now+3700000),'stale');
});
test('no full-game controls or empty sportsbook panels for other markets',()=>{
 const html=readFileSync('index.html','utf8');

const lifecycle=[
 'signalIsSettled',
 'signalIsPending',
 'signalLifecycle',
 'signalCanBet',
 'signalGameDate'
].map(name=>{
 const start=html.indexOf('function '+name+'(');
 assert.ok(start>=0,'Missing function '+name);
 const rest=html.slice(start);
 const end=rest.indexOf('\n}');
 assert.ok(end>=0,'Missing function end '+name);
 return rest.slice(0,end+2);
}).join('\n');

const script=html.slice(html.indexOf('function sportsbookRows('),html.indexOf('function podResults('));
 for(const p of [prop,half,{...game,market:'same-game teaser'}]){
  const markup=runInNewContext(lifecycle+script+';sportsbookRows(p)',{p,e:String,SignalDNA:globalThis.SignalDNA,currentBookQuotes:()=>[],accountUI:{adminId:()=>true},d:{dataSource:'supabase'}});
  assert.equal((markup.match(/data-book=/g)||[]).length,2);assert.match(markup,/Open a sportsbook to check live availability/);assert.match(markup,/sportsbook\.draftkings\.com/);assert.match(markup,/sportsbook\.fanduel\.com/);assert.doesNotMatch(markup,/pending<|data-potd-slip/);
 }
});
