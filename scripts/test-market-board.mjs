import test from 'node:test';
import assert from 'node:assert/strict';
import '../lib/ui-icons.js';
import '../lib/source-preferences.js';
import '../lib/handicapper-profiles.js';
import '../lib/market-board.js';

const board=globalThis.SignalMarketBoard;
function openCards(element){
 const keys=[...element.innerHTML.matchAll(/data-market-game="([^"]+)" aria-expanded="false"/g)].map(m=>m[1].replace(/&(?:quot|amp|lt|gt|#39);/g,x=>({"&quot;":'"',"&amp;":"&","&lt;":"<","&gt;":">","&#39;":"'"}[x])));
 for(const key of keys)element.click({target:{closest:()=>({dataset:{marketGame:key}})}});
}

const pick={sourceUrl:'https://example.com/podcast',attributionVerified:true,selectionVerified:true,id:'a',sport:'NFL',team:'Buffalo Bills',opponent:'Chicago Bears',market:'spread',line:-3,handicapper:'Alex',selection:'Bills -3',startTime:'2026-12-20T01:20:00Z'};
const quote={eventId:'e1',sport:'NFL',home:'Buffalo Bills',away:'Chicago Bears',start:pick.startTime,market:'spreads',team:'Buffalo Bills',line:-3,price:110,bookmaker:'draftkings'};

