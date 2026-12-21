(function(root){
 const escape=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 const dayOf=value=>{const time=Date.parse(value||"");return Number.isFinite(time)?new Intl.DateTimeFormat("en-CA",{timeZone:"America/Detroit",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(time)):""};
 const shift=(day,n)=>{const d=new Date(day+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
 const identity=(sport,name)=>root.SignalUIIcons?.team(sport,name)?.id||String(name||"").toLowerCase().replace(/[^a-z0-9]/g,"");
 const pair=(sport,a,b)=>[identity(sport,a),identity(sport,b)].sort().join("|");
 const price=n=>n>0?"+"+n:String(n);
 const mark=name=>name==="draftkings"?"DK":"FD";
 const color=value=>/^#[0-9a-f]{6}$/i.test(value||"")?value:null;
 function groupPicks(data){
  const rows=[...(data.history||[]),...(data.pendingPicks||[])],seen=new Set(),groups=new Map();
  for(const p of rows){
   if(!p.id||seen.has(p.id)||!p.sport||!p.team||!p.opponent)continue;
   seen.add(p.id);
   const day=dayOf(p.startTime)||p.gameDate;if(!day)continue;
   const at=Date.parse(p.startTime||""),key=JSON.stringify([p.sport,pair(p.sport,p.team,p.opponent),Number.isFinite(at)?at:day]);
   if(!groups.has(key))groups.set(key,{key,sport:p.sport,day,start:p.startTime,teams:[p.team,p.opponent],picks:[]});
   groups.get(key).picks.push(p);
  }
  return [...groups.values()].sort((a,b)=>String(a.start||a.day).localeCompare(String(b.start||b.day)));
 }
 function groupGames(data,games){
  const groups=groupPicks(data);
  for(const game of games){
   const day=dayOf(game.start),start=Date.parse(game.start||"");
   if(!day||!game.sport||!game.home||!game.away||!Number.isFinite(start))continue;
   const existing=groups.find(g=>g.sport===game.sport&&pair(g.sport,...g.teams)===pair(game.sport,game.home,game.away)&&Number.isFinite(Date.parse(g.start||""))&&Math.abs(Date.parse(g.start)-start)<=900000);
   const group=existing||{key:JSON.stringify([game.sport,pair(game.sport,game.home,game.away),start]),sport:game.sport,day,start:game.start,teams:[game.away,game.home],picks:[]};
   if(game.featured)group.featured=true;
   if(!group.teamColors)group.teamColors=new Map();
   if(!group.teamArt)group.teamArt=new Map();
   if(game.homeArt)group.teamArt.set(identity(game.sport,game.home),game.homeArt);
   if(game.awayArt)group.teamArt.set(identity(game.sport,game.away),game.awayArt);
   if(color(game.awayColor))group.teamColors.set(identity(game.sport,game.away),color(game.awayColor));
   if(color(game.homeColor))group.teamColors.set(identity(game.sport,game.home),color(game.homeColor));
   if(!existing)groups.push(group);
  }
  return groups;
 }
 function eventQuotes(group,quotes){
  const start=Date.parse(group.start||"");
  if(!Number.isFinite(start))return [];
  const rows=quotes.filter(q=>q.sport===group.sport&&pair(q.sport,q.home,q.away)===pair(group.sport,...group.teams)&&Math.abs(Date.parse(q.start)-start)<=900000);
  return [...new Map(rows.map(q=>[JSON.stringify([q.eventId,q.bookmaker,q.market,q.team,q.line,q.price]),q])).values()];
 }
 function selectQuote(rows,market,side,sport){
  const found=rows.filter(q=>q.market===market&&(market==="totals"?q.team===side:identity(sport,q.team)===identity(sport,side)));
  if(!found.length)return null;
  return found.sort((a,b)=>{
   if(market==="spreads"&&a.line!==b.line)return b.line-a.line;
   if(market==="totals"&&a.line!==b.line)return side==="over"?a.line-b.line:b.line-a.line;
   return b.price-a.price;
  })[0];
 }
 function possibleArb(rows){
  const probability=p=>p>0?100/(p+100):-p/(-p+100);
  for(let i=0;i<rows.length;i++)for(let j=i+1;j<rows.length;j++){
   const a=rows[i],b=rows[j];
   if(a.eventId!==b.eventId||a.start!==b.start||a.market!==b.market||a.bookmaker===b.bookmaker||identity(a.sport,a.team)===identity(b.sport,b.team))continue;
   const opposite=a.market==="h2h"?true:a.market==="spreads"?a.line===-b.line:a.market==="totals"&&a.line===b.line&&[a.team,b.team].sort().join("|")==="over|under";
   if(opposite&&probability(a.price)+probability(b.price)<1)return [a,b];
  }
  return null;
 }
 function consensus(group){
  for(const market of ["spread","moneyline"]){
   const people=new Map();
   for(const p of group.picks){
    const type=String(p.market||"").toLowerCase(),matches=market==="spread"?/^(spread|spreads|puck line|run line)$/.test(type):/^(moneyline|h2h)$/.test(type);
    if(!matches||!p.handicapper)continue;
    const person=p.handicapper.trim().toLowerCase(),side=identity(group.sport,p.team);
    if(!side)continue;
    if(people.has(person)&&people.get(person)!==side)people.set(person,null);else if(!people.has(person))people.set(person,side);
   }
   const sides=group.teams.map(t=>[t,[...people.values()].filter(s=>s===identity(group.sport,t)).length]),total=sides[0][1]+sides[1][1];
   if(total>1)return {market,sides,total};
  }
  return null;
 }
 const implied=odds=>odds<0?-odds/(-odds+100):100/(odds+100);
 function movementSeries(group,rows,observations,now=Date.now()){
  const start=Date.parse(group.start||""),allowed=["h2h","spreads","totals"],series=new Map();
  if(!Number.isFinite(start))return [];
  for(const record of Array.isArray(observations)?observations:[]){
   if(!record||!allowed.includes(record.market)||!Array.isArray(record.points))continue;
   const team=record.market==="totals"?String(record.team||"").toLowerCase():identity(group.sport,record.team);
   if(!team)continue;
   const linked=rows.some(q=>q.eventId===record.eventId&&Date.parse(q.start)===Date.parse(record.start)&&q.bookmaker===record.bookmaker&&q.market===record.market&&(record.market==="totals"?String(q.team||"").toLowerCase()===team:identity(group.sport,q.team)===team));
   if(!linked)continue;
   const key=JSON.stringify([record.eventId,record.market,team,record.bookmaker]);
   if(!series.has(key))series.set(key,{eventId:record.eventId,market:record.market,team:record.team,bookmaker:record.bookmaker,points:[]});
   for(const point of record.points){
    const time=Date.parse(point?.observedAt);
    if(!Number.isFinite(time)||time>=start||time>now||time<now-48*3600000||!Number.isFinite(point.price)||Math.abs(point.price)<100)continue;
    if(record.market==="h2h"?point.line!==null&&point.line!==undefined:!Number.isFinite(point.line))continue;
    series.get(key).points.push({observedAt:point.observedAt,line:point.line,price:point.price,sameRun:point.sameRun===true,value:record.market==="h2h"?implied(point.price)*100:point.line});
   }
  }
  return [...series.values()].map(item=>{
   const byTime=new Map(),conflicts=new Set();
   for(const point of item.points){
    const time=Date.parse(point.observedAt),old=byTime.get(time);
    if(conflicts.has(time))continue;
    if(!old)byTime.set(time,point);
    else if(old.line!==point.line||old.price!==point.price){byTime.delete(time);conflicts.add(time);}else if(point.sameRun)old.sameRun=true;
   }
   item.points=[...byTime.values()].filter(Boolean).sort((a,b)=>Date.parse(a.observedAt)-Date.parse(b.observedAt));
   return item;
  }).filter(item=>item.points.length>1);
 }
 // Rank by verified, individually attributed people, not picks or appearances.
 function signalAttention(group,data){
  const people=new Set(),sources=new Set(),namedSources=new Set();
  for(const p of group.picks){
   if(/lean|discussion|speculat|hypothetic|retrospective|conditional/i.test(String(p.type||"")))continue;
   const namedVerified=root.SignalProfiles?.quality(p)==="verified";
   const eventVerified=p.verificationStatus==="explicit_transcript_schedule_match"&&p.source&&/^https:\/\//i.test(p.sourceUrl||"");
   if(!namedVerified&&!eventVerified)continue;
   const source=String(p.source||"").trim().toLowerCase();
   const name=typeof p.handicapper==="string"?p.handicapper.trim().toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,""):"";
   const id=namedVerified&&name?(root.SignalSourcePreferences?.personId(p,data)||"person:"+name):null;
   if(id){people.add(id);if(source)namedSources.add(source);}
   else if(source)sources.add(source);
  }
  const shows=[...sources].filter(s=>!namedSources.has(s)).length;
  return {people:people.size,shows,attention:people.size+shows};
 }
 // Compare only a single book, market, side and event at a time.
 // Spread/total use points; moneyline uses implied-probability percentage points.
 function largestMovement(group,rows,observations,now){
  const moves=movementSeries(group,rows,observations,now).map(item=>{
   const values=item.points.map(p=>p.value);
   return {market:item.market,bookmaker:item.bookmaker,amount:Math.max(...values)-Math.min(...values)};
  });
  return moves.sort((a,b)=>b.amount-a.amount)[0]||null;
 }
 function gameSplits(group,games,market){
  const matches=(games||[]).filter(e=>e.sport===group.sport&&pair(e.sport,e.home,e.away)===pair(group.sport,...group.teams)&&Math.abs(Date.parse(e.start)-Date.parse(group.start))<=900000);
  const key=market==="h2h"?"moneyline":market==="spreads"?"spread":"total";
  const wanted=market==="totals"?["over","under"]:group.teams;
  for(const game of matches){
   const sides=game.markets?.[key]||[], ordered=wanted.map(name=>sides.find(s=>market==="totals"?s.side===name:identity(group.sport,s.side==="home"?game.home:s.side==="away"?game.away:"")===identity(group.sport,name)));
   if(sides.length!==2||ordered.some(s=>!s||![s.bets,s.money].every(v=>Number.isFinite(v)&&v>=0&&v<=100)))continue;
   if(!["bets","money"].every(k=>Math.abs(ordered[0][k]+ordered[1][k]-100)<=2))continue;
   return {sides:ordered,names:wanted.map(n=>root.SignalUIIcons?.team?.(group.sport,n)?.short||n),updated:ordered[0].updated||game.updated};
  }
  return null;
 }
 function splitBars(split,colors,x=42,y=22,w=300,h=35){
  if(!split)return "";
  return ["bets","money"].map((key,i)=>{
   const a=split.sides[0][key],b=split.sides[1][key],width=w*a/100,at=y+i*(h+5);
   return '<g class="market-split-bg"><rect x="'+x+'" y="'+at+'" width="'+w+'" height="'+h+'" rx="3" fill="'+colors[1]+'"/><rect x="'+x+'" y="'+at+'" width="'+width+'" height="'+h+'" rx="3" fill="'+colors[0]+'"/></g>';
  }).join("");
 }
 function splitLabels(split){
  if(!split)return '<small class="market-split-unavailable">DK splits unavailable</small>';
  const name=n=>n;
  return '<div class="market-split-labels"><span>'+escape(name(split.names[0]))+'</span><span>'+escape(name(split.names[1]))+'</span></div>'+["bets","money"].map(key=>'<div class="market-split-labels"><b>'+split.sides[0][key].toFixed(1)+'%</b><span>'+key.toUpperCase()+'</span><b>'+split.sides[1][key].toFixed(1)+'%</b></div>').join("")+(split.updated?'<small>DK · '+escape(new Date(split.updated).toLocaleString("en-US",{timeZone:"America/Detroit",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"}))+' ET</small>':"");
 }
 function compactIntelligence(group,rows,observations,market,range,now,split,colors){
  const name=market==="h2h"?"Moneyline":market==="spreads"?"Spread":"Total";
  const sides=market==="totals"?["over","under"]:group.teams;
  const short=market==="totals"?sides.map(s=>s.toUpperCase()):sides.map(n=>/^NCAA/.test(group.sport)?n:root.SignalUIIcons?.team?.(group.sport,n)?.short||n);
  const sideId=n=>market==="totals"?String(n).toLowerCase():identity(group.sport,n);
  const chosen=sideId(sides[0]),all=movementSeries(group,rows,observations,now).filter(s=>s.market===market&&sideId(s.team)===chosen);
  // Choose a single event ID; never join a different event's movement.
  const buckets=new Map();
  for(const s of all){if(!buckets.has(s.eventId))buckets.set(s.eventId,[]);buckets.get(s.eventId).push(s);}
  const series=([...buckets.values()].sort((a,b)=>b.length-a.length||b.reduce((n,v)=>n+v.points.length,0)-a.reduce((n,v)=>n+v.points.length,0))[0]||[]).map(s=>({...s,points:s.points.filter(p=>Date.parse(p.observedAt)>=now-(range==="all"?48:Number(range))*3600000)})).filter(s=>s.points.length>1);
  if(!split&&!series.length)return "";
  const quote=selectQuote(rows.filter(q=>q.bookmaker==="draftkings"),market,sides[0],group.sport)||selectQuote(rows,market,sides[0],group.sport);
  const line=quote?(market==="h2h"?price(quote.price):market==="spreads"?price(quote.line):String(quote.line)):"—";
  const x0=54,w=298,h=32,sy=[4,40];
  const bars=["bets","money"].map((k,i)=>{
   const y=sy[i],a=split?.sides[0][k],c=split?.sides[1][k];
   const rect=(x,width,fill)=>'<rect x="'+x+'" y="'+y+'" width="'+width+'" height="'+h+'" rx="4" fill="'+fill+'"/>';
   return '<g class="market-split-bg">'+rect(x0,w,split?colors[1]:"#25282c")+(split?rect(x0,w*a/100,colors[0]):'')+'</g><text class="market-intel-bet-label" x="0" y="'+(y+19)+'">'+k.toUpperCase()+'</text>';
  }).join("");
  const labels=split?["bets","money"].map((k,i)=>{const y=sy[i]+(i===0?12:25);return '<g class="market-intel-percent"><text x="'+(x0+7)+'" y="'+y+'">'+split.sides[0][k].toFixed(1)+'%</text><text x="'+(x0+w-7)+'" y="'+y+'" text-anchor="end">'+split.sides[1][k].toFixed(1)+'%</text></g>';}).join(""):'<g class="market-intel-percent"><text x="'+(x0+w/2)+'" y="23" text-anchor="middle">—</text><text x="'+(x0+w/2)+'" y="59" text-anchor="middle">—</text></g>';
  let traces="",legend="";
  if(series.length){
   const points=series.flatMap(s=>s.points),values=points.map(p=>p.value),lo=Math.min(...values),hi=Math.max(...values),pad=(hi-lo)*.15||(market==="h2h"?1:.5),first=Math.min(...points.map(p=>Date.parse(p.observedAt))),last=Math.max(...points.map(p=>Date.parse(p.observedAt)));
   const x=p=>x0+(Date.parse(p.observedAt)-first)/Math.max(last-first,1)*w,y=p=>66-(p.value-lo+pad)/(hi-lo+2*pad)*56;
   const value=p=>market==="h2h"?price(p.price):market==="spreads"?price(p.line):String(p.line);
   traces=series.map(s=>{
    const connected=(p,i)=>i>0&&(Date.parse(p.observedAt)-Date.parse(s.points[i-1].observedAt)<=4500000||(p.sameRun&&p.line===s.points[i-1].line&&p.price===s.points[i-1].price));
    const path=s.points.map((p,i)=>(connected(p,i)?"L":"M")+x(p).toFixed(1)+" "+y(p).toFixed(1)).join(" ");
    // Show genuine isolated observations without drawing across missing periods.
    const dots=s.points.map((p,i)=>!connected(p,i)&&!(i+1<s.points.length&&connected(s.points[i+1],i+1))?'<circle cx="'+x(p).toFixed(1)+'" cy="'+y(p).toFixed(1)+'" r="2"/>' : '').join("");
    return '<g class="market-trend-line" data-book="'+s.bookmaker+'"><path d="'+path+'"/>'+dots+'</g>';
   }).join("");
   legend=series.map(s=>'<span class="market-trend-book" data-book="'+s.bookmaker+'"><b>'+mark(s.bookmaker)+'</b> '+escape(value(s.points[0]))+' → '+escape(value(s.points.at(-1)))+'</span>').join("");
  }
  const status=[!split?"DK splits unavailable":"",!series.length?"Movement history unavailable":"",split?.updated?"DK splits · "+new Date(split.updated).toLocaleString("en-US",{timeZone:"America/Detroit",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"})+" ET":""].filter(Boolean).join(" · ");
  const title=name+" · "+(market==="totals"?"Over":sides[0])+(market==="h2h"?" · Implied probability":"");
  return '<section class="market-compact-panel'+(series.length?' market-movement-series':'')+'" aria-label="'+escape(title)+'"><div class="market-intel-title"><b>'+name+'</b><span title="'+escape(quote?mark(quote.bookmaker)+" · "+short[0]:"Odds unavailable")+'">'+escape(line)+'</span></div><svg viewBox="0 0 360 77" role="img" aria-label="'+escape(title)+' — DraftKings betting split and recorded odds movement">'+(split?bars+labels:'')+traces+'</svg><div class="market-intel-sides"><span>'+escape(short[0])+'</span><span>'+escape(short[1])+'</span></div>'+(legend?'<div class="market-trend-legend">'+legend+'</div>':'')+(status?'<small>'+escape(status)+'</small>':'')+'</section>';
 }
 function movementMarkup(group,rows,observations,selection={},now=Date.now(),split=null,colors=['#195b84','#493576'],compact=false){
  const movement=movementSeries(group,rows,observations,now),markets=[["spreads","Spread"],["h2h","Moneyline"],["totals","Total"]],ranges=[["1","1H"],["6","6H"],["24","1D"],["all","ALL"]];
  const preferred=["MLB","NHL"].includes(group.sport)?"h2h":"spreads";
  const market=selection.market||([preferred,...markets.map(x=>x[0])].find(m=>movement.some(x=>x.market===m))||preferred),range=selection.range||"all";
  const choices=movement.filter(x=>x.market===market),side=x=>market==="totals"?String(x.team).toLowerCase():identity(group.sport,x.team);
  const preferredSide=market==="totals"?"over":identity(group.sport,group.teams[0]);
  const buckets=new Map();
  for(const item of choices){const key=JSON.stringify([item.eventId,side(item)]);if(!buckets.has(key))buckets.set(key,[]);buckets.get(key).push(item)}
  const selected=[...buckets.values()].sort((a,b)=>(side(b[0])===preferredSide)-(side(a[0])===preferredSide)||b.length-a.length||b.reduce((n,x)=>n+x.points.length,0)-a.reduce((n,x)=>n+x.points.length,0))[0]||[];
  const cutoff=now-(range==="all"?48:Number(range))*3600000;
  const items=selected.map(x=>({...x,points:x.points.filter(p=>Date.parse(p.observedAt)>=cutoff)})).filter(x=>x.points.length);
  const buttons=(options,kind,active)=>'<div class="market-trend-controls" role="group" aria-label="'+kind+'">'+options.map(([value,label])=>'<button type="button" data-market-trend-'+kind+'="'+value+'" data-market-trend-key="'+escape(group.key)+'" aria-pressed="'+(active===value)+'">'+label+'</button>').join("")+'</div>';
  const controls=compact?"":buttons(markets,"market",market)+buttons(ranges,"range",range);
  if(!items.length||!items.some(x=>x.points.length>1))return '<div class="market-compact-panel"><div class="market-movement-title"><b>'+markets.find(x=>x[0]===market)[1]+'</b></div>'+splitLabels(split)+(split?'<svg viewBox="0 0 360 95" role="img" aria-label="DraftKings betting splits">'+splitBars(split,colors,8,5,344,38)+'</svg>':'')+'<small class="market-split-unavailable">Movement history unavailable</small></div>';
  const points=items.flatMap(x=>x.points),values=points.map(p=>p.value),lo=Math.min(...values),hi=Math.max(...values),pad=hi===lo?(market==="h2h"?1:.5):(hi-lo)*.15;
  const min=market==="h2h"?Math.max(0,lo-pad):lo-pad,max=market==="h2h"?Math.min(100,hi+pad):hi+pad;
  const first=Date.parse(points.reduce((a,b)=>Date.parse(a.observedAt)<Date.parse(b.observedAt)?a:b).observedAt),last=Date.parse(points.reduce((a,b)=>Date.parse(a.observedAt)>Date.parse(b.observedAt)?a:b).observedAt),span=Math.max(1,last-first);
  const x=p=>42+(Date.parse(p.observedAt)-first)/span*300,y=p=>104-(p.value-min)/(max-min)*80;
  const axis=v=>v.toFixed(1)+(market==="h2h"?"%":"");
  const valueLabel=p=>market==="h2h"?price(p.price):market==="totals"?(side(selected[0])==="under"?"U":"O")+p.line:price(p.line);
  const time=v=>new Date(v).toLocaleString("en-US",{timeZone:"America/Detroit",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});
  const title=markets.find(x=>x[0]===market)[1]+" · "+(market==="totals"?(side(selected[0])==="under"?"Under":"Over"):selected[0].team)+(market==="h2h"?" · Implied probability":"");
  const legend=items.map(item=>'<span class="market-trend-book" data-book="'+item.bookmaker+'"><b>'+mark(item.bookmaker)+'</b> '+escape(valueLabel(item.points[0]))+' → '+escape(valueLabel(item.points.at(-1)))+'</span>').join("");
  const lines=items.map(item=>{
   const path=item.points.map((p,i)=>i&&(Date.parse(p.observedAt)-Date.parse(item.points[i-1].observedAt)<=4500000||(p.sameRun&&p.line===item.points[i-1].line&&p.price===item.points[i-1].price))?"H"+x(p).toFixed(1)+" V"+y(p).toFixed(1):"M"+x(p).toFixed(1)+" "+y(p).toFixed(1)).join(" ");
   const dots=item.points.map((p,i)=>'<circle cx="'+x(p).toFixed(1)+'" cy="'+y(p).toFixed(1)+'" r="'+(i===item.points.length-1?4:2)+'"><title>'+mark(item.bookmaker)+' '+escape(valueLabel(p))+' · '+escape(time(p.observedAt))+' ET</title></circle>').join("");
   return '<g class="market-trend-line" data-book="'+item.bookmaker+'"><path d="'+path+'"/>'+dots+'</g>';
  }).join("");
  return '<section class="market-movement'+(compact?' market-compact-panel':'')+'" aria-label="Recorded line movement">'+(compact?'':'<h4>Recorded movement</h4>')+controls+'<div class="market-movement-series"><div class="market-movement-title"><b>'+escape(title)+'</b></div><div class="market-trend-legend">'+legend+'</div>'+splitLabels(split)+'<svg viewBox="0 0 360 142" role="img" aria-label="'+escape(title)+'">'+splitBars(split,colors)+[24,64,104].map((v,i)=>'<line x1="42" y1="'+v+'" x2="342" y2="'+v+'"/><text x="36" y="'+(v+3)+'" text-anchor="end">'+escape(axis(max-i*(max-min)/2))+'</text>').join("")+lines+'<text x="42" y="130">'+escape(time(first))+'</text><text x="342" y="130" text-anchor="end">'+escape(time(last))+'</text></svg><small>Recorded quotes only · gaps unestimated · ET</small></div></section>';
 }
 function mount({element,toolbar,getData,getGames,getGamesStatus,getQuotes,getEventQuotes,getObservations=()=>[],canViewHistory=()=>true,getSplits,getGameSplits=()=>[],today,getNow=Date.now,storage}){
  let saved={};try{storage=storage??root.localStorage;saved=JSON.parse(storage?.getItem("signal.market.filters.v1")||"{}")||{}}catch{}
  let sport=typeof saved.sport==="string"?saved.sport:"all",date=typeof saved.date==="string"?saved.date:"",expanded=new Set(Array.isArray(saved.expanded)?saved.expanded:[]),trendSelections=new Map(Array.isArray(saved.trends)?saved.trends.filter(x=>Array.isArray(x)&&x.length===2):[]),selectedQuote=null;
  const persist=()=>{try{storage?.setItem("signal.market.filters.v1",JSON.stringify({sport,date,expanded:[...expanded],trends:[...trendSelections]}))}catch{}};
  const cell=(group,rows,market,side,isOpen)=>{
   const candidates=["draftkings","fanduel"].map(book=>selectQuote(rows.filter(q=>q.bookmaker===book),market,side,group.sport)).filter(Boolean);
   const best=selectQuote(candidates,market,side,group.sport);
   const labelFor=(market==="h2h"?"Moneyline":market==="spreads"?"Spread":"Total")+" "+side;
   if(!best)return isOpen?'<span class="market-game-price market-alternate-empty"></span>':'<span class="market-game-price"><button type="button" class="market-quote-tile" disabled aria-label="'+escape(labelFor+" · Odds unavailable")+'"><span class="market-quote-values"><b>—</b></span></button></span>';
   const displayed=isOpen?candidates.filter(q=>q!==best):[best];
   if(!displayed.length)return '<span class="market-game-price market-alternate-empty"></span>';
   const tiles=displayed.map(q=>{
    const book=q.bookmaker,name=book==="draftkings"?"DraftKings":"FanDuel";
    const logo=root.SignalUIIcons?.book(book)||'<span class="signal-book-mark '+(book==="draftkings"?"dk":"fd")+'" aria-hidden="true">'+mark(book)+'</span>';
    const label=name+" "+(market==="h2h"?"Moneyline":market==="spreads"?"Spread":"Total")+" "+side;
    const value=market==="h2h"?price(q.price):(market==="totals"?(side==="over"?"O":"U")+q.line:price(q.line));
    const key=JSON.stringify([group.key,q.eventId,q.bookmaker,q.market,q.team,q.line,q.price,q.updated||null]);
    const seen=q.observedAt?new Date(q.observedAt).toLocaleString("en-US",{timeZone:"America/Detroit"})+" ET":"";
    const stamp=q.stale&&seen?"Last observed "+seen:q.updated?(q.updatedSource==='observed'?'Observed ':'Price updated ')+new Date(q.updated).toLocaleString("en-US",{timeZone:"America/Detroit"})+' ET':'';
    const details=label+" "+value+(market!=="h2h"?" at "+price(q.price):"")+(q.stale?" · Last seen":"");
    if(canViewHistory()&&!q.frozen&&Date.parse(q.start)>getNow()&&root.SignalDNA?.slipTile){
     const payload={eventId:q.eventId,sport:q.sport,start:q.start,market:q.market,team:q.team,line:q.line,book};
     return root.SignalDNA.slipTile(payload,{value,odds:q.price,logo,label:details,moneyline:market==="h2h",stale:q.stale});
    }
    return '<button type="button" class="market-quote-tile" data-book="'+book+'" data-market-quote="'+escape(key)+'" '+(q.frozen||q.stale?'disabled ':'')+'aria-pressed="'+(selectedQuote===key)+'" aria-label="'+escape(details)+'" title="'+escape((q.stale?'Last seen · ':'')+stamp)+'"><span class="market-quote-values"><b>'+escape(value)+'</b>'+(market!=="h2h"?'<small>'+escape(price(q.price))+'</small>':"")+'</span>'+logo+(q.stale?'<span class="market-quote-stale" aria-hidden="true">Last seen</span>':'')+'</button>';
   });
   return '<span class="market-game-price">'+tiles.join("")+'</span>';
  };
  function draw(){
   const now=today(),clock=getNow(),data=getData(),admin=canViewHistory(),observations=admin?getObservations():[];
   // Current free feed has pregame prices only. Retained records are private,
   // visibly frozen and non-selectable after the scheduled start.
   const frozen=observations.flatMap(r=>{
    if(!r.sport||!r.home||!r.away||Date.parse(r.start)>clock||Number.isFinite(r.completedAt)&&r.completedAt+12*3600000<=clock)return [];
    const p=r.points?.at(-1);if(!p||Date.parse(p.observedAt)<clock-48*3600000)return [];
    return [{...r,line:p.line,price:p.price,observedAt:p.observedAt,stale:true,frozen:true}];
   });
   const days=[now,shift(now,1),shift(now,2)];if(date===shift(now,-1)||frozen.some(q=>dayOf(q.start)===shift(now,-1)))days.unshift(shift(now,-1));
   const splitGames=getGameSplits()||[],historyFeed=[...getEventQuotes(),...frozen],eventFeed=historyFeed,leagues=["NFL","NBA","NCAAF","NCAAB","NHL",...((sport==="MLB"||eventFeed.some(q=>q.sport==="MLB")||splitGames.some(q=>q.sport==="MLB"))?["MLB"]:[])],all=groupGames(data,[...getGames(),...splitGames,...new Map(eventFeed.map(q=>[JSON.stringify([q.sport,q.eventId,q.start]),q])).values()]).filter(g=>leagues.includes(g.sport)&&days.includes(g.day)&&(Date.parse(g.start)>clock||eventQuotes(g,frozen).length));
   if(!date||!days.includes(date))date=now;
   const sports=["all",...leagues],icons=root.SignalUIIcons;
   if(!sports.includes(sport))sport="all";
   const buttons=sports.map(s=>'<button type="button" data-market-sport="'+escape(s)+'" aria-pressed="'+(s===sport)+'">'+(s==="all"?"":icons?.league(s)||"")+'<span>'+escape(s==="all"?"All":s)+'</span></button>').join("");
   const dates=days.map((d,i)=>'<button type="button" data-market-day="'+escape(d)+'" aria-pressed="'+(d===date)+'">'+escape(d===now?"Today":d===shift(now,1)?"Tomorrow":d===shift(now,-1)?"Yesterday":new Date(d+"T12:00:00Z").toLocaleDateString("en-US",{timeZone:"UTC",weekday:"short",month:"short",day:"numeric"}))+'</button>').join("");
   // Keep recorded matchups during feed outages; current quotes take precedence and stale quotes are read-only.
   const quotes=eventFeed;
   const groups=all.filter(g=>g.day===date&&(sport==="all"||sport===g.sport)).map(g=>({
    g,rows:eventQuotes(g,quotes),historyRows:eventQuotes(g,historyFeed),hasSplits:["h2h","spreads","totals"].some(m=>gameSplits(g,splitGames,m)),...signalAttention(g,data)
   })).map(x=>({...x,rows:x.rows.some(q=>!q.stale&&!q.frozen)?x.rows.filter(q=>!q.stale&&!q.frozen):x.rows}));
   // Neither existing API exposes game-level ticket counts or wager volume.
   // Betting splits are percentages and must never be treated as volume.
   const ranked=groups.filter(x=>x.attention>0||x.hasSplits).sort((a,b)=>b.attention-a.attention||Date.parse(a.g.start)-Date.parse(b.g.start));
   const cards=ranked.map(({g,rows,historyRows,people,shows,move},index)=>{
    const verified=g.picks.filter(p=>root.SignalProfiles?.quality(p)==="verified"),past=Date.parse(g.start)<=clock,arb=past?null:possibleArb(rows.filter(q=>!q.stale&&!q.frozen)),isOpen=expanded.has(g.key);
    const teamColors=g.teams.map(team=>g.teamColors?.get(identity(g.sport,team))||color(icons?.team(g.sport,team)?.color)||"#303741");
    const start=Number.isFinite(Date.parse(g.start||""))?new Date(g.start).toLocaleTimeString("en-US",{timeZone:"America/Detroit",hour:"numeric",minute:"2-digit"})+" ET":"";
    const header='<article class="market-game"><button type="button" class="market-game-toggle" data-market-game="'+escape(g.key)+'" aria-expanded="'+isOpen+'" aria-label="'+escape(g.teams.join(" versus ")+", "+(isOpen?"hide":"show")+" game details")+'"><span class="market-game-topline"><span>'+escape(g.sport)+'</span><span class="market-game-time">'+escape(start)+'<span class="sdna-tray-toggle market-tray-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" focusable="false"><path class="sdna-toggle-corners" d="M14 3.2A9 9 0 0 1 20.8 10 M20.8 14A9 9 0 0 1 14 20.8 M10 20.8A9 9 0 0 1 3.2 14 M3.2 10A9 9 0 0 1 10 3.2"/><path class="sdna-toggle-horizontal" d="M1.5 12h21 M6.5 10.5v3 M17.5 10.5v3"/><path class="sdna-toggle-vertical" d="M12 1.5v21 M10.5 6.5h3 M10.5 17.5h3"/><circle class="sdna-toggle-center" cx="12" cy="12" r="1.75"/></svg></span></span></span></button>';
    const prices=alternate=>g.teams.map((team,n)=>{
     const info=icons?.team(g.sport,team),art=g.teamArt?.get(identity(g.sport,team)),name=info?.name||team,totalSide=n===0?"over":"under";
     const teamLabel=/^NCAA/.test(g.sport)?art?.short||name:info?.short||name;
     const logo=art?.logo&&/^https:\/\/a\.espncdn\.com\/i\/teamlogos\/[a-z]+\/500(?:-dark)?\/[a-z0-9-]+\.png$/i.test(art.logo)?'<span class="signal-team-art" aria-hidden="true"><img class="signal-identity-image" src="'+escape(art.logo)+'" alt="" width="24" height="24" loading="lazy" decoding="async"></span>':icons?.teamBadge(g.sport,team)||"";
     const teamButton='<button type="button" class="market-odds-team" data-market-game="'+escape(g.key)+'" title="'+escape(name)+'" aria-label="'+escape(name+", "+(isOpen?"hide":"show")+" game details")+'" style="--market-odds-team-color:'+teamColors[n]+'">'+logo+'<b>'+escape(teamLabel)+'</b></button>';
     return teamButton+["h2h","spreads","totals"].map(market=>cell(g,rows,market,market==="totals"?totalSide:team,alternate)).join("");
    }).join("");
    const columns='<span></span><span class="market-price-label">Moneyline</span><span class="market-price-label">Spread</span><span class="market-price-label">Total</span>';
    const oddsBoard='<div class="market-price-board">'+columns+prices(false)+'</div>';
    const status=(admin&&!past&&rows.some(q=>!q.frozen)?'<small class="potd-status market-slip-status" data-potd-slip-status role="status"></small>':'')+'<div class="market-game-footer"><span>'+(past?"Last recorded pregame odds · no live feed":rows.some(q=>!q.stale&&!q.frozen)?"Delayed pregame odds":rows.length?"Last recorded odds · not current":"Sportsbook odds unavailable")+'</span></div>';
    if(!isOpen)return header+oddsBoard+status+'</article>';
    const details=g.picks.map(p=>'<div class="market-signal-row"><b>'+escape(p.handicapper||p.source)+'</b><span>'+escape(p.selection||p.team)+'</span>'+(p.reason?'<p>'+escape(p.reason)+'</p>':"")+'</div>').join("");
    const agreement=consensus(g),summary=agreement?'<h4>Signal consensus · '+agreement.market+'</h4><div class="market-consensus"><span>'+escape(agreement.sides[0][0])+' '+agreement.sides[0][1]+'</span><span>'+escape(agreement.sides[1][0])+' '+agreement.sides[1][1]+'</span></div><div class="market-consensus-bar"><span style="width:'+(agreement.sides[0][1]/agreement.total*100)+'%"></span></div>':"";
    const split=g.picks.flatMap(p=>getSplits(p,getQuotes().filter(q=>q.pickId===p.id)))[0],splitMarkup=split?'<h4>Betting splits · '+escape(split.market)+' · '+escape(split.selection)+'</h4><div class="market-consensus"><span>Tickets '+escape(split.tickets)+'%</span><span>Money '+escape(split.handle)+'%</span></div>':"";
    const arbSide=q=>mark(q.bookmaker)+' '+q.team+(q.market==="h2h"?"":" "+(q.market==="totals"?q.line:price(q.line)))+' '+price(q.price);
    const trend=trendSelections.get(g.key)||{},chartMarkets=[["h2h","Moneyline"],["spreads","Spread"],["totals","Total"]],range=trend.range||"all";
    const trendButtons=(choices,kind,active)=>'<div class="market-trend-controls">'+choices.map(([v,l])=>'<button type="button" data-market-trend-'+kind+'="'+v+'" data-market-trend-key="'+escape(g.key)+'" aria-pressed="'+(active===v)+'">'+l+'</button>').join("")+'</div>';
    const chartColors=teamColors[0]===teamColors[1]||teamColors.includes("#000000")?["#195b84","#493576"]:teamColors;
    const panels=chartMarkets.map(([m])=>compactIntelligence(g,historyRows,observations,m,range,clock,gameSplits(g,splitGames,m),chartColors)).join("");
    const hasHistory=panels.includes("market-trend-line"),canChangeRange=admin&&(hasHistory||(range!=="all"&&chartMarkets.some(([m])=>compactIntelligence(g,historyRows,observations,m,"all",clock,null,chartColors).includes("market-trend-line"))));
    const rangeControls=canChangeRange?trendButtons([["1","1H"],["6","6H"],["24","1D"],["all","ALL"]],"range",range):"";
    const movement=panels?'<section class="market-movement market-compact"><div class="market-intel-legend"><span>DK betting splits</span><span class="market-trend-book" data-book="draftkings">━ DK</span><span class="market-trend-book" data-book="fanduel">━ FD</span></div>'+rangeControls+panels+(hasHistory?'<small>Odds movement uses a separate scale from percentages.</small>':'')+'</section>':rangeControls+'<p class="market-intel-unavailable">Betting splits and movement history unavailable.</p>';
    const other=prices(true),comparison=other.includes('class="market-quote-tile"')?'<details class="market-other-books"><summary>Compare other sportsbook odds</summary><div class="market-price-board market-alternate-board">'+columns+other+'</div></details>':'';
    return header+oddsBoard+status+comparison+movement+(isOpen&&(details||arb||splitMarkup)?'<div class="market-game-detail">'+summary+(details?'<h4>Signal picks</h4>'+details:"")+(arb?'<p class="market-arb">Possible arbitrage · '+escape(arbSide(arb[0]))+' / '+escape(arbSide(arb[1]))+' · prices may change</p>':"")+splitMarkup+'</div>':"")+'</article>';
   }).join("");
   const empty="No matchups available for these filters.";
   element.innerHTML='<div class="market-sports" role="group" aria-label="Filter by sport">'+buttons+'</div><div class="market-dates" role="group" aria-label="Filter by date">'+dates+'</div>'+(ranked.length?'<div class="market-tray-actions"><button type="button" data-market-collapse-all'+(expanded.size?'':' disabled')+'>Collapse all</button></div>':'')+(getGamesStatus()==="partial"?'<p class="market-board-empty" role="status">Some featured games are unavailable.</p>':getGamesStatus()==="unavailable"?'<p class="market-board-empty" role="status">Featured games unavailable.</p>':"")+(cards||'<p class="market-board-empty" role="status">'+escape(empty)+'</p>')+'<p class="market-provider-credit"><a href="https://sharpapi.io" target="_blank" rel="noopener noreferrer">Data provided by SharpAPI</a></p>';
   persist();
   if(toolbar)element.querySelector('.market-dates')?.after(toolbar);
  }
  element.addEventListener("click",event=>{
   if(event.target.closest("[data-potd-slip]")?.dataset.potdSlip){if(canViewHistory())root.SignalDNA?.prepareSlip(event,element);else event.preventDefault();return}
   const button=event.target.closest("button");if(!button)return;
   if(button.dataset.marketQuote){const key=button.dataset.marketQuote;selectedQuote=selectedQuote===key?null:key;for(const tile of element.querySelectorAll("[data-market-quote]"))tile.setAttribute("aria-pressed",String(tile.dataset.marketQuote===selectedQuote))}
   else if(button.dataset.marketSport){sport=button.dataset.marketSport;draw()}
   else if(button.dataset.marketDay){date=button.dataset.marketDay;draw()}
   else if(button.dataset.marketTrendKey){const key=button.dataset.marketTrendKey,selection=trendSelections.get(key)||{};if(button.dataset.marketTrendMarket)selection.market=button.dataset.marketTrendMarket;if(button.dataset.marketTrendRange)selection.range=button.dataset.marketTrendRange;trendSelections.set(key,selection);draw()}
   else if("marketCollapseAll" in button.dataset){expanded.clear();draw()}
   else if(button.dataset.marketGame){const key=button.dataset.marketGame;if(expanded.has(key))expanded.delete(key);else expanded.add(key);draw();[...element.querySelectorAll("[data-market-game]")].find(b=>b.dataset.marketGame===key)?.focus({preventScroll:true})}
  });
  return {render:draw};
 }
 root.SignalMarketBoard={mount,movementMarkup,groupPicks,groupGames,eventQuotes,selectQuote,possibleArb,consensus};
})(globalThis);


