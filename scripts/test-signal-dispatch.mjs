import test from 'node:test';import assert from 'node:assert/strict';
import handler,{dueTasks,dispatchDue} from '../api/signal-dispatch.js';
test('one dispatcher preserves fresh and archive pace and limits market writes',()=>{
 const start=Date.parse('2026-12-19T00:00Z'),counts={};
 for(let i=0;i<96;i++)for(const task of dueTasks(start+i*900000+840000))counts[task]=(counts[task]||0)+1;
 assert.deepEqual(counts,{fresh:96,archive:24,market:57,cleanup:96});
});
test('a failed task does not stop other tasks',async()=>{
 const tasks=await dispatchDue(Date.parse('2026-12-19T06:00Z'),{},async task=>{if(task==='archive')throw Error('test');return {status:200}});
 assert.equal(tasks.archive.status,503);assert.equal(tasks.fresh.status,200);assert.equal(tasks.market.status,200);assert.equal(tasks.cleanup.status,200);
});
test('unauthenticated request cannot run any tasks',async()=>{let code;await handler({method:'GET',headers:{}},{setHeader(){},status(n){code=n;return this},json(){}});assert.equal(code,401)});


test('10 AM POTD waits for the market snapshot but does not wait for audio',async()=>{
 let refresh,finishAudio,published=false,marketReady=false;
 const market=new Promise(r=>refresh=r),audio=new Promise(r=>finishAudio=r);
 const run=dispatchDue(Date.parse('2026-12-28T15:00:00Z'),{},async task=>{
  if(task==='market'){await market;marketReady=true;}
  if(task==='archive')await audio;
  return {status:200};
 },async()=>{assert.equal(marketReady,true);published=true;return {status:200};});
 await new Promise(r=>setImmediate(r));assert.equal(published,false);
 refresh();await new Promise(r=>setImmediate(r));assert.equal(published,true);
 finishAudio();assert.equal((await run).potd.status,200);
});
