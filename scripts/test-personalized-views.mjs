import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import '../lib/source-preferences.js';
const m=globalThis.SignalSourcePreferences;
const data={sources:[{name:"The Daily Juice"},{name:"Sharp or Square"},{name:"Kickoff with Boomer and Valenti"}],history:[{id:"a",source:"The Daily Juice"},{id:"b",source:"Sharp or Square"},{id:"c",source:"Kickoff with Boomer and Valenti"},{id:"d",source:"Other",handicapperId:"person:rob-donaldson"}],pendingPicks:[{id:"p",source:"Sharp or Square"}],splits:[{id:"shared"}],live:[{id:"market"}]};
const before=JSON.stringify(data),p={version:1,followed:["feed:daily-juice"]};
assert.deepEqual(m.scope(data,p).history.map(x=>x.id),["a"]);assert.equal(m.scope(data,p).includes(data.pendingPicks[0]),false);assert.equal(m.scope(data,p).sources.length,1);assert.equal(m.scope(data,p,"all").history.length,4);assert.equal(m.scope(data,{followed:[]}).history.length,0);assert.equal(m.scope(data,{followed:[]}).sources.length,0);assert.equal(m.scope(data,{followed:["person:rob-donaldson"]}).history[0].id,"d");assert.equal(m.scope(data,{followed:["person:rob-donaldson"]}).includes({source:"Other",handicapper:"Rob Donaldson"}),false);assert.equal(m.scope(data,{followed:["feed:sharp-or-square"]}).includes(data.pendingPicks[0]),true);
const etDay=new Intl.DateTimeFormat("en-CA",{timeZone:"America/Detroit",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date()),priorDate=new Date(etDay+"T12:00:00Z");priorDate.setUTCDate(priorDate.getUTCDate()-1);
const recovered={id:"recovered",source:"Sharp or Square",gameDate:priorDate.toISOString().slice(0,10)},upcoming={id:"upcoming",source:"Sharp or Square",gameDate:etDay,startTime:new Date(Date.now()+3600000).toISOString()};
const recoveryData={...data,pendingPicks:[...data.pendingPicks,recovered,upcoming]};
const followedHistory=m.scope(recoveryData,{followed:["feed:sharp-or-square"]}).history;
assert(followedHistory.some(x=>x.id==="recovered"));assert(!followedHistory.some(x=>x.id==="upcoming"));assert(!followedHistory.some(x=>x.id==="c"));
const allHistory=m.scope(recoveryData,{followed:["feed:sharp-or-square"]},"all").history;
assert.equal(allHistory.length,5);assert(allHistory.some(x=>x.id==="recovered"));assert(!allHistory.some(x=>x.id==="upcoming"));
assert.equal(JSON.stringify(data),before);assert.equal(data.splits.length,1);assert.equal(data.live.length,1);console.log("Personalized view checks passed");

{
 const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');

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

const board=html.slice(html.indexOf('function activePickEntries('),html.indexOf('$("todaySports").addEventListener'));
 const modes=html.match(/const personalModes=\{[^;]+\};/)[0];
 const nodes=new Map();
 const fixed=Date.parse('2026-12-18T18:00:00Z');
 class Clock extends Date{static now(){return fixed}}
 const context=vm.createContext({
  Date:Clock,Intl,Map,Set,Number,String,
  d:{dataSource:'supabase',sources:[{name:'The Daily Juice'},{name:'Sports Gambling Podcast'}],history:[],episodes:[],episodeArchive:[],pendingPicks:[
   {id:'followed',source:'The Daily Juice',handicapper:'Matt Perrault',selection:'Pick A',sport:'NFL',team:'Kansas City Chiefs',opponent:'New England Patriots',gameDate:'2026-12-18',startTime:'2026-12-18T19:00:00Z'},
   {id:'other',source:'Sports Gambling Podcast',handicapper:'Sean Green',selection:'Pick B',sport:'NFL',team:'Kansas City Chiefs',opponent:'New England Patriots',gameDate:'2026-12-19',startTime:'2026-12-19T19:00:00Z'},
   {id:'started',source:'Sports Gambling Podcast',handicapper:'Ryan Kramer',selection:'Pick C',sport:'NFL',team:'Kansas City Chiefs',opponent:'New England Patriots',gameDate:'2026-12-18',startTime:'2026-12-18T19:00:00Z'},
   {id:'old',source:'Sports Gambling Podcast',selection:'Old pick',gameDate:'2026-12-17',startTime:'2026-12-17T17:00:00Z'}
  ]},
  etDay:()=> '2026-12-18',
  $:id=>{if(!nodes.has(id))nodes.set(id,{querySelectorAll(){return []},addEventListener(){}});return nodes.get(id)},
  e:String,pickCard:(_,pick)=>pick.selection+" "+(
     pick.startTime ? new Intl.DateTimeFormat("en-US",{
      timeZone:"America/Detroit",weekday:"short",
      month:"short",day:"numeric",hour:"numeric",
      minute:"2-digit",timeZoneName:"short"
     }).format(new Date(pick.startTime)).replace("EST","ET").replace("EDT","ET") : ""
    ),reportedOdds:()=>null,saveSignalButton:()=>"",sportsbookRows:()=>"",currentBookQuotes:()=>[],
  verifiedSourceAgreement:()=>new Map(),
  SignalSourcePreferences:m
 });
 vm.runInContext(modes+'\n'+lifecycle+'\n'+board+'\nfunction personalScope(page){return SignalSourcePreferences.scope(d,{followed:["feed:daily-juice"]},personalModes[page])}\npodcards();',context);
 assert.match(nodes.get('podcards').innerHTML,/Pick A/);
 assert.doesNotMatch(nodes.get('podcards').innerHTML,/Pick B/);
 assert.doesNotMatch(nodes.get('podcards').innerHTML,/Pick C/);
 vm.runInContext('personalModes.today="all";podcards()',context);
 assert.match(nodes.get('podcards').innerHTML,/Pick B/);
 assert.match(nodes.get('podcards').innerHTML,/Pick C/);
 assert.match(nodes.get('podcards').innerHTML,/Awaiting results[\s\S]*Old pick/);
 assert(context.d.pendingPicks.some(p=>p.id==="old"));
 assert.match(nodes.get('podcards').innerHTML,/Fri, Dec 18, 2:00 PM ET/);
 assert.match(nodes.get('podcards').innerHTML,/Sat, Dec 19, 2:00 PM ET/);
 assert.equal(
     (nodes.get('podcards').innerHTML.match(/class="signal-game-tray"/g)||[]).length,
     1
    );
    assert.match(nodes.get('podcards').innerHTML,/2 bets · 2 sources/);
 vm.runInContext('personalModes.today="following";podcards()',context);
 assert.match(nodes.get('podcards').innerHTML,/Pick A/);
 assert.doesNotMatch(nodes.get('podcards').innerHTML,/Pick B/);
}