const withSplits=g=>({...g,markets:{spread:[{side:'home',bets:60,money:40},{side:'away',bets:40,money:60}]}});
test('groups aliases and duplicates, but not different games or leagues',()=>{
 const groups=board.groupPicks({history:[{...pick,result:'Win'}],pendingPicks:[pick,{...pick,id:'b',team:'CHI',opponent:'BUF',handicapper:'Blair'},{...pick,id:'c',startTime:'2026-12-21T01:20:00Z'},{...pick,id:'d',sport:'NBA'}]});
 assert.equal(groups.length,3);
 assert.equal(groups.find(g=>g.sport==='NFL'&&g.day==='2026-12-19').picks.length,2);
 assert.equal(groups.find(g=>g.sport==='NFL'&&g.day==='2026-12-19').picks[0].result,'Win');
});
test('prices stay event-specific and prefer the better line before odds',()=>{
 const group=board.groupPicks({pendingPicks:[pick]})[0];
 const rows=board.eventQuotes(group,[quote,{...quote,bookmaker:'fanduel',line:-2.5,price:-115},{...quote,eventId:'other',away:'Detroit Lions'}]);
 assert.equal(rows.length,2);
 assert.equal(board.selectQuote(rows,'spreads','BUF','NFL').line,-2.5);
 assert.equal(board.selectQuote(rows,'h2h','BUF','NFL'),null);
});
test('compact matchup headers omit duplicate spread and book numbers; open and collapse all trays',()=>{
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}},opponent={...quote,team:'Chicago Bears',line:3,bookmaker:'fanduel'};
 const ui=board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGameSplits:()=>[withSplits({sport:'NBA',home:'Boston Celtics',away:'Los Angeles Lakers',start:pick.startTime})],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote,opponent],getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')});
 ui.render();
 assert.equal((element.innerHTML.match(/aria-expanded="false"/g)||[]).length,2);
 assert.doesNotMatch(element.innerHTML,/market-match-spread|market-compact-panel/);assert.equal((element.innerHTML.match(/class="market-price-board"/g)||[]).length,2);
 assert.match(element.innerHTML,/data-market-collapse-all disabled/);
 openCards(element);
 assert.equal((element.innerHTML.match(/aria-expanded="true"/g)||[]).length,2);
 assert.match(element.innerHTML,/DraftKings Spread Buffalo Bills -3/);
 assert.match(element.innerHTML,/FanDuel Spread Chicago Bears \+3/);
 assert.doesNotMatch(element.innerHTML,/market-intel-unavailable/);assert.equal((element.innerHTML.match(/class="market-compact-panel"/g)||[]).length,1);
 element.click({target:{closest:()=>({dataset:{marketCollapseAll:''}})}});
 ui.render();
 assert.equal((element.innerHTML.match(/aria-expanded="false"/g)||[]).length,2);
 assert.doesNotMatch(element.innerHTML,/market-compact-panel/);assert.equal((element.innerHTML.match(/class="market-price-board"/g)||[]).length,2);
});
test('arbitrage requires opposing outcomes, lines and books from the same event',()=>{
 const other={...quote,team:'Chicago Bears',line:3,bookmaker:'fanduel'};
 assert.ok(board.possibleArb([quote,other]));
 for(const change of [{eventId:'e2'},{line:2.5},{bookmaker:'draftkings'},{team:'BUF'},{start:'2026-12-21T01:20:00Z'},{price:-150}])assert.equal(board.possibleArb([quote,{...other,...change}]),null);
 assert.ok(board.possibleArb([{...quote,market:'totals',team:'over',line:44.5},{...other,market:'totals',team:'under',line:44.5}]));
 assert.equal(board.possibleArb([{...quote,market:'totals',team:'over',line:44.5},{...other,market:'totals',team:'under',line:45.5}]),null);
});
test('consensus counts named people once and excludes conflicting sides',()=>{
 const group=board.groupPicks({pendingPicks:[pick,{...pick,id:'b'},{...pick,id:'c',team:'CHI',opponent:'BUF',handicapper:'Blair'},{...pick,id:'d',handicapper:'Casey'},{...pick,id:'e',team:'CHI',opponent:'BUF',handicapper:'Casey'}]})[0];
 const result=board.consensus(group);
 assert.equal(result.total,2);
 assert.deepEqual(result.sides.map(x=>x[1]),[1,1]);
});
test('filters and expanded state survive refresh, with clear unavailable prices',()=>{
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 const data={pendingPicks:[pick]};
 const ui=board.mount({element,getData:()=>data,getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote],getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')});
 ui.render();
 assert.match(element.innerHTML,/Buffalo/);
 assert.match(element.innerHTML,/market-price-board/);assert.doesNotMatch(element.innerHTML,/market-compact-panel/);
 const key=board.groupPicks(data)[0].key;
 element.click({target:{closest:()=>({dataset:{marketGame:key}})}});
 assert.match(element.innerHTML,/Odds unavailable/);assert.match(element.innerHTML,/Bills -3/);
 ui.render();assert.match(element.innerHTML,/Bills -3/);
 element.click({target:{closest:()=>({dataset:{marketDay:'2026-12-20'}})}});
 assert.match(element.innerHTML,/No matchups available/);
});
test('board limits sports and dates to the requested rolling three-day window',()=>{
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 const data={pendingPicks:[pick,{...pick,id:'mlb',sport:'MLB'},{...pick,id:'old',startTime:'2026-12-19T01:20:00Z'},{...pick,id:'late',startTime:'2026-12-23T01:20:00Z'}]};
 board.mount({element,getData:()=>data,getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[],getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')}).render();
 assert.match(element.innerHTML,/Today/);assert.match(element.innerHTML,/Tomorrow/);
 assert.doesNotMatch(element.innerHTML,/Yesterday|MLB|Dec 22/);
 assert.match(element.innerHTML,/Data provided by SharpAPI/);
 for(const league of ['nfl','nba','nhl'])assert.match(element.innerHTML,new RegExp('teamlogos/leagues/500(?:-dark)?/'+league+'\\.png'));
 assert.equal((element.innerHTML.match(/ncaa-logo-1\.svg/g)||[]).length,2);
 assert.match(element.innerHTML,/data-market-sport="NCAAF"/);assert.match(element.innerHTML,/data-market-sport="NCAAB"/);
});
test('featured games merge with matching picks without duplicating matchups',()=>{
 const games=[{sport:'NFL',home:'Chicago Bears',away:'Buffalo Bills',start:pick.startTime,homeColor:'#0b162a',awayColor:'#00338d'},{sport:'NBA',home:'Boston Celtics',away:'Los Angeles Lakers',start:pick.startTime}];
 const groups=board.groupGames({pendingPicks:[pick]},games);
 assert.equal(groups.length,2);assert.equal(groups.find(g=>g.sport==='NFL').picks.length,1);assert.equal(groups.find(g=>g.sport==='NBA').picks.length,0);
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>games,getGameSplits:()=>[withSplits(games[1])],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote],getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')}).render();
 assert.match(element.innerHTML,/--market-odds-team-color:#00338d/);assert.match(element.innerHTML,/--market-odds-team-color:#0b162a/);
 assert.equal((element.innerHTML.match(/class="market-price-board"/g)||[]).length,2);
 openCards(element);assert.doesNotMatch(element.innerHTML,/movement history unavailable/i);
});
test('matchups graph only real linked spread, total, and moneyline observations',()=>{
 const now=Date.now(),start=new Date(now+3600000).toISOString(),day=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Detroit',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(start));
 const gamePick={...pick,startTime:start};
 const quotes=[
  {...quote,start,eventId:'e1',market:'spreads',team:'Buffalo Bills',line:-3,price:-110},
  {...quote,start,eventId:'e1',market:'totals',team:'over',line:45.5,price:-110},
  {...quote,start,eventId:'e1',market:'spreads',team:'Buffalo Bills',line:-2.5,price:-110,bookmaker:'fanduel'},
  {...quote,start,eventId:'e1',market:'h2h',team:'Buffalo Bills',line:null,price:-115}
 ];
 const points=(line,firstPrice,secondPrice)=>[
  {observedAt:new Date(now-120000).toISOString(),line,price:firstPrice},
  {observedAt:new Date(now-60000).toISOString(),line:line===null?null:line+0.5,price:secondPrice}
 ];
 const observations=[
  {eventId:'e1',bookmaker:'draftkings',market:'spreads',team:'Buffalo Bills',start,points:points(-2.5,-110,-105)},
  {eventId:'e1',bookmaker:'draftkings',market:'totals',team:'over',start,points:points(44.5,-110,-115)},
  {eventId:'e1',bookmaker:'fanduel',market:'spreads',team:'Buffalo Bills',start,points:points(-3,-110,-115)},
  {eventId:'e1',bookmaker:'draftkings',market:'h2h',team:'Buffalo Bills',start,points:points(null,-110,-120)},
  {eventId:'other',bookmaker:'draftkings',market:'spreads',team:'Buffalo Bills',start,points:points(-4,-110,-115)}
 ];
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({pendingPicks:[gamePick]}),getGames:()=>[],getGamesStatus:()=> 'available',getQuotes:()=>[],getEventQuotes:()=>quotes,getObservations:()=>observations,getSplits:()=>[],today:()=>day}).render();
 openCards(element);
 assert.equal((element.innerHTML.match(/market-movement-series/g)||[]).length,3);
 const key=board.groupPicks({pendingPicks:[gamePick]})[0].key;
 assert.match(element.innerHTML,/Spread · Buffalo Bills/);
 assert.match(element.innerHTML,/market-trend-line" data-book="draftkings"/);
 assert.match(element.innerHTML,/market-trend-line" data-book="fanduel"/);
 assert.match(element.innerHTML,/Recorded odds movement \(separate scale\)/);assert.doesNotMatch(element.innerHTML,/<small>Odds movement uses a separate scale/);
 assert.ok(element.innerHTML.indexOf('market-price-board')<element.innerHTML.indexOf('market-movement-series'));
 assert.match(element.innerHTML,/Total over/);
 assert.match(element.innerHTML,/Moneyline · Buffalo Bills · Implied probability/);
 assert.doesNotMatch(element.innerHTML,/data-market-trend-market=/);
 element.click({target:{closest:()=>({dataset:{marketTrendKey:key,marketTrendRange:'1'}})}});
 assert.match(element.innerHTML,/data-market-trend-range="1"[^>]+aria-pressed="true"/);

});
test('movement does not draw from a single timestamp or an unlinked event',()=>{
 const now=Date.now(),start=new Date(now+3600000).toISOString(),day=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Detroit',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(start)),gamePick={...pick,startTime:start};
 const observation={eventId:'e1',bookmaker:'draftkings',market:'spreads',team:'Buffalo Bills',start,points:[{observedAt:new Date(now-60000).toISOString(),line:-3,price:-110},{observedAt:new Date(now-30000).toISOString(),line:-2.5,price:-110}]};
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({pendingPicks:[gamePick]}),getGames:()=>[],getGamesStatus:()=> 'available',getQuotes:()=>[],getEventQuotes:()=>[{...quote,start}],getObservations:()=>[{...observation,points:observation.points.slice(0,1)}],getSplits:()=>[],today:()=>day}).render();
 element.click({target:{closest:()=>({dataset:{marketGame:board.groupPicks({pendingPicks:[gamePick]})[0].key}})}});
 assert.doesNotMatch(element.innerHTML,/market-movement-series/);assert.doesNotMatch(element.innerHTML,/movement history unavailable/i);
 element.innerHTML='';
 board.mount({element,getData:()=>({pendingPicks:[gamePick]}),getGames:()=>[],getGamesStatus:()=> 'available',getQuotes:()=>[],getEventQuotes:()=>[{...quote,start,eventId:'different'}],getObservations:()=>[observation],getSplits:()=>[],today:()=>day}).render();
 element.click({target:{closest:()=>({dataset:{marketGame:board.groupPicks({pendingPicks:[gamePick]})[0].key}})}});
 assert.doesNotMatch(element.innerHTML,/market-movement-series/);assert.doesNotMatch(element.innerHTML,/movement history unavailable/i);
});
test('separate event IDs never share a movement series',()=>{
 const now=Date.now(),start=new Date(now+3600000).toISOString(),day=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Detroit',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(start)),gamePick={...pick,startTime:start};
 const eventQuote=eventId=>({...quote,eventId,start,market:'spreads',team:'Buffalo Bills',line:-3,price:-110});
 const points=(a,b,line)=>[{observedAt:new Date(now-a).toISOString(),line,price:-110},{observedAt:new Date(now-b).toISOString(),line:line+0.5,price:-110}];
 const observations=[
  {eventId:'e1',bookmaker:'draftkings',market:'spreads',team:'Buffalo Bills',start,points:points(240000,180000,-2.5)},
  {eventId:'e2',bookmaker:'draftkings',market:'spreads',team:'Buffalo Bills',start,points:points(120000,60000,-3)}
 ];
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({pendingPicks:[gamePick]}),getGames:()=>[],getGamesStatus:()=> 'available',getQuotes:()=>[],getEventQuotes:()=>[eventQuote('e1'),eventQuote('e2')],getObservations:()=>observations,getSplits:()=>[],today:()=>day}).render();
 element.click({target:{closest:()=>({dataset:{marketGame:board.groupPicks({pendingPicks:[gamePick]})[0].key}})}});
 const charts=element.innerHTML.match(/class="market-compact-panel market-movement-series"/g)||[];
 assert.equal(charts.length,1);
 const chartSvgs=(element.innerHTML.match(/<svg viewBox="0 0 360 77"[\s\S]*?<\/svg>/g)||[]).filter(s=>s.includes("market-trend-line"));
 assert.equal(chartSvgs.length,1);
 assert.ok(chartSvgs.every(svg=>/<path d="M[^"]+ L/.test(svg)));
});

