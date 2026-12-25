import test from 'node:test';
import assert from 'node:assert/strict';
import {settleIndependentPOTD} from '../lib/potd-settlement.mjs';

const row={
 independentPOTD:true,
 sport:'NFL',
 team:'Detroit Lions',
 opponent:'Minnesota Vikings',
 startTime:'2026-12-25T21:00:00Z',
 market:'spread',
 line:-3
};

const game={
 sport:'NFL',
 home:'Detroit Lions',
 away:'Minnesota Vikings',
 start:row.startTime,
 homeScore:27,
 awayScore:20,
 espnEventId:'123',
 scoreUrl:'https://www.espn.com/nfl/game/_/gameId/123'
};

test('independent spread win',()=>{
 assert.equal(settleIndependentPOTD(row,[game]).result,'win');
});

test('independent spread loss',()=>{
 assert.equal(settleIndependentPOTD({...row,line:-8},[game]).result,'loss');
});

test('independent spread push',()=>{
 assert.equal(settleIndependentPOTD({...row,line:-7},[game]).result,'push');
});

test('independent moneyline',()=>{
 assert.equal(settleIndependentPOTD({...row,market:'moneyline'},[game]).result,'win');
});

test('independent over and under',()=>{
 for(const direction of ['over','under']){
  const result=settleIndependentPOTD({
   ...row,market:'total',line:45.5,direction
  },[game]);

  assert.equal(result.result,direction==='over'?'win':'loss');
 }
});

test('missing final scores remain ungraded',()=>{
 assert.equal(settleIndependentPOTD(row,[
  {...game,homeScore:null}
 ]),null);
});

test('ambiguous games remain ungraded',()=>{
 assert.equal(settleIndependentPOTD(row,[game,game]),null);
});
