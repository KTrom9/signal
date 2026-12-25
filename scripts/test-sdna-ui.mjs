import test from 'node:test';import assert from 'node:assert/strict';import '../lib/sdna-ui.js';
const now=Date.parse('2026-12-18T16:00:00Z'),startTime='2026-12-18T23:00:00Z',today='2026-12-18';
const item=(id,source,team,line,extra={})=>({id,quality:'verified',settled:false,key:JSON.stringify(['event','spread',team,line]),row:{source,team,opponent:team==='detroit'?'chicago':'detroit',line,startTime,selection:team+' '+line,sourceUrl:'https://example.org/'+id,...extra}});
const a=item('1','Show A','detroit',-3),b=item('2','Show B','detroit',-3),c=item('3','Show C','chicago',3),d=item('4','Show A','detroit',-3);
globalThis.SignalProfiles={collect:data=>data.entries};
test('counts each independent show/person once, and requires future verified selection on today',()=>{const groups=SignalDNA.groups({entries:[a,b,c,d,{...a,id:'7',quality:'unverified'},{...b,id:'8',settled:true},{...c,id:'9',row:{...c.row,startTime:'2026-12-19T23:00:00Z'}}]},today,null,now);assert.equal(groups[0].items.length,2);assert.equal(groups[1].items.length,1);const s=SignalDNA.split(groups);assert.equal(s.left.length,2);assert.equal(s.right.length,1)});
test('following filter works and differing spreads are not opposed',()=>{const g=SignalDNA.groups({entries:[a,b,c]},today,{includes:r=>r.source==='Show A'},now);assert.equal(g[0].items.length,1);assert.equal(SignalDNA.split(SignalDNA.groups({entries:[a,item('5','Show D','chicago',4)]},today,null,now)),undefined)});

test('a real upcoming selection fills the hero when no agreement exists',()=>{const r={id:'x',source:'Source',team:'Detroit',opponent:'Chicago',selection:'Detroit -3',sourceUrl:'https://example.com',startTime}; const other={...r,id:'z',startTime:'2026-12-19T23:00:00Z'};assert.equal(SignalDNA.featured({pendingPicks:[other,r]},today,null,now).id,'x');assert.equal(SignalDNA.featured({history:[r],pendingPicks:[r,other]},today,null,now).id,'z');assert.equal(SignalDNA.featured({pendingPicks:[r]},today,{includes:()=>false},now),null)});