test('non-administrators see split panels but no private historical observations',()=>{
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote],getSplits:()=>[],canViewHistory:()=>false,today:()=>'2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')}).render();
 openCards(element);
 assert.doesNotMatch(element.innerHTML,/market-movement-series|market-trend-line/);assert.equal((element.innerHTML.match(/class="market-intel-unavailable"/g)||[]).length,0);assert.doesNotMatch(element.innerHTML,/market-compact-panel/);
 assert.match(element.innerHTML,/market-price-board/);
});

test('one feed ranks unique handicapper attention first, then split-backed games, and filters persist',()=>{
 const start=pick.startTime,other={...pick,id:'other',sport:'NBA',team:'Boston Celtics',opponent:'Los Angeles Lakers'};
 const data={pendingPicks:[pick,{...pick,id:'same',handicapper:' ALEX '},{...pick,id:'unverified',handicapper:'Unverified',selectionVerified:false},other,{...other,id:'other2',handicapper:'Blair'},{...pick,id:'expired',team:'Detroit Lions',opponent:'Green Bay Packers',startTime:'2026-12-19T05:00:00Z'}],splits:[{tickets:99,handle:99}]};
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 const ui=board.mount({element,getData:()=>data,getGames:()=>[{sport:'NCAAB',home:'Miami Hurricanes',away:'South Carolina Upstate Spartans',start}],getGameSplits:()=>[withSplits({sport:'NHL',home:'Detroit Red Wings',away:'Boston Bruins',start:'2026-12-19T19:00:00Z'})],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote,{...quote,eventId:'nba',sport:'NBA',home:'Boston Celtics',away:'Los Angeles Lakers',team:'Boston Celtics'}],getSplits:()=>data.splits,today:()=>'2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')});
 const click=dataset=>element.click({target:{closest:()=>({dataset})}});
 ui.render();
 assert.doesNotMatch(element.innerHTML,/data-market-sort=|Market Buzz|market-ranking-note|verified handicappers|Featured matchup/);
 assert.ok(element.innerHTML.indexOf('Boston Celtics versus')<element.innerHTML.indexOf('Buffalo Bills versus'));
 assert.ok(element.innerHTML.indexOf('Buffalo Bills versus')<element.innerHTML.indexOf('Boston Bruins versus Detroit Red Wings'));
 assert.doesNotMatch(element.innerHTML,/Detroit Lions versus|Miami Hurricanes versus|South Carolina Upstate Spartans versus/);
 click({marketSport:'NFL'});assert.doesNotMatch(element.innerHTML,/Boston Celtics versus|Detroit Red Wings versus/);
 ui.render();assert.match(element.innerHTML,/Buffalo Bills versus/);assert.doesNotMatch(element.innerHTML,/Boston Celtics versus/);
 click({marketDay:'2026-12-20'});assert.match(element.innerHTML,/No matchups available/);
});
test('Market Buzz prioritizes handicapper attention and split-backed games, not movement, and never reads history for non-admins',()=>{
 const now=Date.parse('2026-12-19T17:00:00Z'),start=pick.startTime;
 const nba={...quote,eventId:'nba',sport:'NBA',home:'Boston Celtics',away:'Los Angeles Lakers',team:'over',market:'totals',line:225,price:-110};
 const ml={...quote,eventId:'ml',sport:'NHL',home:'Detroit Red Wings',away:'Boston Bruins',team:'Detroit Red Wings',market:'h2h',line:null,price:-150};
 const rows=[quote,nba,ml];
 const record=(q,a,b)=>({eventId:q.eventId,start:q.start,team:q.team,market:q.market,bookmaker:q.bookmaker,points:[{observedAt:new Date(now-120000).toISOString(),line:a,price:q.market==='h2h'?100:-110},{observedAt:new Date(now-60000).toISOString(),line:b,price:q.price}]});
 const observations=[record(quote,-3,-2),record(nba,220,225),record(ml,null,null),{...record(nba,100,225),eventId:'unlinked'}];
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 let admin=true,reads=0;
 const ui=board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[{sport:'NHL',home:ml.home,away:ml.away,start}],getGameSplits:()=>[withSplits(nba)],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>rows,getObservations:()=>{reads++;return observations},canViewHistory:()=>admin,getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>now});
 ui.render();openCards(element);
 const html=element.innerHTML;
 assert.ok(html.indexOf('Buffalo Bills versus')<html.indexOf('Los Angeles Lakers versus Boston Celtics'));
 assert.doesNotMatch(html,/Boston Bruins versus Detroit Red Wings/);
 assert.doesNotMatch(html,/Featured matchup|verified handicapper|market-ranking-note/);
 assert.match(html,/market-trend-line" data-book="draftkings"/);
 assert.ok(reads>0);admin=false;const before=reads;ui.render();assert.equal(reads,before);
 assert.match(element.innerHTML,/Los Angeles Lakers versus Boston Celtics/);assert.doesNotMatch(element.innerHTML,/market-movement-series/);
});

