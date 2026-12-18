import test from 'node:test';
import assert from 'node:assert/strict';
import {featuredGames} from '../api/market-games.js';

const event={date:'2026-12-20T01:00:00Z',competitions:[{competitors:[{homeAway:'home',team:{displayName:'Home'}},{homeAway:'away',team:{displayName:'Away'}}],broadcasts:[{market:'national',names:['CBS']}]}]};
test('select national broadcasts and ranked college games within Eastern dates',()=>{
 const days=['2026-12-19'];
 assert.equal(featuredGames('NBA',[event],days).length,1);
 const ranked=structuredClone(event);ranked.competitions[0].broadcasts=[];ranked.competitions[0].competitors[0].curatedRank={current:12};
 assert.equal(featuredGames('NCAAB',[ranked],days).length,1);
 assert.equal(featuredGames('NBA',[ranked],days).length,0);
 const streaming=structuredClone(event);streaming.competitions[0].broadcasts[0].names=['ESPN+'];
 assert.equal(featuredGames('NHL',[streaming],days).length,0);
 assert.equal(featuredGames('NBA',[event],['2026-12-20']).length,0);
 assert.throws(()=>featuredGames('NBA',null,days),/invalid_schedule/);
});
test('exposes valid scoreboard team colors without accepting invalid CSS',()=>{
 const colored=structuredClone(event);
 colored.competitions[0].competitors[0].team.color='007a33';
 colored.competitions[0].competitors[1].team.color='invalid';
 const [game]=featuredGames('NBA',[colored],['2026-12-19']);
 assert.equal(game.homeColor,'#007a33');assert.equal(game.awayColor,null);
});
