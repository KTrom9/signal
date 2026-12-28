import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';import '../lib/account-ui.js';
const html=readFileSync(new URL('../index.html',import.meta.url),'utf8'),css=readFileSync(new URL('../lib/signal-redesign.css',import.meta.url),'utf8'),source=readFileSync(new URL('../lib/sources-ui.js',import.meta.url),'utf8'),dna=readFileSync(new URL('../lib/sdna-ui.js',import.meta.url),'utf8'),market=readFileSync(new URL('../lib/market-board.js',import.meta.url),'utf8');
test('Cue nav uses the approved DNA icon and compact active indicator',()=>{assert.match(html,/data-tab="sdna"[\s\S]*?M2 15c6\.667-6 13\.333 0 20-6/);assert.match(css,/button\.active:after\{display:block!important;content:""!important;position:absolute;top:3px/);assert.match(css,/min-height:58px!important/);assert.match(css,/\.bottom-nav-icon\{display:grid;place-items:center;width:30px;height:27px;background:transparent;box-shadow:none;border:0;border-radius:0/);assert.doesNotMatch(css,/signal-center-nav[^\n]*box-shadow/);assert.match(css,/bottom-nav-label\{font-size:10px;font-weight:600/);assert.match(css,/bottom-nav-icon svg\{width:23px;height:23px;stroke-width:1.7/);assert.match(css,/button\.active \.signal-nav-brand-mark\{filter:brightness\(0\) invert\(1\)\}/);assert.match(css,/scrollbar-width:none!important/)});
test('sign in control belongs only to the header account panel',()=>{const header=html.slice(html.indexOf('<header>'),html.indexOf('</header>'));const sources=html.slice(html.indexOf('<section id="sources"'),html.indexOf('</section><footer'));assert.match(header,/id="signalAccountMenu"[\s\S]*?id="signalAccountButton"/);assert.doesNotMatch(sources,/id="signalAccountButton"|id="signalAccountStatus"/);assert.match(html,/\["signalHeaderAccount","signalAccountMenu"\]/);assert.doesNotMatch(market,/market-sport-all">ALL/);});
class E {constructor(){this.children=[];this.attrs={};this.textContent=''}append(...items){this.children.push(...items)}replaceChildren(){this.children=[]}setAttribute(k,v){this.attrs[k]=v}}
test('guest header opens the menu rather than directly initiating OAuth',async()=>{const old={document:globalThis.document,window:globalThis.window,fetch:globalThis.fetch};const nodes=new Map();const get=id=>{if(!nodes.has(id))nodes.set(id,new E());return nodes.get(id)};globalThis.document={getElementById:get,createElement:()=>new E(),addEventListener(){}};globalThis.window={addEventListener(){}};globalThis.fetch=async()=>new Response(JSON.stringify({signedIn:false,googleEnabled:true}),{status:200});try{mountSignalAccount({setAccountPreferences(){}},{getData:()=>({}),redraw(){},navigate(){}});await new Promise(setImmediate);assert.equal(get('signalHeaderAccount').attrs['aria-label'],'Open account menu');assert.equal(get('signalHeaderAccount').onclick,undefined);assert.equal(get('signalAccountButton').hidden,false);assert.equal(get('signalAccountButton').children.at(-1).textContent,'Sign in with Google')}finally{Object.assign(globalThis,old)}});

test('bottom tray is Today, Recent, Signal, Sources, DNA; Market is a Today subview',()=>{
 const nav=html.slice(html.indexOf('<nav class="bottom-nav"'),html.indexOf('</nav>',html.indexOf('<nav class="bottom-nav"')));
 assert.deepEqual([...nav.matchAll(/data-tab="([^"]+)"/g)].map(m=>m[1]),['today','history','performance','sources','sdna']);
 assert.ok(nav.includes('aria-label="DNA"'));assert.ok(!html.includes('>sDNA<'));assert.ok(!dna.includes('View sDNA'));
 assert.ok(html.includes('data-go="today" aria-current="page">Daily Board</button><button type="button" data-go="market">Market'));
 assert.ok(html.includes('data-go="today">Daily Board</button><button type="button" data-go="market" aria-current="page">Market'));
 assert.ok(html.includes('(t==="market"&&b.dataset.tab==="today")'));
 assert.ok(!html.includes('Manage Signals ↗'));
 assert.ok(css.includes('#history .signal-cross-sport-pills{scrollbar-width:none!important'));
 const performance=html.slice(html.indexOf('<section id="performance"'),html.indexOf('<section id="performance"')+1000);
 assert.ok(!performance.includes('signal-results-link'));
});
test('Recent and Sources open Following first and have the two matching slider options',()=>{
 assert.ok(html.includes('personal-scope-buttons signal-follow-slider'));
 assert.ok(html.includes('data-source-view="following" aria-pressed="true" class="active">Following</button><button type="button" data-source-view="all" aria-pressed="false">All Sources'));
 assert.ok(source.includes('view="following",last=null'));
 assert.ok(source.includes('library.querySelector(".source-tabs").after(leaderRoot)'));
 assert.ok(!html.includes('data-source-view="discover"'));
});
test('swiping horizontally switches Daily Board and Market but vertical scrolling and filters do not',()=>{
 const code=html.slice(html.indexOf('function bindSignalViewSwipe('),html.indexOf('bindSignalViewSwipe($("today")'));
 const visits=[],bind=new Function('navigateTab','getComputedStyle',code+';return bindSignalViewSwipe')(id=>visits.push(id),()=>({overflowX:'visible'}));
 const section={};const listeners={};section.addEventListener=(name,fn)=>listeners[name]=fn;
 function swipe(x,y,interactive=false){const target={closest:()=>interactive,parentElement:section};listeners.touchstart({touches:[{clientX:100,clientY:100}],target});listeners.touchend({changedTouches:[{clientX:x,clientY:y}]})}
 bind(section,'today','market');swipe(10,110);swipe(10,300);swipe(10,100,true);swipe(200,100);
 bind(section,'market','today');swipe(200,100);swipe(10,100);
 assert.deepEqual(visits,['market','today']);
});

test('filter options use an anchored overlay without shifting the page',()=>{
 assert.ok(css.includes('.signal-select-list{position:absolute;top:calc(100% + 4px)'));
 assert.ok(css.includes('#performance .signal-filterbar .filters{overflow:visible;flex-wrap:wrap'));
 const performance=html.slice(html.indexOf('<section id="performance"'),html.indexOf('<section id="performance"')+4000);
 assert.ok(performance.indexOf('id="resultwindow"')>performance.indexOf('id="trackMarket"'));
});
test('market timestamp and refresh toolbar are kept after the sport and date filters on every render',()=>{
 assert.ok(html.includes('toolbar:$("marketStatusToolbar")'));
 assert.ok(market.includes("if(toolbar)element.querySelector('.market-dates')?.after(toolbar)"));
});

test('Signal filters share a compact two-row grid with reset beside the date range',()=>{const view=html.slice(html.indexOf('<section id="performance"'),html.indexOf('<section id="performance"')+5000);assert.ok(view.includes('signal-performance-filters"><div class="personal-scope signal-performance-scope"'));assert.ok(view.includes('signal-period-filter'));assert.ok(view.indexOf('id="trackReset"')>view.indexOf('id="resultwindow"'));assert.ok(css.includes('grid-template-columns:repeat(6,minmax(0,1fr))'));assert.ok(css.includes('.signal-select-button .signal-chevron{display:block!important'));});

test('approved bottom navigation uses calendar-range, checklist, podcast and the approved SignalCue brand asset',()=>{const nav=html.slice(html.indexOf('<nav class="bottom-nav"'),html.indexOf('</nav>',html.indexOf('<nav class="bottom-nav"')));assert.ok(nav.includes('data-nav-icon="calendar-range"'));assert.ok(nav.includes('data-nav-icon="list-checks"'));assert.ok(nav.includes('data-nav-icon="podcast"'));assert.ok(nav.includes('src="/icons/brand/premium-emblem.webp"'));const mark=readFileSync(new URL('../icons/brand/premium-emblem.webp',import.meta.url));assert.equal(mark.toString('ascii',0,4),'RIFF');assert.equal(mark.toString('ascii',8,12),'WEBP');assert.ok(css.includes('.signal-nav-brand-mark{display:block;width:26px;height:auto'));});

test('All pages are directly available from the hamburger menu; Today keeps its personal filters',()=>{const start=html.indexOf('<nav class="signal-menu-nav"'),menu=html.slice(start,html.indexOf('</nav>',start));assert.deepEqual([...menu.matchAll(/data-go="([^"]+)"/g)].map(m=>m[1]),['today','market','history','performance','sources','sdna','mysignal','admin']);const today=html.slice(html.indexOf('<section id="today">'),html.indexOf('<section id="sdna"'));assert.ok(today.includes('data-personal-scope="today" data-scope-mode="following"'));assert.ok(today.indexOf('signal-today-view')<today.indexOf('signal-today-controls'));const dna=html.slice(html.indexOf('<section id="sdna"'),html.indexOf('<section id="history"'));assert.ok(!dna.includes('data-go="market"'));});