test('six lead quotes show best available lines and expand to other real quotes',()=>{
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return this.tiles||[]}};
 const opponent={...quote,team:'Chicago Bears',line:3};
 const rows=[quote,{...quote,bookmaker:'fanduel',price:-115},opponent,{...quote,market:'h2h',line:null,price:-141}];
 board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>rows,getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')}).render();
 assert.equal((element.innerHTML.match(/class="market-quote-tile"/g)||[]).length,6);
 assert.equal((element.innerHTML.match(/class="market-game-price"/g)||[]).length,6);
 assert.equal((element.innerHTML.match(/class="market-quote-tile"[^>]* disabled/g)||[]).length,3);
 assert.match(element.innerHTML,/data-book="draftkings"[^>]+aria-label="DraftKings Spread Buffalo Bills -3 at \+110"/);
 assert.doesNotMatch(element.innerHTML,/FanDuel Spread Buffalo Bills -3 at -115/);
 assert.match(element.innerHTML,/data-book="draftkings"[^>]+aria-label="DraftKings Moneyline Buffalo Bills -141"/);
 const headers=[...element.innerHTML.matchAll(/class="market-odds-team"[^>]*>[\s\S]*?<b>(.*?)<\/b><\/button>/g)];
 assert.deepEqual(headers.map(m=>m[1]),['BUF','CHI']);
 assert.match(element.innerHTML,/Total over · Odds unavailable/);assert.match(element.innerHTML,/Total under · Odds unavailable/);
 openCards(element);
 assert.equal((element.innerHTML.match(/class="market-quote-tile"/g)||[]).length,7);assert.match(element.innerHTML,/<details class="market-other-books">/);assert.equal((element.innerHTML.split('<details class="market-other-books">')[0].match(/class="market-quote-tile"/g)||[]).length,6);
 assert.match(element.innerHTML,/FanDuel Spread Buffalo Bills -3 at -115/);
 assert.ok(element.innerHTML.indexOf('DraftKings Spread Buffalo Bills -3')<element.innerHTML.indexOf('FanDuel Spread Buffalo Bills -3'));
 const tile=key=>({dataset:{marketQuote:key},setAttribute(name,val){this[name]=val}});
 const dk=tile('dk'),fd=tile('fd');element.tiles=[dk,fd];
 element.click({target:{closest:()=>dk}});assert.equal(dk['aria-pressed'],'true');assert.equal(fd['aria-pressed'],'false');
 element.click({target:{closest:()=>fd}});assert.equal(dk['aria-pressed'],'false');assert.equal(fd['aria-pressed'],'true');
 element.click({target:{closest:()=>fd}});assert.equal(fd['aria-pressed'],'false');
});

