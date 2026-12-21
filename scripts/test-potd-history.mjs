import test from 'node:test';import assert from 'node:assert/strict';
import {choosePOTD,readPOTDs,gradePOTDs} from '../lib/potd-history.mjs';
const now=Date.parse('2026-12-20T15:00:00Z');
const pick={id:'one',source:'The Daily Juice',sourceUrl:'https://example.com/picks',selection:'Detroit Lions +4.5',team:'Detroit Lions',opponent:'Minnesota Vikings',sport:'NFL',market:'spread',line:4.5,quotedPrice:-110,startTime:'2026-12-20T21:00:00Z',handicapper:'Matt Perrault',attributionVerified:true,selectionVerified:true};
test('POTD designation freezes original pick, survives start, settlement and day rollover, then archives once a new pick enters',async()=>{
 let entries=null,writes=0;const path='signal/potd/preview.json';
 const get=async p=>{assert.equal(p,path);return entries?{statusCode:200,blob:{etag:'v'+writes},stream:new Response(JSON.stringify(entries)).body}:null};
 const put=async(p,body,opts)=>{assert.equal(p,path);if(entries)assert.equal(opts.ifMatch,'v'+writes);entries=JSON.parse(body);writes++};
 const read=(data,clock)=>readPOTDs({data,now:clock,get,put,path});
 const initial={pendingPicks:[pick],history:[]};
 assert.equal(choosePOTD(initial,now).row.id,'one');
 let out=await read(initial,now);assert.equal(out[0].outcome,'upcoming');assert.equal(writes,1);
 out=await read({pendingPicks:[{...pick,id:'other',selection:'different'}]},now+1000);assert.equal(out[0].row.id,'one');assert.equal(writes,1);
 out=await read(initial,Date.parse('2026-12-20T22:00:00Z'));assert.equal(out[0].outcome,'awaiting');
 const settled={...pick,result:'Win'};
 out=await read({pendingPicks:[],history:[settled]},Date.parse('2026-12-21T15:00:00Z'));assert.equal(out[0].outcome,'win');assert.equal(out[0].row.quotedPrice,-110);assert.equal(writes,1);
 const next={...pick,id:'two',startTime:'2026-12-21T21:00:00Z'};
 out=await read({pendingPicks:[next],history:[settled]},Date.parse('2026-12-21T16:00:00Z'));assert.equal(out.length,2);assert.equal(out[1].row.id,'two');assert.equal(writes,2);assert.equal(globalThis.SignalDNA.potdRecord(out),'1–0–0 · 100.0% wins');
 assert.match(globalThis.SignalDNA.potdArchive(out),/POTD history/);
});
test('no backfilled or invented designation for already-started picks',()=>{
 assert.equal(choosePOTD({pendingPicks:[pick]},Date.parse('2026-12-20T22:00:00Z')),null);
 assert.equal(choosePOTD({history:[{...pick,result:'Win'}]},now),null);
});
