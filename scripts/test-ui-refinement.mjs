import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';import feedHandler,{activeFeeds,feedArtwork,latestItem} from '../api/podcast-feeds.js';import '../lib/ui-icons.js';import '../lib/account-ui.js';import '../lib/source-preferences.js';import '../lib/handicapper-profiles.js';
test('league-scoped identity, no ambiguous cross-league or combined matchup guesses',()=>{
 const ui=globalThis.SignalUIIcons;
 assert.equal(ui.team('NFL','BUF').name,'Buffalo Bills');assert.equal(ui.team('NBA','WAS').name,'Washington Wizards');assert.equal(ui.team('NHL','MTL').name,'Montreal Canadiens');assert.equal(ui.team('MLB','DET').name,'Detroit Tigers');assert.equal(ui.team('NCAAF','North Texas Mean Green').id,'249');
 assert.equal(ui.team('NFL','LA'),null);assert.equal(ui.team('NFL','MIN–NE'),null);assert.equal(ui.team('NBA','Los Angeles'),null);assert.equal(ui.team('NCAAF','Miami').id,'2390');
 assert.match(ui.teamBadge('NFL','BUF'),/signal-identity-fallback/);assert.doesNotMatch(ui.avatar('Unknown','UN'),/<img/);
});
test('league logos are shared across sport filters with a readable fallback',()=>{
 const ui=globalThis.SignalUIIcons;
 for(const name of ['NFL','NBA','NHL','MLB','NCAAF','NCAAB']){
  const logo=ui.league(name);
  assert.match(logo,/class="signal-league-icon" aria-hidden="true"/);
  assert.match(logo,/class="signal-identity-fallback"/);
  assert.match(logo,/<img class="signal-identity-image"/);
 }
 assert.equal(ui.league('unknown'),'');
});
test('NCAAB Texas State and Western Michigan resolve ESPN team artwork',()=>{
 const u=globalThis.SignalUIIcons;
 assert.equal(u.team('NCAAB','Texas State Bobcats').id,'326');
 assert.equal(u.team('NCAAB','Texas State').id,'326');
 assert.equal(u.team('NCAAB','Western Michigan Broncos').id,'2711');
 assert.match(u.teamBadge('NCAAB','Texas State Bobcats'),/teamlogos\/ncaa\/500\/326\.png/);
 assert.match(u.teamBadge('NCAAB','Western Michigan Broncos'),/teamlogos\/ncaa\/500\/2711\.png/);
});
test('use only channel artwork with HTTPS and retain a real thumbnail fallback',()=>{
 const channel='<rss><channel><itunes:image href="https://example.com/show.jpg?a=1&amp;b=2"/><item id="1"><itunes:image href="https://example.com/episode.jpg"/><title>Latest</title><pubDate>Wed, 16 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>';
 assert.equal(feedArtwork(channel),'https://example.com/show.jpg?a=1&b=2');assert.equal(latestItem(channel).title,'Latest');assert.equal(feedArtwork('<channel><image><url>https://example.com/fallback.png</url></image></channel>'),'https://example.com/fallback.png');
 assert.equal(feedArtwork('<channel><item id="1"><itunes:image href="https://example.com/episode.jpg"/></item></channel>'),null);assert.equal(feedArtwork('<channel><itunes:image href="http://example.com/x.png"/></channel>'),null);assert.equal(feedArtwork('<channel><itunes:image href="https://user:password@example.com/x.png"/></channel>'),null);
 const u=globalThis.SignalUIIcons;u.setFeedArt([{source:'Show',status:'ok',artwork:'https://example.com/show.jpg'},{source:'Bad',status:'ok',artwork:'javascript:alert(1)'}]);assert.match(u.sourceBadge('Show'),/https:\/\/example.com\/show.jpg/);assert.doesNotMatch(u.sourceBadge('Bad'),/<img/);assert.doesNotMatch(u.avatar('Unknown','UN'),/<img/);u.setFeedArt([]);
});
test('affected shows expose official feed artwork',async()=>{
 const original=globalThis.fetch,requests=[];
 globalThis.fetch=async url=>{
  requests.push(url);
  if(String(url).includes('/rest/v1/signal_retrieval_sources'))return Response.json([{display_name:'Sports Gambling Podcast',feed_url:'https://feeds.simplecast.com/MqvHchJZ'},{display_name:'Big Bets On Campus',feed_url:'https://example.com/big-bets.xml'}]);
  return new Response('<rss><channel><itunes:image href="https://example.com/show.jpg"/><item><title>Episode</title><pubDate>Wed, 16 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>');
 };
 try{let body;const res={setHeader(){},status(){return this},json(value){body=value;return this}};await feedHandler({method:'GET'},res);
  for(const name of ['Sports Gambling Podcast','Big Bets On Campus'])assert.equal(body.feeds.find(f=>f.source===name)?.artwork,'https://example.com/show.jpg');
  assert.ok(requests.includes('https://feeds.simplecast.com/MqvHchJZ'));
 }finally{globalThis.fetch=original}
});
test('feed monitoring uses only enabled registry sources',async()=>{
 const requests=[];
 const rows=await activeFeeds(async url=>{requests.push(String(url));return Response.json([{display_name:'Active Show',feed_url:'https://example.com/active.xml'},{display_name:'Bad URL',feed_url:'http://example.com/feed'}])},{SIGNAL_SUPABASE_URL:'https://example.supabase.co',SIGNAL_SUPABASE_PUBLISHABLE_KEY:'publishable'});
 assert.deepEqual(rows,[{source:'Active Show',url:'https://example.com/active.xml'}]);
 assert.match(requests[0],/platform=eq.Podcast/);assert.match(requests[0],/enabled=eq.true/);
});
test('personality portraits fall back to their show artwork and then initials on image error',()=>{
 const handlers={},root={document:{addEventListener:(type,fn)=>{handlers[type]=fn}}};
 new Function('globalThis',readFileSync(new URL('../lib/ui-icons.js',import.meta.url),'utf8'))(root);
 root.SignalUIIcons.setFeedArt([{source:'Show',status:'ok',artwork:'https://example.com/show.jpg'}]);
 assert.match(root.SignalUIIcons.avatar('Sean Green','SG','source-avatar','Show'),/src="https:\/\/example.com\/show.jpg"/);
 assert.match(root.SignalUIIcons.avatar('Simon Hunter','SH','source-avatar','Show'),/data-fallback-src="https:\/\/example.com\/show.jpg"/);
 const img={matches:()=>true,dataset:{fallbackSrc:'https://example.com/show.jpg'},src:'portrait',hidden:false};
 handlers.error({target:img});assert.equal(img.src,'https://example.com/show.jpg');assert.equal(img.hidden,false);
 handlers.error({target:img});assert.equal(img.hidden,true);
});
test('pick explanations remain available without crowding the card',()=>{
 const html=readFileSync(new URL('../index.html',import.meta.url),'utf8'),code=html.slice(html.indexOf('function whyDetails('),html.indexOf('function pickCard('));
 const why=new Function('e',code+';return whyDetails;')(s=>String(s).replace(/</g,'&lt;'));
 assert.equal(why('',"reference-quote"),'');
 assert.match(why('A < B',"reference-quote"),/<details class="signal-pick-why"><summary>Why this pick<\/summary><div class="reference-quote">A &lt; B<\/div><\/details>/);
});
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.dataset={};this.style={setProperty:(k,v)=>{this.style[k]=v}};this.listeners={};this.textContent='';this.innerHTML=''}
 append(...els){this.children.push(...els)}replaceChildren(){this.children=[]}setAttribute(k,v){this.attrs[k]=String(v)}addEventListener(k,v){this.listeners[k]=v}querySelector(tag){return this.children.find(x=>x.tag===tag)}
 getScreenCTM(){return {inverse:()=>null}}createSVGPoint(){return {matrixTransform(){return this}}}
}
const textTree=el=>[el.textContent,...el.children.map(textTree)].join(' ');
test('account profile keeps avatar, provider, counts and saved ownership consistent',async()=>{
 const nodes=new Map(),get=id=>{if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id)},original={document:globalThis.document,window:globalThis.window,fetch:globalThis.fetch};
 globalThis.document={getElementById:get,createElement:t=>new Element(t),addEventListener(){}};globalThis.window={addEventListener(){}};globalThis.fetch=async()=>new Response(JSON.stringify({signedIn:true,googleEnabled:true,userId:'owner',profile:{name:'Tester Person',email:'tester@example.com',avatarUrl:'https://example.com/avatar.png',provider:'google',role:'user'},preferences:{followed:['person:one']},saved:['p','r','not-published']}),{status:200});
 try{
  const data={dataSource:'supabase',history:[{id:'r',selection:'Bills -3',sport:'NFL',team:'Buffalo Bills',source:'Show',result:'Win',score:21,opponentScore:17,date:'2026-12-01'},{id:'someone-else',selection:'Unsaved private item',result:'Win'}],pendingPicks:[{id:'p',selection:'Celtics +2',source:'Show',sport:'NBA',team:'Boston Celtics',date:'2026-12-02',quotedPrice:-110,reportedUnits:1}]};
  const source={getGuestPreferences:()=>({followed:[]}),getPreferences:()=>({followed:['person:one']}),setAccountPreferences(){}};
  const priorPreferences=globalThis.SignalSourcePreferences;globalThis.SignalSourcePreferences={list:()=>[{id:'person:one',kind:'person'}],enabled:prefs=>prefs.followed.includes('person:one')};
  globalThis.mountSignalAccount(source,{getData:()=>data,redraw(){},navigate(){},grade:x=>x.result,metrics:rows=>({n:rows.length,w:rows.length,l:0,p:0,rate:100,u:.91}),resultDate:x=>x.date||'',getQuotes:x=>x.id==='p'?[{bookmaker:'draftkings',price:-105,line:2}]:[]});
  await new Promise(setImmediate);const output=textTree(get('mySignalContent'));assert.match(output,/Tester Person/);assert.match(output,/tester@example.com/);assert.match(output,/Google/);assert.match(output,/1 Following personalities/);assert.match(output,/3 Saved Signals/);assert.match(output,/Account information/);assert.match(output,/Manage following/);assert.match(output,/Version 0.2.0/);assert.doesNotMatch(output,/Celtics \+2/);assert.doesNotMatch(output,/Unsaved private item/);assert.doesNotMatch(output,/Reported stake/);
  const headerAvatar=get('signalHeaderAccount').children[0],profileAvatar=get('mySignalContent').children[0].children[0];assert.equal(headerAvatar.children[1].src,'https://example.com/avatar.png');assert.equal(profileAvatar.children[1].src,'https://example.com/avatar.png');assert.match(headerAvatar.children[1].referrerPolicy,/no-referrer/);assert.match(get('mySignalContent').children[2].children[1].children[0].children[1].textContent,/Google/);
  headerAvatar.children[1].onerror();assert.equal(headerAvatar.children[1].hidden,true);assert.equal(headerAvatar.children[0].textContent,'TP');
  await get('mySignalLogout').onclick();assert.match(textTree(get('mySignalContent')),/Make SignalCue yours/);assert.equal(get('mySignalLogout').hidden,true);
  globalThis.SignalSourcePreferences=priorPreferences;
 }finally{Object.assign(globalThis,original)}
});
test('date scrubber keeps a selected recorded date across refresh and exposes exact values',()=>{
 const source=readFileSync(new URL('../index.html',import.meta.url),'utf8');const code=source.slice(source.indexOf('function attachSignalChartScrubber'),source.indexOf('function drawChart'));
 const document={createElement:t=>new Element(t),createElementNS:(_,t)=>new Element(t)};const attach=new Function('document',code+';return attachSignalChartScrubber;')(document);
 const root=new Element('div'),svg=new Element('svg');root.append(svg);
 const points=[{x:10,y:5,date:'Dec 1',value:'+1u',detail:'1 graded'},{x:20,y:9,date:'Dec 2',value:'—',detail:'No graded data'},{x:30,y:10,date:'Dec 3',value:'-1u',detail:'1 graded'}];attach(root,points,{label:'Explore dates',top:0,bottom:20});
 let range=root.children[1].children[0].children[0],out=root.children[1].children[2];assert.equal(range.value,'2');assert.equal(range.style['--signal-chart-progress'],'100%');range.value='1';range.listeners.input();assert.equal(range.style['--signal-chart-progress'],'50%');assert.equal(out.children[0].textContent,'Dec 2');assert.equal(out.children[1].textContent,'—');assert.equal(root.dataset.signalChartPoint,'Dec 2');
 root.replaceChildren();root.append(new Element('svg'));attach(root,points,{label:'Explore dates',top:0,bottom:20});range=root.children[1].children[0].children[0];assert.equal(range.value,'1');
});