test('all sportsbook tiles share the same 48px height and use separate colored badges',async()=>{
 const {readFile}=await import('node:fs/promises');
 const css=await readFile(new URL('../lib/market-movement.css',import.meta.url),'utf8');
 assert.match(css,/#market \.market-price-board \.market-quote-tile\s*\{[^}]*height: 48px;[^}]*min-height: 48px;/);
 assert.match(css,/--book-accent: #49e878/);
 assert.match(css,/--book-accent: #4a9eff/);
});

test('admin retains started matchup as disabled pregame history through 12h after confirmed final',()=>{
 const clock=Date.parse(pick.startTime)+4*3600000,now=new Date(clock).toISOString(),day='2026-12-19';
 const r={...quote,completedAt:clock,points:[{observedAt:new Date(Date.parse(pick.startTime)-7200000).toISOString(),line:-3,price:-110},{observedAt:new Date(Date.parse(pick.startTime)-60000).toISOString(),line:-3,price:-110}]};
 let admin=true,time=clock;const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 const ui=board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[],getObservations:()=>[r],canViewHistory:()=>admin,getSplits:()=>[],today:()=>day,getNow:()=>time});
 ui.render();openCards(element);assert.match(element.innerHTML,/Last recorded pregame odds · no live feed/);assert.match(element.innerHTML,/data-market-quote="[^"]+" disabled/);
 assert.match(element.innerHTML,/data-market-trend-range="24"[^>]*>1D/);
 admin=false;ui.render();assert.doesNotMatch(element.innerHTML,/class="market-game"/);
 admin=true;time=clock+12*3600000;ui.render();assert.doesNotMatch(element.innerHTML,/class="market-game"/);
});


test('Market owner tiles use shared slip flow without requests on render and non-admin tiles retain old behavior',async()=>{
 await import('../lib/sdna-ui.js');
 const element={innerHTML:'',addEventListener(_,cb){this.click=cb},querySelectorAll(){return []}};
 let admin=true;const clock=Date.parse(pick.startTime)-3600000,ui=board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote],canViewHistory:()=>admin,getSplits:()=>[],today:()=> '2026-12-19',getNow:()=>clock});
 ui.render();openCards(element);assert.match(element.innerHTML,/data-potd-slip="/);assert.match(element.innerHTML,/&quot;eventId&quot;:&quot;e1&quot;/);assert.match(element.innerHTML,/&quot;line&quot;:-3/);assert.match(element.innerHTML,/data-potd-slip-status/);
 admin=false;ui.render();assert.doesNotMatch(element.innerHTML,/data-potd-slip=/);assert.match(element.innerHTML,/data-market-quote=/);
});

 test('stale records never look current; upcoming exact selections can be rechecked',async()=>{
 await import('../lib/sdna-ui.js');
 const clock=Date.parse(pick.startTime)-3600000,element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 const fd={...quote,bookmaker:'fanduel',line:-4.5,stale:true},history={...fd,points:[{observedAt:new Date(clock-7200000).toISOString(),line:-3,price:-110},{observedAt:new Date(clock-3600000).toISOString(),line:-4.5,price:-110}]};
 let feed=[quote,fd];
 const ui=board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[{...fd,stale:false}],getEventQuotes:()=>feed,getObservations:()=>[history],getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>clock});
 ui.render();openCards(element);
 assert.match(element.innerHTML,/Buffalo Bills versus/);
 assert.doesNotMatch(element.innerHTML,/FanDuel Spread Buffalo Bills/);assert.match(element.innerHTML,/DraftKings Spread Buffalo Bills/);
 assert.match(element.innerHTML,/market-trend-line" data-book="fanduel"/);
 assert.doesNotMatch(element.innerHTML,/FanDuel Spread Buffalo Bills -4\.5/);
 assert.match(element.innerHTML,/Buffalo Bills versus/);
 feed=[{...quote,stale:true},fd];ui.render();
 assert.match(element.innerHTML,/Last recorded odds · not current/);
 assert.match(element.innerHTML,/data-potd-slip=/);
 assert.match(element.innerHTML,/Last seen/);
 assert.match(element.innerHTML,/data-potd-slip-status/);
 assert.match(element.innerHTML,/Last recorded odds · not current/);
 feed=[{...fd,stale:false}];ui.render();
 assert.match(element.innerHTML,/Buffalo Bills versus/);
 assert.doesNotMatch(element.innerHTML,/DraftKings Spread Buffalo Bills/);assert.match(element.innerHTML,/FanDuel Spread Buffalo Bills/);
});

