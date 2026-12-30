import test from 'node:test';
import assert from 'node:assert/strict';
import '../lib/ui-icons.js';
import '../lib/source-preferences.js';
import '../lib/handicapper-profiles.js';
import '../lib/sdna-ui.js';
import {choosePOTD} from '../lib/potd-history.mjs';

const now=Date.parse('2026-12-29T15:00:00Z');
const q={sport:'NCAAB',eventId:'fixture',home:'Florida State Seminoles',away:'Syracuse Orange',team:'under',market:'totals',line:153.5,price:-110,start:'2026-12-29T23:00:00Z',bookmaker:'fanduel'};
const data={history:[],pendingPicks:[]};
test('POTD persists existing evaluation counts without changing the selected market',()=>{
 const entry=choosePOTD(data,now,{quotes:[q]});
 assert.equal(entry.row.selection,'Under 153.5');
 assert.equal(entry.row.quotedPrice,-110);
 assert.deepEqual(entry.evaluation,{marketEvents:1,evaluated:1,eligible:1,liveEligible:1,ranked:1});
});
test('Hero shows names without diagnostic counts, preserves the performance card and supports older entries',()=>{
 const entry={...choosePOTD(data,now,{quotes:[q]}),outcome:'upcoming'};
 const settled={day:'2026-12-28',row:{...entry.row,quotedPrice:-110},outcome:'win'};
 const draw=e=>{
  const daily={innerHTML:'',querySelector:()=>null,querySelectorAll:()=>[]};
  globalThis.SignalDNA.render({data:{potdHistory:[settled,e]},today:'2026-12-29',daily,getQuotes:()=>[]});
  return daily.innerHTML;
 };
 const markup=draw(entry);
 assert.match(markup,/PICK OF THE DAY/);
 assert.match(markup,/class="potd-team-name">Florida State Seminoles/);
 assert.match(markup,/class="potd-team-name">Syracuse Orange/);
 assert.doesNotMatch(markup,/potd-analysis-count|candidate[s]? ranked|market game[s]?/);
 assert.match(markup,/potd-header-crosshair/);
 const old={...entry};delete old.evaluation;
 const legacy=draw(old);
 assert.doesNotMatch(legacy,/potd-analysis-count/);
 assert.equal(markup.slice(markup.indexOf('<section class="potd-performance-card"')),legacy.slice(legacy.indexOf('<section class="potd-performance-card"')));
});
