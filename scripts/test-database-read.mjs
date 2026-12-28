import test from 'node:test';
import assert from 'node:assert/strict';
import {buildIntelligence,mergeRegisteredSources,readPages} from '../api/intelligence.js';
test('Database result preserves stable IDs, settlement and pending status',()=>{
 const x=buildIntelligence([{id:'one',source:'Example',result:'win',updatedAt:'2026-01-01T00:00:00Z',quotedPriceRange:'[-110,-105]'},{id:'two',source:'Example',result:'pending',gameDate:'2026-01-02'}],[{id:'Example',name:'Example'}],[]);
 assert.equal(x.history[0].id,'one');assert.equal(x.history[0].result,'Win');assert.deepEqual(x.history[0].quotedPriceRange,[-110,-105]);assert.equal(x.pendingPicks[0].status,'pending');assert.equal(x.pendingPicks[0].result,undefined);
});
test('Read pagination and nonprivileged key',async()=>{
 const calls=[];const rows=await readPages('signal_published_picks',{order:'id.asc'},{url:'https://example.supabase.co',key:'sb_publishable_test',pageSize:2,fetcher:async(u,o)=>{calls.push([u.searchParams.get('offset'),o.headers]);return {ok:true,json:async()=>calls.length===1?[{id:'1'},{id:'2'}]:[{id:'3'}]}}});
 assert.deepEqual(rows.map(x=>x.id),['1','2','3']);assert.equal(calls[1][0],'2');assert.equal(calls[0][1].Authorization,undefined);
});
test('Read failure is not an empty successful snapshot',async()=>{await assert.rejects(readPages('sources',{}, {url:'https://example.supabase.co',key:'sb_publishable_test',fetcher:async()=>({ok:false})}));});
test('Registered sources are merged without replacing existing source identities',()=>{
 const existing=[{id:'The Daily Juice',name:'The Daily Juice',sport:'Multi-sport'}];
 const merged=mergeRegisteredSources(existing,[{id:'person:lucy-burdge',name:'Lucy Burdge',platform:'X',handle:'LucilleBurdge',profile_url:'https://x.com/LucilleBurdge',enabled:true},{id:'other',name:'Lucy Burdge',platform:'X',enabled:true},{id:'other-feed',name:'The Daily Juice',platform:'Podcast',enabled:true}]);
 assert.equal(merged.length,2);assert.equal(merged[0].id,'The Daily Juice');assert.deepEqual(merged[1],{id:'person:lucy-burdge',name:'Lucy Burdge',sport:'Multi-sport',url:'https://x.com/LucilleBurdge',status:'Registered public source',note:'',enabled:true,platform:'X',handle:'LucilleBurdge',kind:'person'});
});

test('Genuine pending bets appear in pendingPicks while discussion-only and duplicate rows stay in pendingVerification',()=>{
 const base={source:'Podcast',episodeGuid:'e',result:'pending',date:'2026-12-21',market:'player prop',selection:'Player over 51.5 rushing yards'};
 const picks=[{...base,id:'prop'},{...base,id:'dup'},{...base,id:'disc',market:'pick discussion',selection:'Some game discussion'},{...base,id:'old',date:'2026-11-01'},{...base,id:'side',market:'side',selection:'Iowa — side'},{...base,id:'later',date:'2026-12-17',gameDate:'2026-12-22'}];
 const data=buildIntelligence(picks,[],[{guid:'e'}],'2026-12-21');
 for(const rows of [data.pendingPicks,data.episodes[0].calls])assert.deepEqual(rows.map(r=>r.id),['later']);
 assert.equal(data.pendingVerification.find(r=>r.id==='old').verificationReason,'unmatched_schedule');
 assert.equal(data.pendingVerification.find(r=>r.id==='side').verificationReason,'missing_market');
 assert.deepEqual(data.pendingVerification.map(r=>[r.id,r.verificationReason]),[['prop','unmatched_schedule'],['dup','duplicate'],['disc','discussion_only'],['old','unmatched_schedule'],['side','missing_market']]);
});
