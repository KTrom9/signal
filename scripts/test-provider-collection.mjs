import test from 'node:test';
import assert from 'node:assert/strict';
import {collectProvider} from '../lib/provider-collection.js';
import {readFileSync} from 'node:fs';
import {allowedSlot,marketSlotPath} from '../lib/market-intelligence.js';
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
 const config=JSON.parse(readFileSync('vercel.json','utf8')),entries=Object.values(config.schedules).filter(x=>x.path==="/api/collect-odds");
 assert.equal(entries.length,2);assert.deepEqual(entries.map(x=>x.schedule).sort(),['0 * * * *','30 0-3,17-23 * * *']);
 const day=Date.parse('2026-12-17T00:00:00Z'),keys=new Set();
 for(let i=0;i<48;i++){const t=day+i*1800000;if(!allowedSlot(t))continue;for(let j=0;j<=15;j++){assert(allowedSlot(t+j*60000));assert.equal(marketSlotPath(t+j*60000),marketSlotPath(t));}keys.add(marketSlotPath(t));}
 assert.equal(keys.size,35);assert.equal((35+96+24)*31,4805);
});
