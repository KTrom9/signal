import test from 'node:test';
import assert from 'node:assert/strict';
import {decimalOdds,expectedValue,noVigProbability,buildEVIndex,annotateEV} from '../lib/expected-value.mjs';
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-12,a+' != '+b);
const now=Date.parse('2026-12-28T18:00:00Z'),observedAt=new Date(now-60000).toISOString();
const base={eventId:'abc',sport:'NBA',home:'Spurs',away:'Cavaliers',market:'spreads',start:'2026-12-28T23:00:00Z',updated:observedAt,observedAt,provider:'SharpAPI'};
const q=(bookmaker,team,line,price,extra={})=>({...base,bookmaker,team,line,price,...extra});
const offered=q('draftkings','Spurs',-5.5,143);
const ref=q('fanduel','Spurs',-5.5,130),opp=q('fanduel','Cavaliers',5.5,-150);
test('American odds conversion and EV math',()=>{
 close(decimalOdds(-110),1+100/110);close(decimalOdds(110),2.1);
 close(expectedValue(110,.5),.05);close(expectedValue(-110,.55),.05);
 close(expectedValue(100,.5),0);close(expectedValue(100,.4),-.2);
 close(expectedValue(100,.45,.1),0);
 assert.equal(decimalOdds(0),null);assert.equal(expectedValue(100,.95,.1),null);
});
test('proportional devig and independent reference',()=>{
 close(noVigProbability(-110,-110),.5);
 const x=buildEVIndex([offered,ref,opp],now).get(offered);
 close(x.probability,(1/2.3)/(1/2.3+1/(1+100/150)));
 close(x.ev,2.43*x.probability-1);
 assert.equal(x.referenceBook,'fanduel');assert.equal(x.referenceOppositePrice,-150);
 assert.equal(buildEVIndex([offered,ref],now).get(offered),null);
});
test('wrong market, event, line, time, stale and incomplete reference rejected',()=>{
 for(const bad of [{line:6.5},{eventId:'other'},{market:'totals'},{stale:true},{observedAt:'2026-12-28T17:57:00Z'},{start:'2026-12-29T23:00:00Z'},{updated:'2026-12-28T18:01:00Z'}]){
  assert.equal(buildEVIndex([offered,ref,{...opp,...bad}],now).get(offered),null);
 }
 assert.equal(buildEVIndex([offered,ref,opp],now+3600001).get(offered),null);
 assert.equal(buildEVIndex([offered,ref,opp],Date.parse(base.start)).get(offered),null);
});
test('conflicting quotes rejected; identical duplicates do not weight probability',()=>{
 assert.equal(buildEVIndex([offered,ref,opp,{...opp,price:-145}],now).get(offered),null);
 const a=buildEVIndex([offered,ref,opp],now).get(offered);
 assert.deepEqual(buildEVIndex([offered,ref,opp,opp],now).get(offered),a);
});
test('push-sensitive markets report only conditional EV',()=>{
 const x=q('draftkings','Spurs',-5,143),a=q('fanduel','Spurs',-5,130),b=q('fanduel','Cavaliers',5,-150);
 const r=buildEVIndex([x,a,b],now).get(x);
 assert.equal(r.ev,null);assert.equal(r.conditional,true);assert.ok(Number.isFinite(r.conditionalEV));
});
test('total pairing requires same line, opposite direction',()=>{
 const x=q('draftkings','over',215.5,110,{market:'totals'}),a=q('fanduel','over',215.5,-110,{market:'totals'}),b=q('fanduel','under',215.5,-110,{market:'totals'});
 close(buildEVIndex([x,a,b],now).get(x).ev,.05);
 assert.equal(buildEVIndex([x,a,{...b,line:216.5}],now).get(x),null);
});
test('linked pick annotation preserves other data',()=>{
 const [x]=annotateEV([{...offered,pickId:'p'}],[offered,ref,opp],now);
 assert.equal(x.pickId,'p');assert.equal(x.estimatedEV.price,143);
});
test('football moneyline conditional, NBA moneyline nonconditional',()=>{
 for(const sport of ['NFL','NBA']){
  const extra={sport,market:'h2h'},x=q('draftkings','Spurs',null,110,extra),a=q('fanduel','Spurs',null,-110,extra),b=q('fanduel','Cavaliers',null,-110,extra);
  const r=buildEVIndex([x,a,b],now).get(x);
  assert.equal(r.conditional,sport==='NFL');
  if(sport==='NBA')close(r.ev,.05);else assert.equal(r.ev,null);
 }
});
