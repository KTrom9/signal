import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';import {feedArtwork,latestItem} from '../api/podcast-feeds.js';import '../lib/ui-icons.js';import '../lib/account-ui.js';
test('league-scoped identity, no ambiguous cross-league or combined matchup guesses',()=>{
 const ui=globalThis.SignalUIIcons;
 assert.equal(ui.team('NFL','BUF').name,'Buffalo Bills');assert.equal(ui.team('NBA','WAS').name,'Washington Wizards');assert.equal(ui.team('NHL','MTL').name,'Montreal Canadiens');assert.equal(ui.team('MLB','DET').name,'Detroit Tigers');assert.equal(ui.team('NCAAF','North Texas Mean Green').id,'249');
 assert.equal(ui.team('NFL','LA'),null);assert.equal(ui.team('NFL','MIN–NE'),null);assert.equal(ui.team('NBA','Los Angeles'),null);assert.equal(ui.team('NCAAF','Miami'),null);
 assert.match(ui.teamBadge('NFL','BUF'),/signal-identity-fallback/);assert.doesNotMatch(ui.avatar('Unknown','UN'),/<img/);
});
test('use only channel artwork with HTTPS and retain a real thumbnail fallback',()=>{
 const channel='<rss><channel><itunes:image href="https://example.com/show.jpg?a=1&amp;b=2"/><item id="1"><itunes:image href="https://example.com/episode.jpg"/><title>Latest</title><pubDate>Wed, 16 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>';
 assert.equal(feedArtwork(channel),'https://example.com/show.jpg?a=1&b=2');assert.equal(latestItem(channel).title,'Latest');assert.equal(feedArtwork('<channel><image><url>https://example.com/fallback.png</url></image></channel>'),'https://example.com/fallback.png');
 assert.equal(feedArtwork('<channel><item id="1"><itunes:image href="https://example.com/episode.jpg"/></item></channel>'),null);assert.equal(feedArtwork('<channel><itunes:image href="http://example.com/x.png"/></channel>'),null);assert.equal(feedArtwork('<channel><itunes:image href="https://user:password@example.com/x.png"/></channel>'),null);
 const u=globalThis.SignalUIIcons;u.setFeedArt([{source:'Show',status:'ok',artwork:'https://example.com/show.jpg'},{source:'Bad',status:'ok',artwork:'javascript:alert(1)'}]);assert.match(u.sourceBadge('Show'),/https:\/\/example.com\/show.jpg/);assert.doesNotMatch(u.sourceBadge('Bad'),/<img/);assert.doesNotMatch(u.avatar('Unknown','UN'),/<img/);u.setFeedArt([]);
});
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.dataset={};this.listeners={};this.textContent='';this.innerHTML=''}
 append(...els){this.children.push(...els)}replaceChildren(){this.children=[]}setAttribute(k,v){this.attrs[k]=String(v)}addEventListener(k,v){this.listeners[k]=v}querySelector(tag){return this.children.find(x=>x.tag===tag)}
 getScreenCTM(){return {inverse:()=>null}}createSVGPoint(){return {matrixTransform(){return this}}}
}
const textTree=el=>[el.textContent,...el.children.map(textTree)].join(' ');
test('account dashboard uses saved IDs only and current delayed quote data',async()=>{
 const nodes=new Map(),get=id=>{if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id)},original={document:globalThis.document,window:globalThis.window,fetch:globalThis.fetch};
 globalThis.document={getElementById:get,createElement:t=>new Element(t),addEventListener(){}};globalThis.window={addEventListener(){}};globalThis.fetch=async()=>new Response(JSON.stringify({signedIn:true,googleEnabled:true,userId:'owner',profile:{name:'Tester',role:'user'},preferences:{followed:[]},saved:['p','r','not-published']}),{status:200});
 try{
  const data={dataSource:'supabase',history:[{id:'r',selection:'Bills -3',sport:'NFL',team:'Buffalo Bills',source:'Show',result:'Win',score:21,opponentScore:17,date:'2026-12-01'},{id:'someone-else',selection:'Unsaved private item',result:'Win'}],pendingPicks:[{id:'p',selection:'Celtics +2',source:'Show',sport:'NBA',team:'Boston Celtics',date:'2026-12-02',quotedPrice:-110,reportedUnits:1}]};
  const source={getGuestPreferences:()=>({followed:[]}),setAccountPreferences(){}};
  globalThis.mountSignalAccount(source,{getData:()=>data,redraw(){},navigate(){},grade:x=>x.result,metrics:rows=>({n:rows.length,w:rows.length,l:0,p:0,rate:100,u:.91}),resultDate:x=>x.date||'',getQuotes:x=>x.id==='p'?[{bookmaker:'draftkings',price:-105,line:2}]:[]});
  await new Promise(setImmediate);const output=textTree(get('mySignalContent'));assert.match(output,/Tester/);assert.match(output,/Saved signals/);assert.match(output,/Celtics \+2/);assert.match(output,/Bills -3/);assert.match(output,/-105/);assert.match(output,/not in the current snapshot/);assert.doesNotMatch(output,/Unsaved private item/);assert.doesNotMatch(output,/Following ·/);
 }finally{Object.assign(globalThis,original)}
});
test('date scrubber keeps a selected recorded date across refresh and exposes exact values',()=>{
 const source=readFileSync(new URL('../index.html',import.meta.url),'utf8');const code=source.slice(source.indexOf('function attachSignalChartScrubber'),source.indexOf('function drawChart'));
 const document={createElement:t=>new Element(t),createElementNS:(_,t)=>new Element(t)};const attach=new Function('document',code+';return attachSignalChartScrubber;')(document);
 const root=new Element('div'),svg=new Element('svg');root.append(svg);
 const points=[{x:10,y:5,date:'Dec 1',value:'+1u',detail:'1 graded'},{x:20,y:9,date:'Dec 2',value:'—',detail:'No graded data'},{x:30,y:10,date:'Dec 3',value:'-1u',detail:'1 graded'}];attach(root,points,{label:'Explore dates',top:0,bottom:20});
 let range=root.children[1].children[0].children[0],out=root.children[1].children[2];assert.equal(range.value,'2');range.value='1';range.listeners.input();assert.equal(out.children[0].textContent,'Dec 2');assert.equal(out.children[1].textContent,'—');assert.equal(root.dataset.signalChartPoint,'Dec 2');
 root.replaceChildren();root.append(new Element('svg'));attach(root,points,{label:'Explore dates',top:0,bottom:20});range=root.children[1].children[0].children[0];assert.equal(range.value,'1');
});