test('Market sport, day and graph filters survive a new mount and refresh',()=>{
 const clock=Date.parse(pick.startTime)-3600000,store=new Map(),storage={getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)};
 const create=()=>{const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};const ui=board.mount({element,storage,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote],getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>clock});ui.render();return {element,ui,click:dataset=>element.click({target:{closest:()=>({dataset})}})}};
 const first=create();first.click({marketSport:'NFL'});first.click({marketDay:'2026-12-20'});
 const second=create();second.ui.render();assert.match(second.element.innerHTML,/data-market-sport="NFL" aria-pressed="true"/);assert.match(second.element.innerHTML,/data-market-day="2026-12-20" aria-pressed="true"/);assert.doesNotMatch(second.element.innerHTML,/data-market-sort=/);
});

test('split-only games enter the feed without a featured schedule or handicapper pick',()=>{
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 const game={sport:'NFL',home:'Buffalo Bills',away:'Chicago Bears',start:pick.startTime};
 const splits=[{...game,markets:{spread:[{side:'home',bets:60,money:40},{side:'away',bets:40,money:60}]}}];
 const now=Date.parse('2026-12-19T17:00:00Z');
 board.mount({element,getData:()=>({}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[],getSplits:()=>[],getGameSplits:()=>splits,today:()=>'2026-12-19',getNow:()=>now}).render();
 openCards(element);
 assert.match(element.innerHTML,/60.0%/);assert.match(element.innerHTML,/40.0%/);assert.match(element.innerHTML,/market-split-bg/);
 assert.doesNotMatch(element.innerHTML,/Featured matchup/);assert.equal((element.innerHTML.match(/class="market-compact-panel"/g)||[]).length,1);
 assert.equal((element.innerHTML.match(/class="market-quote-tile"/g)||[]).length,6);
});
test('PropLine collection is sport-wide, preserves previous data on failure, and never calls provider without key',async()=>{
 const {collectMarketSplits}=await import('../lib/market-splits.js');
 const now=Date.parse('2026-12-19T17:00:00Z'),calls=[];
 const fetcher=async u=>{calls.push(String(u));const market=u.searchParams.get('market');return market==='spread'?{ok:true,json:async()=>({games:[{home_team:'Buffalo Bills',away_team:'Chicago Bears',commence_time:pick.startTime,markets:{spread:[{side:'home',bets_pct:60,handle_pct:40},{side:'away',bets_pct:40,handle_pct:60}]}}]})}:{ok:false,status:503}};
 const result=await collectMarketSplits({key:'fixture',leagues:['NFL'],now,fetcher});
 assert.equal(calls.length,3);assert.equal(result.length,1);assert.equal(result[0].markets.spread[0].bets,60);
 assert.deepEqual(await collectMarketSplits({leagues:['NFL'],previous:result,now,fetcher}),result);assert.equal(calls.length,3);
 const kept=await collectMarketSplits({key:'fixture',leagues:['NFL'],previous:result,now,fetcher:async()=>({ok:false,status:503})});
 assert.deepEqual(kept,result);
});

test('verified scheduled podcast picks without a named person get one Market card',()=>{
 const pending={...pick,id:'source-only',handicapper:null,source:'Big Bets On Campus',attributionVerified:false,selectionVerified:false,verificationStatus:'explicit_transcript_schedule_match'};
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({pendingPicks:[pending,{...pending,id:'duplicate' }]}),getGames:()=>[],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote],getSplits:()=>[],today:()=> '2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')}).render();
 assert.match(element.innerHTML,/Buffalo Bills versus/);
 assert.doesNotMatch(element.innerHTML,/1 verified handicapper/);
 assert.equal((element.innerHTML.match(/class="market-game"/g)||[]).length,1);
});

