import test from 'node:test';
import assert from 'node:assert/strict';
import '../lib/ui-icons.js';
import '../lib/sdna-ui.js';
const now=Date.now(),start=new Date(now+3600000).toISOString(),observedAt=new Date(now-60000).toISOString();
const row={id:'potd-test',eventId:'test',sport:'NHL',team:'Detroit Red Wings',opponent:'Toronto Maple Leafs',selection:'Detroit Red Wings ML',market:'moneyline',line:null,startTime:start,independentPOTD:true};
const q=(bookmaker,price,ev)=>({bookmaker,price,line:null,sport:row.sport,market:'h2h',team:row.team,eventId:row.eventId,start,observedAt,estimatedEV:{book:bookmaker,price,line:null,observedAt,conditional:false,ev,conditionalEV:ev}});
const dk=q('draftkings',135,.0642),fd=q('fanduel',125,-.04);
function render({quotes=[dk,fd],outcome='upcoming',publication=null,pilot=false,pick=row}={}){
 const attrs={},details={open:false},crosshair={setAttribute:(k,v)=>{attrs[k]=v}};
 const daily={innerHTML:'',querySelector(sel){if(sel==='.potd-intelligence-details')return details;if(sel==='.potd-header-crosshair')return crosshair;return null},querySelectorAll(){return []}};
 globalThis.SignalDNA.render({data:{potdHistory:[{day:'2026-12-28',row:pick,items:[],outcome,intelligence:{score:86,rating:'Strong',publicationEV:publication,breakdown:{marketMovement:{available:true,points:25,weight:25}}}}]},today:'2026-12-28',daily,getQuotes:()=>quotes,pilot});
 return {html:daily.innerHTML,crosshair,details,attrs};
}
test('premium hero uses actual team artwork, score, price and EV',()=>{
 const {html}=render();
 assert.match(html,/potd-logo-matchup/);
 assert.match(html,/Detroit Red Wings/);assert.match(html,/Toronto Maple Leafs/);
 assert.match(html,/--potd-team:#[a-f0-9]{6};--potd-opponent:#[a-f0-9]{6}/i);
 assert.match(html,/--signal-score:86%/);assert.match(html,/<b>86<\/b><small>Strong<\/small>/);
 assert.match(html,/viewBox="0 0 104 104"/);assert.match(html,/potdRingGlow/);assert.doesNotMatch(html,/SIGNAL SCORE/);
 assert.match(html,/\+6\.42% est\. EV<small>Current price<\/small>/);
 assert.match(html,/Current estimate<\/span><b>\+6\.42% est\. EV · DraftKings \+135/);
 assert.equal((html.match(/BEST ODDS/g)||[]).length,1);
 assert.match(html,/DraftKings.*BEST ODDS/);
 assert.doesNotMatch(html,/Top 5%|Lock in Best Price/);
});
test('ties, stale or different prices/lines do not get best-odds badge',()=>{
 for(const quotes of [[dk,{...fd,price:135}],[dk,{...fd,stale:true}],[dk,{...fd,line:1.5}],[dk]]){
  assert.doesNotMatch(render({quotes}).html,/BEST ODDS/);
 }
});
test('current negative EV is red, historical estimate explicitly labeled',()=>{
 const negative=render({quotes:[q('draftkings',135,-.02),fd]}).html;
 assert.match(negative,/data-ev-tone="negative"/);
 const historical=render({quotes:[],publication:{...dk.estimatedEV,probability:.45}}).html;
 assert.match(historical,/\+6\.42% est\. EV<small>At pick<\/small>/);
 assert.match(historical,/EV at pick<\/span><b>\+6\.42% est\. EV · DraftKings \+135/);
 assert.doesNotMatch(historical,/potd-ev-current/);
});
test('crosshair opens details, breakdown is not visible in collapsed hero',()=>{
 const {html,crosshair,details,attrs}=render();
 assert.match(html,/<details class="potd-intelligence-details">/);
 assert.ok(html.indexOf('Market movement')>html.indexOf('<details class="potd-intelligence-details">'));
 crosshair.onclick();assert.equal(details.open,true);assert.equal(attrs['aria-expanded'],'true');
 crosshair.onclick();assert.equal(details.open,false);
});
test('administrator tiles preserve verified-slip payload and sportsbook identity',()=>{
 const {html}=render({pilot:true});
 assert.match(html,/data-potd-slip=/);assert.match(html,/data-slip-moneyline="true"/);
 assert.match(html,/\+135/);assert.match(html,/draftkings/);assert.match(html,/fanduel/);
});

test('POTD-only palette supplies league-scoped team colors including gold for Army',()=>{
 assert.equal(SignalUIIcons.potdTeamColor('NCAAF','Virginia Tech Hokies'),'#6a2c3e');
 assert.equal(SignalUIIcons.potdTeamColor('NCAAF','Army Black Knights'),'#d3bc8d');
 assert.equal(SignalUIIcons.potdTeamColor('NHL','Detroit Red Wings'),'#e30526');
 assert.equal(SignalUIIcons.potdTeamColor('NHL','Toronto Maple Leafs'),'#003e7e');
 assert.notEqual(SignalUIIcons.potdTeamColor('NFL','Detroit Lions'),SignalUIIcons.potdTeamColor('NHL','Detroit Red Wings'));
 const {html}=render({pick:{...row,sport:'NCAAF',team:'Virginia Tech Hokies',opponent:'Army Black Knights'}});
 assert.match(html,/--potd-team:#6a2c3e;--potd-opponent:#d3bc8d/);
});


test('dark team logo contrast is scoped to the POTD artwork, on either side',()=>{
 for(const [team,opponent] of [['Penn State Nittany Lions','Clemson Tigers'],['Clemson Tigers','Penn State Nittany Lions']]){
  const {html}=render({pick:{...row,sport:'NCAAF',team,opponent}});
  assert.match(html,/class="potd-team-slot potd-dark-logo"><span class="signal-team-art" title="Penn State Nittany Lions"/);
  assert.match(html,/class="potd-team-slot"><span class="signal-team-art" title="Clemson Tigers"/);
 }
});
