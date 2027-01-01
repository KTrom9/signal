import test from 'node:test';
import assert from 'node:assert/strict';
import {choosePOTD,readPOTDs} from '../lib/potd-history.mjs';
import {loadShadowContext,projectMatchup,rankShadow,runShadowPOTD,summarizeShadow,readShadowLedger,shadowComparison} from '../lib/potd-shadow.mjs';
import account from '../api/account.js';
const now=Date.parse('2027-01-02T15:00:00Z'),start='2027-01-02T21:00:00Z',seen=new Date(now-60000).toISOString();
const row={id:'shadow-fixture',eventId:'game1',sport:'NCAAB',team:'Murray State Racers',opponent:'Drake Bulldogs',market:'total',direction:'over',line:155.5,quotedPrice:-108,startTime:start,independentPOTD:true,selection:'Over 155.5'};
const quote={sport:row.sport,eventId:row.eventId,home:row.team,away:row.opponent,start,market:'totals',team:'over',line:155.5,bookmaker:'draftkings',price:-108,observedAt:seen,updated:seen};
const market={quotes:[quote,{...quote,bookmaker:'fanduel',price:-110},{...quote,bookmaker:'fanduel',team:'under',price:-110},{...quote,team:'under',price:-110}]};
const candidate={row,intelligence:{rankingScore:60,score:60,coverage:55,breakdown:{bettingSplits:{available:true,points:8,weight:10}},publicationEV:{book:'draftkings',probability:.5,price:-108,conditionalEV:-.037037}}};
const items=(points=80)=>Array.from({length:5},(_,i)=>[
 {id:'a'+i,sport:'NCAAB',start:`2026-12-${27-i}T20:00:00Z`,home:row.team,away:'Other team',homeScore:points,awayScore:points},
 {id:'b'+i,sport:'NCAAB',start:`2026-12-${27-i}T20:00:00Z`,home:row.opponent,away:'Other team 2',homeScore:points,awayScore:points}
]).flat();
const context=(points=80)=>({NCAAB:{scores:{status:'available',value:{games:items(points)}},injuries:{status:'unavailable'}}});
function storage(){
 let body=null,version=0;
 return {get:async()=>body?{statusCode:200,stream:new Response(body).body,blob:{etag:'v'+version}}:null,head:async()=>{if(!body){const e=Error('missing');e.name='BlobNotFoundError';throw e}return {etag:'v'+version}},put:async(p,b,opts)=>{assert.equal(opts.access,'private');assert.equal(opts.ifMatch,body?'v'+version:undefined);body=b;version++},entries:()=>body?JSON.parse(body):[],writes:()=>version};
}
test('recent history is forward-only, projections include variance, unavailable injuries never imply healthy',()=>{
 const ctx=context(70);ctx.NCAAB.scores.value.games.push({id:'future',start,home:row.team,away:'Other',homeScore:300,awayScore:300});
 const p=projectMatchup(row,ctx,now);
 assert.equal(p.sample.team,5);assert.equal(p.projection.mean,140);assert.ok(p.projection.conditionalProbability<.2);
 assert.equal(p.situation.injuries.team.status,'unknown');
 assert.equal(p.projection.pushProbability,0);
 const integer=projectMatchup({...row,line:140},ctx,now);
 assert.ok(integer.projection.pushProbability>0);
 assert.equal(projectMatchup(row,{},now).projection,null);
});
test('injury and scoreboard requests are batched per league and partial failures are explicit',async()=>{
 let requests=[];
 const ctx=await loadShadowContext([candidate,candidate],now,async url=>{
  requests.push(url.pathname);
  if(url.pathname.endsWith('/injuries'))return new Response(JSON.stringify({injuries:[{displayName:row.team,injuries:[{athlete:{displayName:'Fixture player'},status:'Out'}]}]}));
  return new Response(JSON.stringify({events:[{id:'a',date:'2026-12-30T20:00:00Z',competitions:[{status:{type:{completed:true,state:'post',name:'STATUS_FINAL'}},competitors:[{homeAway:'home',score:'80',team:{displayName:row.team}},{homeAway:'away',score:'70',team:{displayName:'Other'}}]}]}]}));
 });
 assert.equal(requests.length,2);assert.equal(ctx.NCAAB.scores.value.games.length,1);
 assert.equal(ctx.NCAAB.injuries.value[0].players[0].status,'Out');
 const p=projectMatchup(row,ctx,now);assert.equal(p.situation.injuries.team.status,'reported');assert.equal(p.situation.injuries.opponent.status,'unknown');
});
test('conservative shadow model can rank an opposite side; rejects started, stale and missing exact prices',()=>{
 const under={...candidate,row:{...row,id:'under',direction:'under',selection:'Under 155.5',quotedPrice:-110},intelligence:{...candidate.intelligence,publicationEV:{book:'draftkings',price:-110,probability:.5}}};
 const ranked=rankShadow([candidate,under],market,context(70),now);
 assert.equal(ranked[0].row.id,'under');assert.ok(Math.abs(ranked[0].model.adjustment)<=.04);
 assert.equal(ranked[0].model.calibrated,false);
 assert.equal(rankShadow([candidate],market,context(),now,Date.parse(start)).length,0);
 assert.equal(rankShadow([candidate],{quotes:[{...quote,stale:true}]},context(),now).length,0);
 assert.equal(rankShadow([candidate],{quotes:[{...quote,line:154.5}]},context(),now).length,0);
});
test('only a successful public write emits a publication snapshot; reads never invoke shadow',async()=>{
 const store=storage(),calls=[];
 const read=(clock,publish=true)=>readPOTDs({data:{history:[],pendingPicks:[]},now:clock,get:store.get,put:store.put,head:store.head,path:'main',market,publish,onPublished:p=>{assert.equal(store.writes(),1);calls.push(p)}});
 await read(now-60000);assert.equal(calls.length,0);
 const published=await read(now);assert.equal(calls.length,1);assert.equal(calls[0].ranked.length,2);
 assert.equal(published[0].row.selection,choosePOTD({history:[],pendingPicks:[]},now,market).row.selection);
 await read(now+60000);await read(now+60000,false);assert.equal(calls.length,1);
});
test('private ledger freezes first selection, captures same-book pregame price, grades independently, never backfills',async()=>{
 const store=storage(),main={day:'2027-01-02',selectedAt:new Date(now).toISOString(),row,intelligence:candidate.intelligence};
 const publication={chosen:main,ranked:[candidate],market,now};
 let contextCalls=0;
 const run=(extra={})=>runShadowPOTD({publication:null,publicEntries:[main],...store,path:'private',market:async()=>market,now,clock:()=>now+1000,loadContext:async()=>{contextCalls++;return context(70)},...extra});
 await run();assert.equal(store.writes(),0);assert.equal(contextCalls,0);
 await run({publication});assert.equal(store.writes(),1);assert.equal(contextCalls,1);
 const first=store.entries()[0];assert.equal(first.shadow.row.id,row.id);assert.equal(first.lockedAt,new Date(now+1000).toISOString());
 await run({now:now+60000,market:async()=>({quotes:[{...quote,price:-120,observedAt:new Date(now+30000).toISOString()}]})});
 const updated=store.entries()[0];assert.equal(updated.shadow.quote.price,-108);assert.equal(updated.shadow.lastPregameQuote.price,-120);
 assert.ok(summarizeShadow([updated])[0].shadow.priceCLVProxy>0);
 await run({now:Date.parse(start)+3600000,publicEntries:[{...main,outcome:'loss',settlement:{result:'loss'}}],grade:async entries=>entries.map(e=>({...e,settlement:{result:'win'}}))});
 const graded=summarizeShadow(await readShadowLedger(store.get,'private'))[0];
 assert.equal(graded.public.outcome,'loss');assert.equal(graded.public.units,-1);assert.equal(graded.shadow.outcome,'win');assert.ok(graded.shadow.units>0);
 assert.equal(graded.shadow.row.quotedPrice,-108);assert.equal(contextCalls,1);
 const comparison=shadowComparison(store.entries());assert.equal(comparison.pairedDays,1);assert.equal(comparison.public.roi,-1);assert.ok(comparison.shadow.roi>0);
});
test('shadow endpoint denies anonymous access before reading storage',async()=>{
 let code,body;await account({method:'GET',headers:{},query:{action:'potd-shadow'}},{setHeader(){},status(n){code=n;return this},json(v){body=v}});
 assert.equal(code,403);assert.equal(body.error,'Administrator access required');
});
