import test from 'node:test';import assert from 'node:assert/strict';
import {normalizeSharp,sharpRequest,intervalMinutes} from '../lib/market-intelligence.js';
const now=Date.parse('2026-12-15T19:00:00Z');
const row={sportsbook:'draftkings',league:'NFL',event_id:'e1',home_team:'Home',away_team:'Away',market_type:'point_spread',selection:'Home',line:-3,odds_american:-110,is_live:false,start_time:'2026-12-15T22:00:00Z',timestamp:'2026-12-15T18:59:00Z'};
test('normalize documented pregame row without invented data',()=>{const [q]=normalizeSharp([row],now);assert.equal(q.market,'spreads');assert.equal(q.bookmaker,'draftkings');assert.equal(q.line,-3);assert.equal(q.updated,row.timestamp)});
test('reject live, stale event, missing price, unsupported book and unknown market',()=>{for(const x of [{is_live:true},{start_time:'2026-12-14T00:00:00Z'},{odds_american:null},{sportsbook:'pinnacle'},{market_type:'unknown'}])assert.equal(normalizeSharp([{...row,...x}],now).length,0)});
test('request never includes secret',()=>{assert.equal(sharpRequest('NBA','fanduel').searchParams.get('sportsbook'),'fanduel');assert.throws(()=>sharpRequest('NBA','pinnacle'));assert.equal(intervalMinutes(7),120);assert.equal(intervalMinutes(8),30)});