test('the compact spread chart overlays actual bet and money percentages with actual DK and FD history',()=>{
 const now=Date.parse('2026-12-19T17:00:00Z'),game={sport:'NFL',home:'Buffalo Bills',away:'Chicago Bears',start:pick.startTime},fd={...quote,bookmaker:'fanduel',line:-2.5};
 const split=[{...game,markets:{spread:[{side:'home',bets:59.6,money:39.7},{side:'away',bets:40.4,money:60.3}]}}];
 const observations=[quote,fd].map(q=>({...q,points:[{observedAt:new Date(now-120000).toISOString(),line:q.line-0.5,price:-110},{observedAt:new Date(now-60000).toISOString(),line:q.line,price:-110}]}));
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[game],getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[quote,fd],getObservations:()=>observations,getSplits:()=>[],getGameSplits:()=>split,today:()=> '2026-12-19',getNow:()=>now}).render();
 openCards(element);
 const svg=(element.innerHTML.match(/<svg viewBox="0 0 360 77"[\s\S]*?<\/svg>/g)||[]).find(s=>s.includes('59.6%'));
 assert.ok(svg);assert.match(svg,/fill="#545454"/);assert.match(svg,/fill="#272727"/);assert.doesNotMatch(element.innerHTML,/market-trend-legend|market-intel-sides|DK splits unavailable|Movement history unavailable/);assert.match(svg,/39.7%/);assert.match(svg,/40.4%/);assert.match(svg,/60.3%/);assert.match(svg,/market-trend-line" data-book="draftkings"/);assert.match(svg,/market-trend-line" data-book="fanduel"/);
 assert.equal((element.innerHTML.match(/class="market-compact-panel(?: market-movement-series)?"/g)||[]).length,1);
 assert.ok(element.innerHTML.indexOf('market-price-board')<element.innerHTML.indexOf('market-compact-panel'));
});

