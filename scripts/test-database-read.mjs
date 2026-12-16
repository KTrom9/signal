import test from 'node:test';
import assert from 'node:assert/strict';
import {buildIntelligence,readPages} from '../api/intelligence.js';
test('Database result preserves stable IDs, settlement and pending status',()=>{
 const x=buildIntelligence([{id:'one',source:'Example',result:'win',updatedAt:'2026-01-01T00:00:00Z',quotedPriceRange:'[-110,-105]'},{id:'two',source:'Example',result:'pending'}],[{id:'Example',name:'Example'}],[]);
 assert.equal(x.history[0].id,'one');assert.equal(x.history[0].result,'Win');assert.deepEqual(x.history[0].quotedPriceRange,[-110,-105]);assert.equal(x.pendingPicks[0].status,'pending');assert.equal(x.pendingPicks[0].result,undefined);
});
test('Read pagination and nonprivileged key',async()=>{
 const calls=[];const rows=await readPages('signal_published_picks',{order:'id.asc'},{url:'https://example.supabase.co',key:'sb_publishable_test',pageSize:2,fetcher:async(u,o)=>{calls.push([u.searchParams.get('offset'),o.headers]);return {ok:true,json:async()=>calls.length===1?[{id:'1'},{id:'2'}]:[{id:'3'}]}}});
 assert.deepEqual(rows.map(x=>x.id),['1','2','3']);assert.equal(calls[1][0],'2');assert.equal(calls[0][1].Authorization,undefined);
});
test('Read failure is not an empty successful snapshot',async()=>{await assert.rejects(readPages('sources',{}, {url:'https://example.supabase.co',key:'sb_publishable_test',fetcher:async()=>({ok:false})}));});
