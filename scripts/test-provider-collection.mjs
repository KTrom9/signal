import test from 'node:test';
import assert from 'node:assert/strict';
import {collectProvider} from '../lib/provider-collection.js';
import {readFileSync} from 'node:fs';
import {allowedSlot,slotPath} from '../lib/market-intelligence.js';
import vm from 'node:vm';
const account={body:{data:{tier:'free',features:['odds'],rate_limit:{requests_per_minute:12}}},remaining:'11'};
const row={league:'nfl',sportsbook:'draftkings',market_type:'point_spread',event_id:'e1'};
const page=(more,next,rows=[row])=>({body:{data:rows,pagination:{has_more:more,next_cursor:next}},remaining:'8'});
const fixture=(responses)=>{let i=0;return {request:async()=>responses[i++],accountUrl:'account',urlFor:c=>c||'first'}};
test('validated free account and all cursor pages',async()=>{
 const r=await collectProvider(fixture([account,page(true,'a'),page(false,null)]));assert.equal(r.pages,2);assert.equal(r.rows.length,2);
});
test('fails closed on authentication, tier, schema, cursor loop and resource limit',async()=>{
 for(const responses of [[{body:{}}],[{...account,remaining:'2'}],[account,{body:{data:[]}}],[account,page(true,'a'),page(true,'a')],[account,page(false,null,[{}])]])await assert.rejects(collectProvider(fixture(responses)));
 await assert.rejects(collectProvider({...fixture([account,page(true,'a')]),maxPages:1}),/pagination_limit/);
});
test('schedule config and reservation keys align across every hour and dispatch window',()=>{
 const config=JSON.parse(readFileSync('vercel.json','utf8')),entries=Object.values(config.schedules);
 assert.equal(entries.length,1);assert.equal(entries[0].schedule,'0 * * * *');assert.equal(entries[0].path,'/api/collect-odds');
 const day=Date.parse('2026-12-17T00:00:00Z'),keys=new Set();
 for(let i=0;i<24;i++){const t=day+i*3600000;for(let j=0;j<=15;j++){assert(allowedSlot(t+j*60000));assert.equal(slotPath(t+j*60000),slotPath(t));}keys.add(slotPath(t));}
 assert.equal(keys.size,24);
});
test('event grouping preserves separate leagues and times, groups duplicate sources',()=>{
 const html=readFileSync('index.html','utf8'),code=html.slice(html.indexOf('function marketEventGroups'),html.indexOf('function renderPriceBoard'));
 const context=vm.createContext({});vm.runInContext(code,context);
 const c={id:'a',team:'Buffalo Bills',opponent:'Chicago Bears',sport:'NFL',startTime:'2026-12-20T01:20:00Z',source:'A'};
 const result=context.marketEventGroups([{c},{c:{...c,id:'b',source:'B'}},{c:{...c,id:'c',sport:'NCAAF'}},{c:{...c,id:'d',startTime:'2026-12-21T01:20:00Z'}}]);
 assert.equal(result.length,3);assert.equal(result[0].length,2);
});