const historical=(id,extra={})=>({id,source:'Show A',handicapper:'A',sport:'NFL',market:'spreads',team:'DET',opponent:'CHI',line:-3,score:24,opponentScore:20,result:'Win',scoreUrl:'https://example.org/score',settledDate:'2026-12-17',gameDate:'2026-12-17',...extra});
test('historical filters, dedup, prior period, and simulated results are correct',()=>{
 const data={history:[historical('a'),historical('a'),historical('b',{result:'Loss',source:'Show B',handicapper:'B'}),historical('p',{result:'Push',score:23}),historical('c',{settledDate:'2026-11-17'}),historical('f',{settledDate:'2026-12-19'}),historical('x',{result:'Pending'}),historical('no-proof',{scoreUrl:null})]};
 const m=SignalDNA.buildHistory(data,today,null,'30');
 assert.deepEqual([m.m.w,m.m.l,m.m.p,m.m.n],[1,1,1,3]);
 assert.equal(m.m.rate,50);assert.equal(m.previous.n,1);assert.equal(m.base.length,30);assert.equal(m.ref.length,30);
 assert.ok(Math.abs(m.m.net-(100/110-1))<1e-9);
 assert.equal(SignalDNA.buildHistory(data,today,{includes:r=>r.source==='Show B'},'30').m.n,1);
 assert.equal(SignalDNA.buildHistory(data,today,null,'all').previous.n,0);
 assert.equal(SignalDNA.buildHistory({history:[]},today,null,'7').m.rate,null);
 assert.equal(m.sports.find(x=>x.label==='MLB').current.rate,null);
 assert.equal(m.markets.find(x=>x.label==='Spreads').current.n,3);
});
test('margins require exact compatible full-game data',()=>{
 assert.equal(SignalDNA.margin(historical('x')),1);
 assert.equal(SignalDNA.margin(historical('x',{market:'First-half spread'})),null);
 assert.equal(SignalDNA.margin(historical('x',{market:'Team total',direction:'over',observed:30})),null);
 assert.equal(SignalDNA.margin(historical('x',{market:'total',line:43,direction:'under'})),-1);
 assert.equal(SignalDNA.margin(historical('x',{market:'total',line:45,direction:'over',observed:48})),3);
});
test('agreement counts distinct independent matched outcomes and skips contradictory grades',()=>{
 globalThis.SignalProfiles.pickKey=r=>JSON.stringify([r.gameDate,r.market,r.team,r.line]);
 const a=historical('1'),b=historical('2',{source:'Show B',handicapper:'B'}),c=historical('3',{source:'Show B',handicapper:'C'}),d=historical('4',{source:'Show C',handicapper:'B'});
 const g=SignalDNA.agreements([a,b,c,d]);assert.equal(g.buckets[1].n,1);assert.equal(g.buckets[2].n,0);
 assert.equal(SignalDNA.agreements([a,{...b,result:'Loss'}]).inconsistent,1);
});
test('radar never invents values for missing sports and labels sample size',()=>{
 const axes=SignalDNA.buildHistory({history:[historical('1')]},today,null,'30').sports;
 const html=SignalDNA.radar(axes,false);assert.match(html,/n=1/);assert.match(html,/MLB/);assert.match(html,/—/);assert.doesNotMatch(html,/NaN|undefined/);
});
test('history UI renders actual snapshot, filters on interaction and retains stale data after refresh',()=>{
 globalThis.SignalProfiles.collect=()=>[];
 const data={dataSource:'supabase',history:[historical('1'),historical('2',{source:'Show B',handicapper:'B',sport:'NBA',result:'Loss'})],pendingPicks:[]},daily={innerHTML:''};
 const root={innerHTML:'',querySelectorAll:()=>[]};const options={data,today,scope:{includes:r=>r.source==='Show A'},allScope:null,daily,dna:root};
 SignalDNA.render({...options,data:{...data,dataSource:'fallback'}});assert.match(root.innerHTML,/Waiting for the live database/);
 SignalDNA.render(options);
 assert.match(root.innerHTML,/100\.0%/);
 assert.match(root.innerHTML,/data-dna-scope="following" class="active" aria-pressed="true"/);

 root.onclick({target:{closest:()=>({dataset:{dnaScope:'all'}})}});
 assert.match(root.innerHTML,/50\.0%/);
 assert.match(root.innerHTML,/data-dna-scope="all" class="active" aria-pressed="true"/);
 assert.match(root.innerHTML,/data-dna-tray="performance">/);assert.match(root.innerHTML,/data-dna-tray="genome" open/); assert.ok(root.innerHTML.indexOf('data-dna-tray="genome"')<root.innerHTML.indexOf('data-dna-tray="trends"')); assert.ok(root.innerHTML.indexOf('data-dna-tray="genome"')<root.innerHTML.indexOf('data-dna-tray="profile"'));
 root.onclick({target:{closest:()=>({dataset:{dnaScope:'following'}})}});assert.match(root.innerHTML,/100\.0%/);assert.match(root.innerHTML,/data-dna-scope="following" class="active" aria-pressed="true"/);
 root.onclick({target:{closest:()=>({dataset:{dnaPeriod:'7'}})}});assert.match(root.innerHTML,/data-dna-period="7" class="active"/);
 root.onclick({target:{closest:()=>({dataset:{dnaRadar:'markets'}})}});assert.match(root.innerHTML,/Bet Type DNA/);
 SignalDNA.render({...options,data:{...data,dataSource:'fallback',history:[]}});assert.match(root.innerHTML,/Stale · last database snapshot/);assert.match(root.innerHTML,/100\.0%/);
});
test('database numeric strings normalize without converting nulls to zero',()=>{
 const r=historical('str',{line:'-3.5',score:'24',opponentScore:'20',quotedPrice:'-110',reportedUnits:null});
 const data=SignalDNA.buildHistory({history:[r]},today,null,'30');
 assert.equal(data.rows[0].line,-3.5);assert.equal(data.rows[0].reportedUnits,null);
 assert.equal(data.marginRows[0].value,.5);assert.equal(data.odds[0].n,1);
});
test('trend discovery uses disjoint period evidence, identifies limited samples, and deduplicates matches',()=>{
 globalThis.SignalProfiles.pickKey=r=>r.matchKey||null;
 const make=(n,prefix,win,sport)=>Array.from({length:n},(_,i)=>historical(prefix+i,{sport,result:i<win?'Win':'Loss',matchKey:prefix+i}));
 const current=[...make(20,'a',15,'NFL'),...make(4,'b',4,'NBA')],prior=make(20,'old',12,'NFL');
 const t=SignalDNA.discoverTrends(current,prior),p=t.patterns.find(x=>x.label==='NFL');
 assert.equal(p.current.rate,75);assert.equal(p.prior.rate,60);assert.equal(p.delta,15);assert.equal(p.repeated,true);
 assert.ok(t.emerging.some(x=>x.label==='NBA'));assert.ok(!t.positives.some(x=>x.label==='NBA'));
 assert.equal(SignalDNA.distinctResults([current[0],{...current[0],id:'repeat'}]).length,1);
 assert.equal(SignalDNA.distinctResults([current[0],{...current[0],id:'conflict',result:'Loss'}]).length,0);
});
test('genome links count actual classified rows exactly and do not invent absent relationships',()=>{
 const rows=[historical('1'),historical('2',{sport:'NBA',market:'totals',handicapper:'B'}),historical('3',{sport:'NFL',handicapper:'B'})];
 for(const mode of ['sources','markets']){
  const g=SignalDNA.genomeData(rows,mode);
  assert.equal(g.total,3);assert.equal(g.edges.reduce((n,e)=>n+e.n,0),3);assert.equal(g.edges.length,mode==='sources'?3:2);
  assert.ok(!g.right.includes('MLB'));
 }
 assert.equal(SignalDNA.genomeData([],'sources').edges.length,0);
});
test('new scientific panels render real scope data and switch genome dimension',()=>{
 globalThis.SignalProfiles.collect=()=>[];
 const data={dataSource:'supabase',history:[historical('1',{market:'spreads'}),historical('2',{sport:'NBA',handicapper:'B',market:'totals'})],pendingPicks:[]};
 const root={innerHTML:'',querySelectorAll:()=>[]};SignalDNA.render({data,today,daily:{},dna:root,scope:{includes:()=>true}});
 for(const label of ['Trend Intelligence','Performance Profile','Signal Genome','Relationship results'])assert.ok(root.innerHTML.includes(label));
 for(const label of ['Signal Matrix','Signal Chromosome','Source Fingerprints'])assert.ok(!root.innerHTML.includes(label));
 assert.match(root.innerHTML,/data-dna-tray="genome" open/); assert.ok(root.innerHTML.indexOf('data-dna-tray="genome"')<root.innerHTML.indexOf('data-dna-tray="trends"')); assert.ok(root.innerHTML.indexOf('data-dna-tray="genome"')<root.innerHTML.indexOf('data-dna-tray="profile"'));
 for(const key of ['trends','profile','genomeDetails','performance','breakdown','lines','margin','consensus','sources','teams','market'])assert.ok(root.innerHTML.includes('data-dna-tray="'+key+'">'),key);
 root.onclick({target:{closest:()=>({dataset:{dnaGenome:'markets'}})}});assert.ok(root.innerHTML.includes('NFL × Spreads'));
 assert.doesNotMatch(root.innerHTML,/NaN|undefined/);
});
test('DNA compact trend and relationship trays preserve expansion across refresh',()=>{
 globalThis.SignalProfiles.collect=()=>[];
 globalThis.SignalProfiles.pickKey=r=>r.id;
 const history=Array.from({length:12},(_,i)=>historical('compact'+i,{result:i<9?'Win':'Loss'}));
 const data={dataSource:'supabase',history,pendingPicks:[]};
 let opened=[];
 const root={innerHTML:'',querySelectorAll:()=>opened};
 const opts={data,today,daily:{},dna:root,scope:{includes:()=>true}};
 SignalDNA.render(opts);
 assert.match(root.innerHTML,/sdna-trend-tiles/);
 assert.match(root.innerHTML,/sdna-tray-toggle/);assert.match(root.innerHTML,/sdna-toggle-vertical/);assert.match(root.innerHTML,/sdna-toggle-center/);assert.doesNotMatch(root.innerHTML,/sdna-chevron/);
 assert.match(root.innerHTML,/75\.0%/);
 assert.match(root.innerHTML,/data-dna-tray="genomeDetails">/);
 opened=[{dataset:{dnaTray:'genomeDetails'},open:true},{dataset:{dnaTray:'trends'},open:true}];
 SignalDNA.render(opts);
 assert.match(root.innerHTML,/data-dna-tray="genomeDetails" open/);
 assert.match(root.innerHTML,/data-dna-tray="trends" open/);
});