test("Market splits require exact published pick or event linkage and valid percentages",()=>{
 const source=readFileSync(new URL("../index.html",import.meta.url),"utf8"),code=source.slice(source.indexOf("function signalMatchedSplits"),source.indexOf("let quotes=[]"));
 const match=new Function(code+";return signalMatchedSplits;")(),p={id:"pick-1",eventId:"event-1"};
 const rows=[{pickId:"pick-1",eventId:"event-1",market:"Spread",selection:"BUF",tickets:40,handle:60},{eventId:"event-1",market:"Total",selection:"Over",tickets:50,handle:50},{pickId:"pick-1",eventId:"unrelated",market:"Spread",selection:"BUF",tickets:45,handle:40},{eventId:"unrelated",market:"Spread",selection:"BUF",tickets:40,handle:60},{eventId:"event-1",market:"Spread",selection:"BUF",tickets:110,handle:60},{game:"Buffalo Bills @ Chicago Bears",market:"Spread",selection:"BUF",tickets:40,handle:60}];
 const data={dataSource:"supabase",marketSplitsSource:"database",splits:rows};
 assert.deepEqual(match(data,p),rows.slice(0,2));assert.deepEqual(match({...data,marketSplitsSource:"archive"},p),[]);assert.deepEqual(match({...data,dataSource:"fallback"},p),[]);assert.deepEqual(match(data,null),[]);
});
test("Source cards retain an attributed miniature trend and open a dedicated identity",()=>{
 const nodes=new Map(),get=id=>{if(!nodes.has(id)){const el=new Element("div");el.value="all";el.querySelectorAll=()=>[];nodes.set(id,el)}return nodes.get(id)},original={document:globalThis.document,window:globalThis.window,SignalSourcePreferences:globalThis.SignalSourcePreferences,SignalProfiles:globalThis.SignalProfiles,mountSignalSources:globalThis.mountSignalSources};
 const person={id:"person:test",name:"Tester",kind:"person",feed:"Show",detail:"Show",sports:["NFL"],mark:"T",url:"https://example.com/show",active:true};
 globalThis.document={getElementById:get,querySelectorAll:()=>[],addEventListener(){}};globalThis.window={localStorage:{getItem(){return null},setItem(){}},addEventListener(){}};
 globalThis.SignalSourcePreferences={read:()=>({followed:[]}),cards:()=>[person],enabled:()=>true,filter:rows=>rows};
 const dates=Array.from({length:14},(_,i)=>"2026-12-"+String(i+1).padStart(2,"0")),trend={values:[0,...Array(13).fill(0),2],dates,direction:"up",net:2,n:2,w:2,l:0,p:0};
 globalThis.SignalProfiles={collect:()=>[],cardTrend:()=>({trend,scope:"show"}),isPodcastFailure:original.SignalProfiles.isPodcastFailure};
 try{
  new Function(readFileSync(new URL("../lib/sources-ui.js",import.meta.url),"utf8"))();
  globalThis.SignalUIIcons.setFeedArt([{source:"Show",status:"ok",artwork:"https://example.com/show.jpg"}]);
  const ui=globalThis.mountSignalSources(),data={history:[]},feed={feeds:[{source:"Show",status:"ok",latest:{title:"Latest real episode",publishedAt:"2026-12-16T13:00:00Z"}}]};
  ui.render(data,feed,()=>({n:0}),x=>x.w+"–"+x.l);
  const root=get("sourcelist"),html=root.innerHTML;
  assert.match(html,/src="https:\/\/example.com\/show.jpg"/);assert.match(html,/No individual graded results/);assert.match(html,/14D · Show-level/);assert.match(html,/class="source-summary-trend"/);assert.match(html,/signal-chart-line signal-chart-tone-green/);assert.match(html,/signal-chart-halo signal-chart-tone-green/);assert.match(html,/vector-effect="non-scaling-stroke"/);assert.match(html,/data-profile-id="person:test"/);assert.match(html,/role="link"/);assert.doesNotMatch(html,/signal-source-detail/);
  globalThis.SignalSourcePreferences.cards=()=>[person,{...person,id:"person:second",name:"Second Host",mark:"SH"}];
  globalThis.SignalProfiles.podcastStatus=()=>({status:"partial",message:"Ambiguous commentary awaiting review"});
  ui.render(data,feed,()=>({n:0}),x=>x.w+"–"+x.l);
  assert.doesNotMatch(root.innerHTML,/Ambiguous commentary awaiting review/);
  globalThis.SignalProfiles.podcastStatus=()=>({status:"feed_unavailable",message:"Daily episode retrieval needs attention"});
  ui.render(data,feed,()=>({n:0}),x=>x.w+"–"+x.l);
  assert.match(root.innerHTML,/data-show-group="Show"/);assert.match(root.innerHTML,/Tester · Second Host/);
  assert.match(root.innerHTML,/Daily episode retrieval needs attention/);assert.match(root.innerHTML,/No show results yet/);
  assert.match(root.innerHTML,/data-follow-id="person:test"/);assert.match(root.innerHTML,/data-follow-id="person:second"/);

 }finally{globalThis.SignalUIIcons.setFeedArt([]);Object.assign(globalThis,original)}
});

