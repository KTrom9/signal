import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import "../lib/source-preferences.js";
import "../lib/source-intelligence.js";

const I=globalThis.SignalSourceIntelligence;
const data={
 sources:[{name:"Shared Show"}],
 sourceIntelligence:[
  {identity_id:"person:simon-hunter",identity_kind:"person",name:"Simon Hunter",intelligence:{daily:[{date:"2026-12-18",w:2,l:0,p:0,n:2,net:1.81818}],timeframes:{"7":{n:2,w:2,l:0,p:0,net:1.81818,rate:100,roi:90.909},"30":{n:3,w:2,l:1,p:0,net:.81818,rate:66.6667,roi:27.2727},all:{n:3,w:2,l:1,p:0,net:.81818,rate:66.6667,roi:27.2727}}}},
  {identity_id:"person:chad-millman",identity_kind:"person",name:"Chad Millman",intelligence:{timeframes:{"30":{n:1,w:0,l:1,p:0,net:-1,rate:0,roi:-100}}}}
 ],
 sourceHosts:[{source:"Shared Show",name:"Simon Hunter"}],
 history:[],pendingPicks:[]
};

test("central source intelligence isolates personality statistics",()=>{
 assert.equal(I.stats(data,"person:simon-hunter","30").n,3);
 assert.equal(I.stats(data,"person:chad-millman","30").n,1);
 assert.equal(I.stats(data,"person:simon-hunter","7").w,2);
 assert.equal(I.key(data,"person:chad-millman").name,"Chad Millman");
 assert.deepEqual(I.daily(data,"person:simon-hunter"),[{date:"2026-12-18",w:2,l:0,p:0,n:2,net:1.81818}]);
});

test("source identity is a dedicated route with direct graph interaction",()=>{
 const html=readFileSync("index.html","utf8"),ui=readFileSync("lib/profile-ui.js","utf8"),cards=readFileSync("lib/sources-ui.js","utf8"),css=readFileSync("lib/source-identity.css","utf8");
 assert.match(html,/#source\//);
 assert.match(html,/id="sourceIdentity"/);
 assert.doesNotMatch(html,/id="handicapperProfile"/);
 assert.match(ui,/data-identity-period/);
 assert.match(ui,/pointerdown/);
 assert.match(ui,/pointermove/);
 assert.match(cards,/role="link"/);
 assert.match(cards,/data-profile-id/);
 assert.match(cards,/setFollow/);
 assert.match(css,/touch-action:none/);
});

test("database intelligence is refreshed from publication and settlement without raw duplication",()=>{
 const sql=readFileSync("supabase/migrations/20261219162000_signal_source_intelligence.sql","utf8");
 assert.match(sql,/create table if not exists public\.signal_source_intelligence/i);
 assert.match(sql,/create trigger signal_selection_intelligence/i);
 assert.match(sql,/create trigger signal_result_intelligence/i);
 assert.match(sql,/publication_status,verification_status,handicapper_id,source_id/i);
 assert.match(sql,/result,settled_date,verification_url,simulated_units/i);
 assert.match(sql,/for r in select distinct source_id,handicapper_id/i);
 const table=sql.slice(sql.indexOf("create table"),sql.indexOf("alter table public.signal_source_intelligence"));
 assert.doesNotMatch(table,/selection_id|game_date|quoted_odds/i);
 assert.match(sql,/'timeframes'/i);
 assert.match(sql,/'daily'/i);
});

test("A show with only show-level picks opens without crediting its hosts",async()=>{
 await import("../lib/handicapper-profiles.js");
 await import("../lib/profile-ui.js");
 const fixture={...data,history:[{source:"Shared Show",result:"Win",date:"2026-12-18",scoreUrl:"https://example.org/score",selection:"Team A"}]};
 const root={addEventListener(){},querySelector(){return null}};
 const original=globalThis.document;
 try{
  globalThis.document={getElementById:()=>root};
  const cards=SignalSourcePreferences.cards(fixture);
  assert.deepEqual(cards.map(c=>c.name),["Shared Show"]);
  const ui=mountSignalProfiles({getData:()=>fixture,today:()=>"2026-12-19",grade:r=>r.result,getSourceUI:()=>({getPreferences:()=>({followed:[]})})});
  ui.open(cards[0].id);
  assert.match(root.innerHTML,/Podcast record/);
  assert.match(root.innerHTML,/<h1>Shared Show<\/h1>/);
  assert.doesNotMatch(root.innerHTML,/Simon Hunter/);
 }finally{globalThis.document=original}
});

test("Compact calendar uses the selected identity's settled dates and supports month and day navigation",async()=>{
 await import("../lib/handicapper-profiles.js");
 await import("../lib/profile-ui.js");
 const pick=(id,source,date,result)=>({id,selection:id,source,date,settledDate:date,result,scoreUrl:"https://example.org/score",sourceUrl:"https://example.org/original"});
 const fixture={sources:[{name:"Tony's Picks"},{name:"Other"}],history:[
  pick("A","Tony's Picks","2026-12-28","Loss"),
  pick("B","Tony's Picks","2026-12-30","Win"),
  pick("C","Tony's Picks","2026-12-30","Loss"),
  pick("Old","Tony's Picks","2026-11-15","Win"),
  pick("Other selection","Other","2026-12-30","Win"),
  pick("Pending","Tony's Picks","2026-12-30","Pending")
 ]};
 let click;
 const root={addEventListener(name,handler){if(name==="click")click=handler},querySelector(){return null}};
 const original=globalThis.document;
 try{
  globalThis.document={getElementById:()=>root};
  const ui=mountSignalProfiles({getData:()=>fixture,today:()=>"2026-12-30",grade:r=>r.result,getSourceUI:()=>({getPreferences:()=>({followed:[]})})});
  ui.open(SignalSourcePreferences.cards(fixture).find(c=>c.name==="Tony's Picks").id);
  const cell=date=>root.innerHTML.match(new RegExp('data-identity-day="'+date+'"[\\s\\S]*?<\\/button>'))?.[0];
  const act=(selector,dataset)=>click({target:{closest:s=>s===selector?{dataset}:null}});
  assert.match(root.innerHTML,/aria-label="Monthly performance calendar"/);
  assert.match(root.innerHTML,/December 2026/);
  assert.match(cell("2026-12-30"),/1–1/);
  assert.match(cell("2026-12-30"),/-0\.09u/);
  assert.match(cell("2026-12-31"),/disabled/);
  act("[data-identity-day]",{identityDay:"2026-12-30"});
  assert.match(root.innerHTML,/identity-calendar-pick"><span>B/);
  assert.match(root.innerHTML,/identity-calendar-pick"><span>C/);
  assert.doesNotMatch(root.innerHTML,/identity-calendar-pick"><span>Other selection|identity-calendar-pick"><span>Pending/);
  act("[data-identity-month]",{identityMonth:"-1"});
  assert.match(root.innerHTML,/November 2026/);
  assert.match(cell("2026-11-15"),/1–0/);
  ui.open(SignalSourcePreferences.cards(fixture).find(c=>c.name==="Other").id);
  assert.match(root.innerHTML,/December 2026/);
  assert.match(cell("2026-12-30"),/1–0/);
  assert.doesNotMatch(root.innerHTML,/identity-calendar-detail/);
  const css=readFileSync("lib/source-identity.css","utf8");
  assert.match(css,/\.identity-chart\{height:115px\}/);
 }finally{globalThis.document=original}
});
