import test from 'node:test';
import assert from 'node:assert/strict';
import '../lib/ui-icons.js';
import '../lib/source-preferences.js';
import '../lib/handicapper-profiles.js';
import '../lib/sdna-ui.js';
const row={id:'fixture',sport:'NCAAB',team:'Florida State Seminoles',opponent:'Syracuse Orange',market:'total',direction:'under',selection:'Under 153.5',line:153.5,startTime:'2026-12-29T23:00:00Z',source:'Signal'};
const entry=(outcome,quotedPrice,intelligence)=>({day:'2026-12-29',outcome,row:{...row,quotedPrice},intelligence});
const draw=entries=>{
 const daily={innerHTML:'',querySelector:()=>null,querySelectorAll:()=>[]};
 globalThis.SignalDNA.render({data:{potdHistory:entries},today:'2026-12-29',daily,getQuotes:()=>[]});
 return daily.innerHTML;
};
test('flat-unit performance includes missing-price losses and pushes without inventing odds',()=>{
 const ui=draw([entry('win',150),entry('loss',null),entry('push',null)]);
 assert.match(ui,/<b>\+0\.50u<\/b><span>Profit/);
 assert.match(ui,/<b>\+16\.7%<\/b><span>ROI/);
 assert.doesNotMatch(ui,/estimated at −110/);
});
test('missing winner prices have a transparent -110 simulation, record stays real',()=>{
 const ui=draw([entry('win',null),entry('loss',null),entry('win',null),entry('win',-115),entry('win',-108),entry('loss',-111),entry('loss',-106)]);
 assert.match(ui,/<b>4–3–0<\/b>/);
 assert.match(ui,/<b>\+0\.61u<\/b><span>Est\. Profit/);
 assert.match(ui,/<b>\+8\.8%<\/b><span>Est\. ROI/);
 assert.doesNotMatch(ui,/potd-performance-method|potd-price-assumption/);
 assert.match(ui,/<h3>POTD Performance<\/h3><span class="potd-unit-label">1u \/ pick/);
 assert.equal((ui.match(/data-potd-detail="[^"]*winning price estimated at −110/g)||[]).length,2);
 assert.equal((ui.match(/data-return-tone="positive"/g)||[]).length,2);
});
test('known publication price is preferred to any simulation',()=>{
 const ui=draw([entry('win',null,{publicationEV:{price:120}})]);
 assert.match(ui,/<b>\+1\.20u<\/b><span>Profit/);
 assert.doesNotMatch(ui,/estimated at −110/);
});
test('POTD estimated value clearly identifies the publication snapshot',()=>{
 const ui=draw([entry('upcoming',-110,{score:61,rating:'MODERATE',publicationEV:{ev:-.0413,conditionalEV:-.0413,price:-110,book:'fanduel',probability:.502,conditional:false}})]);
 assert.match(ui,/-4\.13% est\. EV<small>At pick<\/small>/);
 assert.match(ui,/EV at pick<\/span><b>-4\.13% est\. EV · FanDuel -110/);
 assert.doesNotMatch(ui,/· Pub\./);
});


test('negative returns have a separately themed tone and no false estimated label',()=>{
 const ui=draw([entry('loss',-110),entry('loss',null)]);
 assert.equal((ui.match(/data-return-tone="negative"/g)||[]).length,2);
 assert.match(ui,/<b>-2\.00u<\/b><span>Profit/);
 assert.doesNotMatch(ui,/Est\. Profit/);
});


test('performance card hides aggregate EV without losing actual ROI or individual EV history',()=>{
 const ui=draw([entry('win',-110,{publicationEV:{ev:-.0413,conditionalEV:-.0413,decimalOdds:1+100/110,price:-110,book:'fanduel',probability:.502,conditional:false}})]);
 const performance=ui.slice(ui.indexOf('<section class="potd-performance-card"'));
 assert.doesNotMatch(performance,/Estimated EV \/ ROI/);
 assert.match(performance,/<b>\+90\.9%<\/b><span>ROI/);
 assert.match(performance,/data-potd-detail="[^"]*-4\.13% est\. EV/);
});