test('market team rows use existing ESPN short names and logo metadata instead of arbitrary initials',async()=>{
 const {featuredGames}=await import('../api/market-games.js');
 const start=pick.startTime;
 const events=[{date:start,competitions:[{broadcasts:[{market:'national',names:['ESPN']}],competitors:[{homeAway:'home',team:{id:'2390',displayName:'Miami Hurricanes',shortDisplayName:'Miami',logo:'https://a.espncdn.com/i/teamlogos/ncaa/500/2390.png'}},{homeAway:'away',team:{id:'2908',displayName:'South Carolina Upstate Spartans',shortDisplayName:'USC Upstate'}}]}]}];
 const games=featuredGames('NCAAB',events,['2026-12-19']);
 assert.equal(games[0].homeArt.short,'Miami');assert.match(games[0].awayArt.logo,/2908\.png$/);
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({}),getGames:()=>games,getGameSplits:()=>games.map(withSplits),getGamesStatus:()=>'available',getQuotes:()=>[],getEventQuotes:()=>[],getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>Date.parse('2026-12-19T17:00:00Z')}).render();
 assert.match(element.innerHTML,/<b>Miami<\/b>/);assert.match(element.innerHTML,/<b>USC Upstate<\/b>/);assert.match(element.innerHTML,/teamlogos\/ncaa\/500\/2908\.png/);assert.doesNotMatch(element.innerHTML,/<b>MH<\/b>/);
});

test('App State provider aliases join the existing split card, not a second matchup',()=>{
 const now=Date.parse('2026-12-21T03:30:00Z'),start='2026-12-21T16:00:00Z';
 const split=withSplits({sport:'NCAAF',home:'Middle Tennessee',away:'Appalachian State',start});
 const event={sport:'NCAAF',home:'Middle Tennessee Blue Raiders',away:'App State Mountaineers',start};
 const quotes=['draftkings','fanduel'].flatMap(bookmaker=>['h2h','spreads','totals'].flatMap(market=>(market==='totals'?['over','under']:[event.away,event.home]).map(team=>({...event,eventId:'app-mtsu',bookmaker,market,team,line:market==='h2h'?null:market==='totals'?51.5:team===event.away?-7:7,price:-110}))));
 const groups=board.groupGames({},[split,event]);
 assert.equal(groups.length,1);
 assert.equal(board.eventQuotes(groups[0],quotes).length,12);
 assert.equal(board.eventQuotes(groups[0],quotes.map(q=>({...q,start:'2026-12-22T16:00:00Z'}))).length,0);
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({}),getGames:()=>[],getGamesStatus:()=> "available",getQuotes:()=>[],getEventQuotes:()=>quotes,getGameSplits:()=>[split],getSplits:()=>[],today:()=>'2026-12-21',getNow:()=>now}).render();
 assert.equal((element.innerHTML.match(/class="market-game"/g)||[]).length,1);
 assert.doesNotMatch(element.innerHTML,/Sportsbook odds unavailable/);
 openCards(element);
 assert.match(element.innerHTML,/60.0%/);assert.match(element.innerHTML,/40.0%/);
});
test('compact movement displays isolated observations but preserves actual gaps',()=>{
 const now=Date.parse('2026-12-19T17:00:00Z');
 const obs={...quote,points:[180,60,45].map((mins,i)=>({observedAt:new Date(now-mins*60000).toISOString(),line:-3+i*.5,price:-110}))};
 const element={innerHTML:'',addEventListener(_,fn){this.click=fn},querySelectorAll(){return []}};
 board.mount({element,getData:()=>({pendingPicks:[pick]}),getGames:()=>[],getGamesStatus:()=> "available",getQuotes:()=>[],getEventQuotes:()=>[quote],getObservations:()=>[obs],getSplits:()=>[],today:()=>'2026-12-19',getNow:()=>now}).render();
 openCards(element);
 assert.match(element.innerHTML,/data-book="draftkings"><path d="M[^"]+ M[^"]+ L[^"]+"\/><circle cx="[^"]+" cy="[^"]+" r="2"\/>/);
});
test('book-specific chart strokes override the gold Market theme and comparison summary uses flex',async()=>{
 const {readFile}=await import('node:fs/promises');
 const css=await readFile(new URL('../lib/market-movement.css',import.meta.url),'utf8');
 for(const [book,color] of [['draftkings','#49e878'],['fanduel','#4a9eff']]){
  assert.ok(css.includes('#market .market-movement svg .market-trend-line[data-book="'+book+'"] path { stroke: '+color));
 }
 assert.match(css,/#market \.market-other-books summary\{display:flex;align-items:center;justify-content:space-between;gap:12px/);
});