test('POTD uses independent agreement, opposing picks, evidence-aware history and exact prices',()=>{
 const entries=[a,b,c,d,...Array.from({length:12},(_,j)=>({...a,settled:true,row:{...a.row,scoreUrl:'https://example.org/score',settledDate:'2026-12-17',result:j<9?'Win':'Loss',sport:'NFL',market:'spread'}}))];
 globalThis.SignalProfiles.collect=data=>data.entries||[];
 const ranked=SignalDNA.rankPOTD({entries},today,null,now,r=>[{bookmaker:'fanduel',price:-115,line:r.line,start:startTime,market:'spreads'},{bookmaker:'draftkings',price:-105,line:r.line+1,start:startTime,market:'spreads'},{bookmaker:'draftkings',price:100,line:r.line,start:startTime,stale:true}]);
 assert.equal(ranked[0].items.length,2);assert.equal(ranked[0].opponents,1);assert.equal(ranked[0].overall.n,12);assert.equal(ranked[0].overall.w,9);assert.equal(ranked[0].best.price,-115);assert.equal(ranked[1].overall.n,0);
 assert.equal(SignalDNA.rankPOTD({entries},today,null,Date.parse('2026-12-19T00:00:00Z')).length,0);
});

test('POTD shows compact team-accent odds tiles, exact selection, and owner-only click',()=>{
 const now=Date.now(),startTime=new Date(now+3600000).toISOString(),today=new Date(startTime).toLocaleDateString('en-CA',{timeZone:'America/Detroit'}),pick={...a,row:{...a.row,id:'pilot',startTime,market:'spread',sport:'NFL'}};
 globalThis.SignalProfiles.collect=data=>data.entries||[];
 const prior=globalThis.SignalUIIcons;globalThis.SignalUIIcons={team:()=>({color:'#513a83'}),teamBadge:()=>'',avatar:()=>'',book:()=>''};
 try{
 const daily={innerHTML:''},opts={data:{entries:[pick],history:[],potdHistory:[{day:today,row:pick.row,items:[pick],outcome:'upcoming'}]},today,daily,getQuotes:()=>[{pickId:'pilot',bookmaker:'fanduel',price:-110,line:-3,start:startTime,market:'spreads'}]};
 SignalDNA.render(opts);assert.doesNotMatch(daily.innerHTML,/data-potd-slip=/);assert.equal((daily.innerHTML.match(/data-book=/g)||[]).length,2);assert.match(daily.innerHTML,/sportsbook\.fanduel\.com/);assert.doesNotMatch(daily.innerHTML,/<span>VS<\/span>/);
 SignalDNA.render({...opts,pilot:true});assert.match(daily.innerHTML,/--potd-team:#513a83/);assert.match(daily.innerHTML,/data-book="fanduel"/);assert.match(daily.innerHTML,/<b>-3<\/b><small>-110<\/small>/);assert.match(daily.innerHTML,/data-potd-slip=/);assert.doesNotMatch(daily.innerHTML,/View DNA|View sources|historical win rate|Exact-line odds unavailable/);
 SignalDNA.render({...opts,pilot:true,getQuotes:()=>[{pickId:'pilot',bookmaker:'fanduel',price:-110,line:-4,start:startTime}]});assert.match(daily.innerHTML,/data-potd-slip=/);assert.match(daily.innerHTML,/<b>-3<\/b><small>Check odds<\/small>/);assert.doesNotMatch(daily.innerHTML,/<b>-4<\/b>/);
 }finally{globalThis.SignalUIIcons=prior}
});


test('expanded pick falls back to the reported line when changed quote lacks event identity',()=>{
 const r={id:'expanded',market:'spread',sport:'NFL',team:'Detroit',opponent:'Chicago',line:-3.5,startTime:new Date(Date.now()+3600000).toISOString()};
 const html=SignalDNA.pickSlipControls(r,()=>[{bookmaker:'draftkings',line:-4.5,price:100,start:r.startTime}]);
 assert.equal((html.match(/data-potd-slip=/g)||[]).length,2);assert.match(html,/<b>-3.5<\/b><small>Check odds<\/small>/);assert.doesNotMatch(html,/-4.5/);
 assert.equal(SignalDNA.pickSlipControls({...r,startTime:new Date(Date.now()-1000).toISOString()},()=>[]),'');
});

 test('home pick uses verified current book lines independently and sends the displayed selection for lookup',()=>{
 const start=new Date(Date.now()+3600000).toISOString(),r={id:'lions',sport:'NFL',team:'Detroit Lions',opponent:'Minnesota Vikings',market:'spread',line:4.5,startTime:start};
 const q={eventId:'event',sport:r.sport,team:r.team,market:'spreads',start,line:3.5,price:-112,bookmaker:'draftkings'};
 const html=SignalDNA.pickSlipControls(r,()=>[q,{...q,bookmaker:'fanduel',line:3.5,price:-105}]);
 assert.match(html,/<b>\+3.5<\/b><small>-112<\/small>/);assert.match(html,/<b>\+3.5<\/b><small>-105<\/small>/);
 assert.match(html,/&quot;eventId&quot;:&quot;event&quot;/);assert.match(html,/&quot;line&quot;:3.5/);assert.doesNotMatch(html,/<b>\+4.5<\/b>/);
 assert.equal(r.line,4.5);
 });
