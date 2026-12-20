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
   if(!group.teamColors)group.teamColors=new Map();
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
   const linked=rows.some(q=>q.eventId===record.eventId&&q.bookmaker===record.bookmaker&&q.market===record.market&&(record.market==="totals"?String(q.team||"").toLowerCase()===team:identity(group.sport,q.team)===team));
   if(!linked)continue;
   const key=JSON.stringify([record.eventId,record.market,team,record.bookmaker]);
   if(!series.has(key))series.set(key,{eventId:record.eventId,market:record.market,team:record.team,bookmaker:record.bookmaker,points:[]});
   for(const point of record.points){
    const time=Date.parse(point?.observedAt);
    if(!Number.isFinite(time)||time>=start||time>now||!Number.isFinite(point.price)||Math.abs(point.price)<100)continue;
    if(record.market==="h2h"?point.line!==null&&point.line!==undefined:!Number.isFinite(point.line))continue;
    series.get(key).points.push({observedAt:point.observedAt,line:point.line,price:point.price,value:record.market==="h2h"?implied(point.price)*100:point.line});
   }
  }
  return [...series.values()].map(item=>{
   const byTime=new Map(),conflicts=new Set();
   for(const point of item.points){
    const time=Date.parse(point.observedAt),old=byTime.get(time);
    if(conflicts.has(time))continue;
    if(!old)byTime.set(time,point);
    else if(old.line!==point.line||old.price!==point.price){byTime.delete(time);conflicts.add(time);}
   }
   item.points=[...byTime.values()].filter(Boolean).sort((a,b)=>Date.parse(a.observedAt)-Date.parse(b.observedAt));
   return item;
  }).filter(item=>item.points.length>1);
 }
 function movementMarkup(group,rows,observations,now=Date.now()){
  const movement=movementSeries(group,rows,observations,now);
  if(!movement.length)return "";
  const label=market=>market==="h2h"?"Moneyline":market==="spreads"?"Spread":"Total";
  const valueLabel=(item,p)=>item.market==="h2h"?price(p.price):item.market==="totals"?(String(item.team).toLowerCase()==="under"?"U":"O")+p.line:price(p.line);
  return '<section class="market-movement" aria-label="Recorded line movement"><h4>Recorded movement</h4>'+movement.map(item=>{
   const points=item.points,values=points.map(p=>p.value),lo=Math.min(...values),hi=Math.max(...values),pad=hi===lo?Math.max(Math.abs(hi)*.04,.5):(hi-lo)*.15,min=lo-pad,max=hi+pad;
   const first=Date.parse(points[0].observedAt),last=Date.parse(points.at(-1).observedAt),span=Math.max(1,last-first);
   const pointX=p=>42+(Date.parse(p.observedAt)-first)/span*276,pointY=p=>104-(p.value-min)/(max-min)*80;
   const path=points.map((p,i)=>i?"H"+pointX(p).toFixed(1)+" V"+pointY(p).toFixed(1):"M"+pointX(p).toFixed(1)+" "+pointY(p).toFixed(1)).join(" ");
   const title=label(item.market)+(item.market==="totals"?" · "+(String(item.team).toLowerCase()==="under"?"Under":"Over"):item.market==="spreads"?" · "+item.team:"")+' · '+mark(item.bookmaker);
   const axis=v=>item.market==="h2h"?v.toFixed(1)+"%":v.toFixed(1);
   const dots=points.map(p=>'<circle cx="'+pointX(p).toFixed(1)+'" cy="'+pointY(p).toFixed(1)+'" r="3.2"><title>'+escape(valueLabel(item,p))+' · '+escape(new Date(p.observedAt).toLocaleString("en-US",{timeZone:"America/Detroit",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"}))+' ET</title></circle>').join("");
   return '<div class="market-movement-series"><div class="market-movement-title"><b>'+escape(title)+'</b><span>'+escape(valueLabel(item,points[0]))+' → '+escape(valueLabel(item,points.at(-1)))+'</span></div><svg viewBox="0 0 360 142" role="img" aria-label="'+escape(title)+': recorded pregame observations from '+escape(points[0].observedAt)+' to '+escape(points.at(-1).observedAt)+'"><line x1="42" y1="24" x2="342" y2="24"/><line x1="42" y1="104" x2="342" y2="104"/><text x="36" y="27" text-anchor="end">'+escape(axis(max))+'</text><text x="36" y="107" text-anchor="end">'+escape(axis(min))+'</text><path d="'+path+'"/>'+dots+'<text x="42" y="130">'+escape(new Date(points[0].observedAt).toLocaleString("en-US",{timeZone:"America/Detroit",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"}))+'</text><text x="342" y="130" text-anchor="end">'+escape(new Date(points.at(-1).observedAt).toLocaleString("en-US",{timeZone:"America/Detroit",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"}))+'</text></svg><small>Recorded quotes only · gaps unestimated · not opening or closing lines</small></div>';
  }).join("")+'</section>';
 }
 function mount({element,toolbar,getData,getGames,getGamesStatus,getQuotes,getEventQuotes,getObservations=()=>[],getSplits,today}){
  let sport="all",date="",expanded=new Set();
  const cell=(group,rows,market,side)=>{
   const available=["draftkings","fanduel"].map(book=>selectQuote(rows.filter(q=>q.bookmaker===book),market,side,group.sport)).filter(Boolean);
   if(!available.length)return '<span class="market-game-price unavailable" aria-label="Odds unavailable">—</span>';
   return '<span class="market-game-price" style="height:auto;min-height:0;gap:4px">'+available.map(q=>{
    const value=market==="h2h"?price(q.price):(market==="totals"?(side==="over"?"O":"U")+q.line:price(q.line));
    return '<span style="display:flex;flex-direction:column;align-items:center" title="'+escape(q.updated?'Price updated '+new Date(q.updated).toLocaleString("en-US",{timeZone:"America/Detroit"})+' ET':'')+'"><b>'+escape(value)+'</b>'+(market!=="h2h"?'<small>'+escape(price(q.price))+'</small>':"")+'<small class="market-game-book">'+mark(q.bookmaker)+(q.stale?' · Last seen':'')+'</small></span>';
   }).join("")+'</span>';
  };
  function draw(){
   const now=today(),days=[now,shift(now,1),shift(now,2)],eventFeed=getEventQuotes(),leagues=["NFL","NBA","NCAAF","NCAAB","NHL",...(eventFeed.some(q=>q.sport==="MLB")?["MLB"]:[])],all=groupGames(getData(),[...getGames(),...new Map(eventFeed.map(q=>[JSON.stringify([q.sport,q.eventId,q.start]),q])).values()]).filter(g=>leagues.includes(g.sport)&&days.includes(g.day));
   if(!date||!days.includes(date))date=now;
   const sports=["all",...leagues],icons=root.SignalUIIcons;
   if(!sports.includes(sport))sport="all";
   const buttons=sports.map(s=>'<button type="button" data-market-sport="'+escape(s)+'" aria-pressed="'+(s===sport)+'">'+(s==="all"?"":icons?.league(s)||"")+'<span>'+escape(s==="all"?"All":s)+'</span></button>').join("");
   const dates=days.map((d,i)=>'<button type="button" data-market-day="'+escape(d)+'" aria-pressed="'+(d===date)+'">'+escape(i===0?"Today":i===1?"Tomorrow":new Date(d+"T12:00:00Z").toLocaleDateString("en-US",{timeZone:"UTC",weekday:"short",month:"short",day:"numeric"}))+'</button>').join("");
   const groups=all.filter(g=>g.day===date&&(sport==="all"||sport===g.sport)).sort((a,b)=>b.picks.length-a.picks.length||String(a.start).localeCompare(String(b.start))),quotes=[...eventFeed,...getQuotes()];
   const cards=groups.map((g,index)=>{
    const rows=eventQuotes(g,quotes),verified=g.picks.filter(p=>root.SignalProfiles?.quality(p)==="verified"),arb=possibleArb(rows),isOpen=expanded.has(g.key);
    const teamColors=g.teams.map(team=>g.teamColors?.get(identity(g.sport,team))||color(icons?.team(g.sport,team)?.color)||"#303741"),gradientId="market-team-gradient-"+index;
    const backdrop='<svg class="market-team-gradient" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" focusable="false"><defs><linearGradient id="'+gradientId+'"><stop offset="0%" stop-color="'+teamColors[0]+'"/><stop offset="30%" stop-color="'+teamColors[0]+'"/><stop offset="50%" stop-color="#11151a"/><stop offset="70%" stop-color="'+teamColors[1]+'"/><stop offset="100%" stop-color="'+teamColors[1]+'"/></linearGradient></defs><rect width="100" height="100" fill="url(#'+gradientId+')"/><rect width="100" height="100" fill="#000" opacity=".32"/></svg>';
    const teams=g.teams.map(team=>{const spread=selectQuote(rows,"spreads",team,g.sport);return '<span class="market-match-team"><span class="market-match-identity">'+(icons?.teamBadge(g.sport,team)||"")+'<b>'+escape(icons?.team(g.sport,team)?.short||team)+'</b></span><strong class="market-match-spread">'+(spread?escape(price(spread.line)):'—')+'</strong><small>'+(spread?escape(mark(spread.bookmaker)):'No line')+'</small></span>'}).join('<span class="market-versus">MARKET<br>MOVEMENT</span>');
    const prices=["h2h","spreads","totals"].map((market,i)=>'<span class="market-price-column"><span class="market-price-label">'+["Moneyline","Spread","Total"][i]+'</span>'+g.teams.map((team,n)=>cell(g,rows,market,market==="totals"?(n===0?"over":"under"):team)).join("")+'</span>').join("");
    const start=Number.isFinite(Date.parse(g.start||""))?new Date(g.start).toLocaleTimeString("en-US",{timeZone:"America/Detroit",hour:"numeric",minute:"2-digit"})+" ET":"";
    const details=g.picks.map(p=>'<div class="market-signal-row"><b>'+escape(p.handicapper||p.source)+'</b><span>'+escape(p.selection||p.team)+'</span>'+(p.reason?'<p>'+escape(p.reason)+'</p>':"")+'</div>').join("");
    const agreement=consensus(g),summary=agreement?'<h4>Signal consensus · '+agreement.market+'</h4><div class="market-consensus"><span>'+escape(agreement.sides[0][0])+' '+agreement.sides[0][1]+'</span><span>'+escape(agreement.sides[1][0])+' '+agreement.sides[1][1]+'</span></div><div class="market-consensus-bar"><span style="width:'+(agreement.sides[0][1]/agreement.total*100)+'%"></span></div>':"";
    const split=g.picks.flatMap(p=>getSplits(p,getQuotes().filter(q=>q.pickId===p.id)))[0],splitMarkup=split?'<h4>Betting splits · '+escape(split.market)+' · '+escape(split.selection)+'</h4><div class="market-consensus"><span>Tickets '+escape(split.tickets)+'%</span><span>Money '+escape(split.handle)+'%</span></div>':"";
    const arbSide=q=>mark(q.bookmaker)+' '+q.team+(q.market==="h2h"?"":" "+(q.market==="totals"?q.line:price(q.line)))+' '+price(q.price);
    const movement=movementMarkup(g,rows,getObservations());
    return '<article class="market-game"><button type="button" class="market-game-toggle" data-market-game="'+escape(g.key)+'" aria-expanded="'+isOpen+'" aria-label="'+escape(g.teams.join(" versus ")+", "+(isOpen?"hide":"show")+" game details")+'"><span class="market-game-topline"><span>'+escape(g.sport)+'</span><span>'+escape(start)+'</span></span><span class="market-matchup">'+backdrop+teams+'</span></button>'+(movement||'<div class="market-movement-empty">Movement history unavailable</div>')+'<div class="market-price-board">'+prices+'</div><div class="market-game-footer"><span>Delayed pregame odds</span><span>'+verified.length+' verified '+(verified.length===1?"Signal":"Signals")+'</span></div>'+(isOpen?'<div class="market-game-detail">'+summary+'<h4>Signal picks</h4>'+(details||'<p>No Signal picks for this game.</p>')+(arb?'<p class="market-arb">Possible arbitrage · '+escape(arbSide(arb[0]))+' / '+escape(arbSide(arb[1]))+' · prices may change</p>':"")+splitMarkup+'</div>':"")+'</article>';
   }).join("");
   element.innerHTML='<div class="market-sports" role="group" aria-label="Filter by sport">'+buttons+'</div><div class="market-dates" role="group" aria-label="Filter by date">'+dates+'</div><div class="market-board-heading"><h2>Matchups</h2><span>DK · FD</span></div>'+(getGamesStatus()==="partial"?'<p class="market-board-empty" role="status">Some featured games are unavailable.</p>':getGamesStatus()==="unavailable"?'<p class="market-board-empty" role="status">Featured games unavailable.</p>':"")+(cards||'<p class="market-board-empty">No tracked games for this date.</p>')+'<p class="market-provider-credit"><a href="https://sharpapi.io" target="_blank" rel="noopener noreferrer">Data provided by SharpAPI</a></p>';
   if(toolbar)element.querySelector('.market-dates')?.after(toolbar);
  }
  element.addEventListener("click",event=>{
   const button=event.target.closest("button");if(!button)return;
   if(button.dataset.marketSport){sport=button.dataset.marketSport;draw()}
   else if(button.dataset.marketDay){date=button.dataset.marketDay;draw()}
   else if(button.dataset.marketGame){const key=button.dataset.marketGame;if(expanded.has(key))expanded.delete(key);else expanded.add(key);draw();[...element.querySelectorAll("[data-market-game]")].find(b=>b.dataset.marketGame===key)?.focus({preventScroll:true})}
  });
  return {render:draw};
 }
 root.SignalMarketBoard={mount,groupPicks,groupGames,eventQuotes,selectQuote,possibleArb,consensus};
})(globalThis);
