import test from 'node:test';
import assert from 'node:assert/strict';
import {newlyPublished,snapshotRows} from '../lib/publication-quotes.js';
test('capture only newly published selections and keep missing quotes explicit',()=>{
 const now=Date.parse('2026-12-18T17:00:00Z'),rows=[{id:'new',firstPublishedAt:new Date(now).toISOString()},{id:'old',firstPublishedAt:new Date(now-60000).toISOString()},{id:'missing'}];
 assert.deepEqual(newlyPublished(rows,now-1000,now),[rows[0]]);
 assert.equal(snapshotRows(rows.slice(0,2),[{pickId:'new',bookmaker:'draftkings',price:-110}],new Date(now).toISOString())[0].status,'available');
 assert.equal(snapshotRows(rows.slice(0,2),[],new Date(now).toISOString())[1].status,'unavailable');
});
