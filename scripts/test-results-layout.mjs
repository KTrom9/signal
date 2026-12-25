import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const html=readFileSync(new URL("../index.html",import.meta.url),"utf8");

const lifecycle = [
 "signalIsSettled",
 "signalIsPending",
 "signalLifecycle",
 "signalCanBet",
 "signalGameDate"
].map(name=>{
 const start=html.indexOf("function "+name+"(");
 assert.ok(start>=0);
 const rest=html.slice(start);
 const end=rest.indexOf("\n}");
 assert.ok(end>=0);
 return rest.slice(0,end+2);
}).join("\n");

const trayDependencies = {
 etDay: date => new Intl.DateTimeFormat("en-CA",{
  timeZone:"America/Detroit",
  year:"numeric",month:"2-digit",day:"2-digit"
 }).format(date||new Date()),
 signalSelectionKey: c=>c.id,
 saveSignalButton: ()=>"",
 sportsbookRows: ()=>"",
 grade: c=>c.result||"Pending"
};

const grouping=html.slice(html.indexOf("function groupedSelections("),html.indexOf("let todaySport="));

test("matchup grouping keeps each personality and requires an exact scheduled event",()=>{
 const context=vm.createContext({...trayDependencies,Date,Intl,Map,Set,Symbol,Number,String,JSON,e:String});
 vm.runInContext(lifecycle+"\n"+grouping,context);
 const make=(id,name,start)=>({c:{id,handicapper:name,sport:"NCAAF",team:"UConn",opponent:"FAU",startTime:start}});
 const rows=[make("a","Ryan Kramer","2026-12-18T16:00:00Z"),make("b","Sean Green","2026-12-18T16:00:00Z"),make("c","Other","2026-12-19T16:00:00Z"),make("d","Unknown","")];
 const output=context.groupedSelections(rows,({c})=>`<article>${c.id}:${c.handicapper}</article>`);
 assert.equal((output.match(/class="signal-game-tray"/g)||[]).length,1);
 assert.match(output,/UConn vs FAU/);
 for(const name of ["Ryan Kramer","Sean Green","Other","Unknown"])assert.match(output,new RegExp(name));
 assert.equal((output.match(/class="game-pick-row"/g)||[]).length,2);
 assert.equal((output.match(/<article>/g)||[]).length,2);
 assert.match(output,/2 bets/);
});

test("Results does not label a started game today as historical",()=>{
 const code=html.slice(html.indexOf("let historySport="),html.indexOf('$("historySports").addEventListener'));
 const nodes=new Map(),node=id=>{if(!nodes.has(id))nodes.set(id,{innerHTML:""});return nodes.get(id)};
 const today={id:"today",selection:"Today pick",source:"Show",sport:"NFL",gameDate:"2026-12-18",startTime:"2026-12-18T16:00:00Z",result:"Pending"};
 const evening={...today,id:"evening",selection:"Evening pick",startTime:"2026-12-19T00:30:00Z"};
 const yesterday={...today,id:"yesterday",selection:"Yesterday pick",gameDate:"2026-12-17",startTime:"2026-12-17T16:00:00Z"};
 const context=vm.createContext({
  ...trayDependencies,Date,Intl,Map,Set,Symbol,Number,String,JSON,globalThis:{},document:{querySelectorAll:()=>[]},
  $:node,e:String,d:{episodes:[],episodeArchive:[]},etDay:(date)=>date?new Intl.DateTimeFormat("en-CA",{timeZone:"America/Detroit",year:"numeric",month:"2-digit",day:"2-digit"}).format(date):"2026-12-18",
  shiftedDay:()=>"2026-12-17",personalScope:()=>({history:[today,evening,yesterday]}),resultDate:x=>x.gameDate,grade:x=>x.result,
  metrics:()=>({n:0,w:0,l:0,u:0}),signalKeyMetrics:()=>"",record:()=>"",color:()=>"",units:()=>"",pastDayLabel:()=>"",
  pastGroup:()=>"",pickCard:(_ep,c)=>c.selection
 });
 vm.runInContext(lifecycle+"\n"+grouping+"\n"+code+"\nrenderPastSignals()",context);
 assert.match(node("pastAwaiting").innerHTML,/Yesterday pick/);
 assert.doesNotMatch(node("pastAwaiting").innerHTML,/Today pick|Evening pick|Historical picks|verified/);
 assert.match(node("pastFull").innerHTML,/No settled selections/);
});

test("official show artwork survives a failed feed refresh and uses the uncropped image style",()=>{
 const code=readFileSync(new URL("../lib/ui-icons.js",import.meta.url),"utf8"),context=vm.createContext({URL});
 vm.runInContext(code,context);
 const icons=context.SignalUIIcons;
 icons.setFeedArt([{source:"Show",status:"ok",artwork:"https://example.com/show.jpg"}]);
 icons.setFeedArt([{source:"Show",status:"unavailable",artwork:null}]);
 assert.match(icons.avatar("Unknown","S","reference-source-mark","Show"),/signal-feed-art/);
 assert.match(icons.avatar("Unknown","S","reference-source-mark","Show"),/https:\/\/example.com\/show.jpg/);
 assert.match(readFileSync(new URL("../lib/signal-reference.css",import.meta.url),"utf8"),/\.signal-portrait\.signal-feed-art \.signal-identity-image\{object-fit:contain\}/);
});