test("Signals ranks verified performers above unranked cards and period controls refresh the leaderboard",()=>{
 const nodes=new Map(),get=id=>{if(!nodes.has(id)){const el=new Element("div");el.value="all";el.querySelectorAll=()=>[];nodes.set(id,el)}return nodes.get(id)};
 const original={document:globalThis.document,window:globalThis.window,SignalSourcePreferences:globalThis.SignalSourcePreferences,SignalProfiles:globalThis.SignalProfiles,mountSignalSources:globalThis.mountSignalSources};
 const people=["First Host","Second Host","Third Host","Unranked Host"].map((name,index)=>({id:"person:"+index,name,kind:"person",feed:"Show",detail:"Show",sports:["NFL"],platforms:["Podcast"],mark:name.slice(0,1),active:true}));
 let requestedPeriod,visible=people,opened;
 globalThis.document={getElementById:get,querySelectorAll:()=>[],addEventListener(){}};
 globalThis.window={localStorage:{getItem(){return null},setItem(){}},addEventListener(){}};
 globalThis.SignalSourcePreferences={read:()=>({followed:[]}),cards:()=>people,enabled:()=>true,filter:()=>visible};
 globalThis.SignalProfiles={collect:()=>[],cardTrend:()=>({trend:null,scope:"none"}),isPodcastFailure:original.SignalProfiles.isPodcastFailure,leaderboard:(_data,_grade,period)=>{requestedPeriod=period;return [{id:"person:1",name:"Second Host",feed:"Show",entries:5,w:4,l:1,p:0,rate:80,net:2.64},{id:"person:0",name:"First Host",feed:"Show",entries:4,w:3,l:1,p:0,rate:75,net:1.73},{id:"person:2",name:"Third Host",feed:"Show",entries:3,w:2,l:1,p:0,rate:66.7,net:.82}].map(p=>({...p,trend:{from:period==="7"?"2026-12-11":"2026-11-18",to:"2026-12-17",points:[{date:period==="7"?"2026-12-11":"2026-11-18",net:0},{date:"2026-12-17",net:p.net}]}}))}};
 try{
  globalThis.SignalUIIcons.setFeedArt([{source:"Show",status:"ok",artwork:"https://example.com/show.jpg"}]);
  new Function(readFileSync(new URL("../lib/sources-ui.js",import.meta.url),"utf8"))();
  const ui=globalThis.mountSignalSources(()=>{},id=>{opened=id},()=> "Win");
  ui.render({history:[]},{feeds:[]},()=>({n:0,w:0,l:0,p:0,u:0}),()=> "0–0");
  const html=get("sourceLeaderboard").innerHTML,sourceHtml=get("sourcelist").innerHTML;
  assert.match(html,/Top performers/);assert.match(html,/5 verified graded picks/);assert.match(html,/data-leader-profile="person:1" aria-label="View profile for Second Host"/);
  assert.ok(html.indexOf("signal-leader-place-1")<html.indexOf("signal-leader-place-2"));assert.ok(html.indexOf("signal-leader-place-2")<html.indexOf("signal-leader-place-3"));assert.equal((html.match(/src="https:\/\/example.com\/show.jpg"/g)||[]).length,3);
  assert.equal((html.match(/class="signal-leader-line"/g)||[]).length,3);assert.match(html,/Second Host, cumulative simulated units from 2026-11-18 to 2026-12-17, ending \+2\.64u/);
  assert.match(html,/points="4\.0,36\.0 116\.0,6\.0"/);
  assert.ok(sourceHtml.indexOf("Second Host")<sourceHtml.indexOf("First Host"));assert.ok(sourceHtml.indexOf("First Host")<sourceHtml.indexOf("Third Host"));assert.ok(sourceHtml.indexOf("Third Host")<sourceHtml.indexOf("Unranked Host"));
  get("sourceLeaderboard").listeners.click({target:{closest:selector=>selector==="[data-leader-profile]"?{dataset:{leaderProfile:"person:1"}}:null}});assert.equal(opened,"person:1");
  get("sourceLeaderboard").listeners.click({target:{closest:selector=>selector==="[data-leader-period]"?{dataset:{leaderPeriod:"7"}}:null}});
  assert.equal(requestedPeriod,"7");assert.match(get("sourceLeaderboard").innerHTML,/2026-12-11 to 2026-12-17/);
  visible=people.slice(0,2);get("sourceSearch").listeners.input();
  const two=get("sourceLeaderboard").innerHTML;
  assert.ok(two.indexOf("signal-leader-place-1")<two.indexOf("signal-leader-place-2"));assert.ok(two.indexOf("signal-leader-place-2")<two.indexOf("signal-leader-place-3"));
  assert.match(two,/data-leader-profile="person:1"/);assert.match(two,/data-leader-profile="person:0"/);assert.match(two,/aria-label="3rd place empty"/);assert.equal((two.match(/class="signal-leader-line"/g)||[]).length,2);assert.match(get("sourcelist").innerHTML,/Rank #1/);
  visible=[people[1]];get("sourceSearch").listeners.input();
  const one=get("sourceLeaderboard").innerHTML;
  assert.match(one,/aria-label="2nd place empty"/);assert.match(one,/data-leader-profile="person:1"/);assert.match(one,/aria-label="3rd place empty"/);assert.equal((one.match(/class="signal-leader-line"/g)||[]).length,1);
  visible=[];get("sourceSearch").listeners.input();assert.match(get("sourceLeaderboard").innerHTML,/No individually attributed, verified graded picks/);assert.doesNotMatch(get("sourceLeaderboard").innerHTML,/signal-leader-card/);
  visible=people;globalThis.SignalProfiles.leaderboard=()=>[];
  globalThis.SignalProfiles.showLeaderboard=()=>[{id:"Show",name:"Show",feed:"Show",entries:5,w:4,l:1,p:0,rate:80,net:2.64,trend:{from:"2026-12-11",to:"2026-12-17",points:[{date:"2026-12-11",net:0},{date:"2026-12-17",net:2.64}]}}];
  get("sourceSearch").listeners.input();const showHtml=get("sourceLeaderboard").innerHTML;
  assert.match(showHtml,/Top shows/);assert.match(showHtml,/5 show-level graded picks/);assert.match(showHtml,/Show-level results/);assert.doesNotMatch(showHtml,/data-leader-profile/);
 }finally{globalThis.SignalUIIcons.setFeedArt([]);Object.assign(globalThis,original)}
});

test("performers use compact rows on mobile",()=>{
 const css=readFileSync(new URL("../lib/sources.css",import.meta.url),"utf8");
 assert.match(css,/\.signal-leaderboard-grid\{grid-template-columns:1fr;gap:6px/);
 assert.match(css,/grid-template-areas:"rank person profile" "\. metrics trend"/);
 assert.match(css,/\.signal-leader-avatar\{display:grid;place-items:center/);
});

test('all performance line variants use a non-scaling luminous stroke without changing recorded values',()=>{
 const source=readFileSync(new URL('../index.html',import.meta.url),'utf8');
 const code=source.slice(source.indexOf('function drawChart('),source.indexOf('function renderPremium('));
 const nodes=new Map(),get=id=>{if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id)};
 let observed;const draw=new Function('$','e','units','record','signalChartDate','attachSignalChartScrubber',code+';return drawChart;')(get,String,n=>n+'u',p=>p.n+' graded',String,(_root,points)=>{observed=points});
 const rows=[{day:'2026-12-01',n:1,u:1,cum:1,draw:0,rolling:100},{day:'2026-12-02',n:1,u:-2,cum:-1,draw:-2,rolling:50}];
 for(const [id,key,type,tone,expected] of [['chart','cum','step','gold','Cumulative P/L: -1u'],['drawchart','draw','line','red','Drawdown: -2u'],['ratechart','rolling','rate','blue','Rolling win rate: 50.0%']]){
   draw(id,rows,key,type);const markup=get(id).innerHTML;
   assert.match(markup,new RegExp('signal-chart-line signal-chart-tone-'+tone));
   assert.match(markup,new RegExp('signal-chart-halo signal-chart-tone-'+tone));
   const layers=[...markup.matchAll(/<(?:path|polyline) class="signal-chart-(halo|line)"?[^>]*?(?: d| points)="([^"]+)"/g)];
   assert.equal(layers.length,2);assert.equal(layers[0][2],layers[1][2],'glow preserves exact data path');
   assert.match(markup,/stroke-width="1.35" vector-effect="non-scaling-stroke"/);
   assert.equal(observed.length,rows.length);assert.equal(observed.at(-1).date,rows.at(-1).day);assert.equal(observed.at(-1).value,expected);
   assert.ok(observed.every(p=>Number.isFinite(p.x)&&Number.isFinite(p.y)));
 }
 draw('dailychart',rows,'u','bar');assert.doesNotMatch(get('dailychart').innerHTML,/signal-chart-line/);assert.equal(observed.at(-1).value,'Daily P/L: -2u');
 const css=readFileSync(new URL('../lib/signal-reference.css',import.meta.url),'utf8');
 assert.match(css,/\.signal-chart-line\{stroke:[^;]+;stroke-width:1\.35;vector-effect:non-scaling-stroke;filter:drop-shadow/);
 assert.match(css,/\.signal-chart-halo\{[^}]*stroke-width:7;[^}]*opacity:\.58;[^}]*filter:blur\(2\.8px\)/);
 assert.match(css,/\.signal-chart-halo\.signal-chart-tone-gold\{stroke-width:8;filter:blur\(3px\);opacity:\.76\}/);
 assert.match(css,/\.signal-chart-range::-webkit-slider-runnable-track\{height:4px/);
 assert.match(css,/\.signal-chart-range::-moz-range-track\{height:4px/);
 assert.match(source,/signal-chart-tone-gold" d="M'\+x1[\s\S]{0,200}stroke-dasharray="5 5"/);
});

test('source agreement counts distinct verified, pending pregame sources for identical selection only',()=>{
 const source=readFileSync(new URL('../index.html',import.meta.url),'utf8'),code=source.slice(source.indexOf('function verifiedSourceAgreement('),source.indexOf('function pickCard('));
 const original=globalThis.SignalProfiles,now=Date.parse('2026-12-17T12:00Z'),row={source:'Show A',startTime:'2026-12-20T00:00Z'},entry={row,key:'exact',quality:'verified',settled:false};
 try{globalThis.SignalProfiles={collect:()=>[entry,entry,{...entry,row:{...row,source:'Show B'}},{...entry,quality:'provisional',row:{...row,source:'Show C'}},{...entry,settled:true,row:{...row,source:'Show D'}},{...entry,key:'other',row:{...row,source:'Show E'}},{...entry,row:{...row,source:'Show F',startTime:'2026-12-16T00:00Z'}}]};const agree=new Function(code+';return verifiedSourceAgreement;')()({},now);assert.deepEqual([...agree.get('exact')],['Show A','Show B']);assert.equal(agree.get('other').size,1)}finally{globalThis.SignalProfiles=original}
});
