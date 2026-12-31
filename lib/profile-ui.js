globalThis.mountSignalProfiles=(function mountProfiles({getData,grade,today,getSourceUI}){
 const P=globalThis.SignalProfiles,S=globalThis.SignalSourcePreferences,$=id=>document.getElementById(id),root=$("sourceIdentity");
 let current=null,period="30",calendarMonth=null,calendarSelected=null;
 const e=v=>String(v??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 const pct=n=>n==null||!Number.isFinite(n)?"—":n.toFixed(1)+"%",units=n=>n==null||!Number.isFinite(n)?"—":(n>0?"+":"")+n.toFixed(2)+"u";
 const tone=n=>n>0?"green":n<0?"red":"gold";
 const safe=url=>typeof url==="string"&&/^https:\/\//i.test(url);
 const link=(url,label)=>safe(url)?'<a href="'+e(url)+'" target="_blank" rel="noopener noreferrer">'+e(label)+' ↗</a>':"";
 const dayOf=row=>row.settledDate||row.gameDate||row.date||"";
 function periodEntries(entries,period,todayValue){
  if(period==="all")return entries;
  const start=new Date(todayValue+"T12:00:00Z");start.setUTCDate(start.getUTCDate()-Number(period)+1);
  return entries.filter(item=>dayOf(item.row)>=start.toISOString().slice(0,10));
 }
 function fallbackDaily(entries,gradeFn,period,todayValue){
  const rows=periodEntries(entries,period,todayValue).filter(item=>item.settled&&safe(item.row.scoreUrl)&&["Win","Loss","Push"].includes(gradeFn(item.row)));
  const by=new Map();for(const item of rows){const day=dayOf(item.row),result=gradeFn(item.row);if(!by.has(day))by.set(day,{date:day,w:0,l:0,p:0,n:0,net:0});const point=by.get(day);if(result==="Win"){point.w++;point.net+=item.row.simulatedUnits??100/110}else if(result==="Loss"){point.l++;point.net+=item.row.simulatedUnits??-1}else if(result==="Push")point.p++;point.n++}
  return [...by.values()].sort((a,b)=>a.date.localeCompare(b.date));
 }
 function summary(data,person,entries,periodValue){
  const stored=globalThis.SignalSourceIntelligence?.stats(data,person.id,periodValue);
  if(stored?.n||stored?.row)return stored;
  return P.stats(periodEntries(entries,periodValue,today()),grade);
 }
 function dna(person,rows,todayValue){
  const only=new Set(rows.map(item=>item.row.id)),scope={includes:r=>only.has(r.id)};
  const intelligence=globalThis.SignalDNA?.buildHistory?.(getData(),todayValue,scope,period);
  if(!intelligence?.rows.length)return '<p class="identity-empty">No verified graded selections in this timeframe.</p>';
  const markets=intelligence.markets||[],sports=intelligence.sports||[],top=rows.filter(item=>item.row.sport).length;
  const axis=globalThis.SignalDNA?.radar?.(markets,metric=>"rate")||"";
  return '<div class="identity-dna-summary"><div><small>Source DNA sample</small><strong>'+e(intelligence.rows.length)+' selections</strong></div><div><small>Sport coverage</small><strong>'+e(sports.filter(x=>x.current?.n).length)+' leagues</strong></div><div><small>Sport-attributed</small><strong>'+e(top)+'</strong></div></div>'+axis+'<div class="identity-dna-bars">'+[...intelligence.sources.slice(0,3)].map(x=>'<div><b>'+e(x.label)+'</b><span>'+e(x.w+'–'+x.l+(x.p?'–'+x.p:''))+'</span><strong class="'+tone(x.net)+'">'+units(x.net)+'</strong></div>').join("")+'</div>';
 }
 function breakdown(entries,key){
  const grouped=new Map();
  for(const item of entries){const value=item.row[key]||"Unspecified";if(!grouped.has(value))grouped.set(value,[]);grouped.get(value).push(item)}
  const rows=[...grouped].map(([label,items])=>({label,...P.stats(items,grade)})).sort((a,b)=>b.n-a.n);
  if(!rows.length)return '<p class="identity-empty">No verified graded selections in this timeframe.</p>';
  return rows.map(row=>'<div class="identity-breakdown-row"><div><b>'+(key==="sport"?globalThis.SignalUIIcons?.sport(row.label)||"":"")+e(row.label)+'</b><small>'+e(row.n+" graded · "+row.w+"–"+row.l+(row.p?"–"+row.p:""))+'</small></div><strong class="'+tone(row.paper)+'">'+units(row.paper)+'</strong><span>'+pct(row.rate)+'</span></div>').join("");
 }
 function graph(entries,storedData){
  const daily=(storedData?.length?storedData:fallbackDaily(entries,grade,period,today())).filter(point=>period==="all"||point.date>=shift(today(),1-Number(period)));
  if(!daily.length)return '<div class="identity-chart-empty">No verified historical points in this timeframe.</div>';
  let cumulative=0,w=0,l=0,p=0;
  const points=daily.map(point=>{cumulative+=point.net;w+=point.w;l+=point.l;p+=point.p;return {...point,cumulative,w,l,p}});
  const low=Math.min(0,...points.map(x=>x.cumulative)),high=Math.max(0,...points.map(x=>x.cumulative)),x=i=>points.length===1?500:5+i*(990/(points.length-1)),y=n=>high===low?100:190-(n-low)/(high-low)*170;
  const steps=points.flatMap((point,i)=>i?[[x(i),y(points[i-1].cumulative)],[x(i),y(point.cumulative)]]:[[x(i),y(point.cumulative)]]);
  const line=steps.map(([px,py])=>px.toFixed(1)+","+py.toFixed(1)).join(" ");
  const area="M"+x(0)+" 190 L"+steps.map(([px,py])=>px.toFixed(1)+" "+py.toFixed(1)).join(" L")+" L"+x(points.length-1)+" 190 Z";
  return '<div class="identity-chart" data-identity-chart tabindex="0" aria-label="Performance graph. Touch or drag to inspect individual dates."><svg viewBox="0 0 1000 220" preserveAspectRatio="none" role="img" aria-label="Cumulative net units"><defs><linearGradient id="identityChartFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d8b85f" stop-opacity=".25"/><stop offset="1" stop-color="#d8b85f" stop-opacity="0"/></linearGradient></defs><path d="M5 '+y(0).toFixed(1)+'H995" class="identity-zero"/><path d="'+area+'" fill="url(#identityChartFill)"/><polyline points="'+line+'" class="identity-chart-line"/>'+(points.length===1?'<circle cx="500" cy="'+y(points[0].cumulative)+'" r="5" fill="#e1bf68"/>':"")+'</svg><div class="identity-crosshair" aria-hidden="true"><i></i><b></b></div><output class="identity-chart-tooltip" aria-live="polite"></output></div><div class="identity-chart-axis"><span>'+e(new Date(points[0].date+"T12:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",timeZone:"UTC"}))+'</span><span>'+e(new Date(points.at(-1).date+"T12:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",timeZone:"UTC"}))+'</span></div>';
 }
 function attachGraph(points,periodValue){
  const root=$("sourceIdentity")?.querySelector("[data-identity-chart]");if(!root)return;
  const filtered=(points||[]).filter(point=>periodValue==="all"||point.date>=shift(today(),1-Number(periodValue)));
  if(!filtered.length)return;
  let net=0,w=0,l=0,p=0;const values=filtered.map(point=>{net+=point.net;w+=point.w;l+=point.l;p+=point.p;return {...point,net,w,l,p}});
  const cross=root.querySelector(".identity-crosshair"),tip=root.querySelector("output"),low=Math.min(0,...values.map(v=>v.net)),high=Math.max(0,...values.map(v=>v.net));
  const show=index=>{
   index=Math.max(0,Math.min(values.length-1,index));const point=values[index],xp=values.length===1?50:.5+index/(values.length-1)*99,yp=high===low?45:86-(point.net-low)/(high-low)*77;
   cross.style.cssText="display:block;--identity-x:"+xp+"%;--identity-y:"+yp+"%;";
   tip.innerHTML='<b>'+e(globalThis.signalChartDate?.(point.date)||point.date)+'</b><strong class="'+tone(point.net)+'">'+units(point.net)+'</strong><small>'+point.w+'–'+point.l+(point.p?'–'+point.p:'')+' · '+(point.w+point.l+point.p)+' graded</small>';
   tip.classList.add("visible");
  };
  let active=false;const locate=ev=>{const rect=root.getBoundingClientRect(),clientX=ev.touches?.[0]?.clientX??ev.clientX,ratio=Math.max(0,Math.min(1,(clientX-rect.left)/rect.width));show(Math.round(ratio*(values.length-1)))};
  root.addEventListener("pointerdown",ev=>{active=true;root.setPointerCapture?.(ev.pointerId);locate(ev)});
  root.addEventListener("pointermove",ev=>{if(active)locate(ev)});
  root.addEventListener("pointerup",()=>{active=false});
  root.addEventListener("pointerleave",()=>{if(!active){cross.style.display="none";tip.classList.remove("visible")}});
  root.addEventListener("keydown",ev=>{if(!["ArrowLeft","ArrowRight"].includes(ev.key))return;ev.preventDefault();const current=Math.round((parseFloat(cross.style.getPropertyValue("--identity-x"))||0)/100*(values.length-1));show(current+(ev.key==="ArrowRight"?1:-1))});
  // Keep the compact graph unobstructed until the user inspects a point.
 }
 function moveMonth(value,offset){
  const d=new Date(value+"-01T12:00:00Z");d.setUTCMonth(d.getUTCMonth()+offset);return d.toISOString().slice(0,7)
 }
 function calendar(entries,daily,todayValue){
  const month=calendarMonth||todayValue.slice(0,7),first=month+"-01",last=shift(moveMonth(month,1)+"-01",-1);
  const visible=daily.filter(point=>point.date>=first&&point.date<=last&&point.date<=todayValue&&point.n>0);
  const byDay=new Map(visible.map(point=>[point.date,point]));
  const net=visible.reduce((sum,point)=>sum+point.net,0);
  const title=new Date(first+"T12:00:00Z").toLocaleDateString("en-US",{month:"long",year:"numeric",timeZone:"UTC"});
  const record=point=>point.w+"–"+point.l+(point.p?"–"+point.p:"");
  let cells=["S","M","T","W","T","F","S"].map(x=>'<div class="cal-weekday">'+x+'</div>').join("")+'<div aria-hidden="true"></div>'.repeat(new Date(first+"T12:00:00Z").getUTCDay());
  for(let day=1;day<=Number(last.slice(-2));day++){
   const key=month+"-"+String(day).padStart(2,"0"),point=byDay.get(key),cls=point?(point.net>0.000001?"win":point.net< -0.000001?"loss":"even"):"no-data";
   cells+='<button type="button" data-identity-day="'+key+'" class="cal-day '+cls+(key===calendarSelected?" selected":"")+(key===todayValue?" current":"")+'" aria-pressed="'+(key===calendarSelected)+'" aria-label="'+e(key+(point?", "+units(point.net)+", "+record(point):", No graded results"))+'"'+(key>todayValue?" disabled":"")+'><span class="cal-date">'+day+'</span>'+(point?'<strong class="cal-units">'+e(units(point.net))+'</strong><small class="cal-record">'+e(record(point))+'</small>':"")+'</button>';
  }
  const picked=calendarSelected&&calendarSelected.startsWith(month)?byDay.get(calendarSelected):null;
  const dayRows=picked?entries.filter(item=>item.settled&&dayOf(item.row)===calendarSelected&&safe(item.row.scoreUrl)&&["Win","Loss","Push"].includes(grade(item.row))):[];
  const details=picked?'<div class="identity-calendar-detail"><div class="identity-calendar-result"><b>'+e(new Date(picked.date+"T12:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",timeZone:"UTC"}))+'</b><strong class="'+tone(picked.net)+'">'+units(picked.net)+'</strong><span>'+e(record(picked))+'</span></div>'+dayRows.map(({row})=>'<div class="identity-calendar-pick"><span>'+e(row.selection||row.team)+'</span><b class="'+(grade(row)==="Win"?"green":grade(row)==="Loss"?"red":"muted")+'">'+e(grade(row))+'</b></div>').join("")+'</div>':"";
  return '<section class="identity-calendar" aria-label="Monthly performance calendar"><div class="identity-calendar-header"><h2>'+e(title)+'</h2><div class="identity-calendar-controls"><button class="btn" type="button" data-identity-month="-1" aria-label="Previous month">‹</button><button class="btn" type="button" data-identity-month="1" aria-label="Next month"'+(month>=todayValue.slice(0,7)?" disabled":"")+'>›</button><strong class="'+tone(net)+'">'+(visible.length?units(net):"—")+'</strong></div></div><div class="cal-grid identity-calendar-grid">'+cells+'</div>'+details+'</section>';
 }
 function capturedOdds(entries){
  const rows=entries.filter(item=>item.settled).sort((a,b)=>String(dayOf(b.row)).localeCompare(String(dayOf(a.row)))).slice(0,20);
  const comparable=rows.filter(item=>item.row.publicationQuote?.quotes?.length);
  if(!comparable.length)return '<p class="identity-empty">No captured DraftKings or FanDuel prices are available for these selections.</p>';
  return comparable.map(item=>{
   const row=item.row,quotes=row.publicationQuote.quotes.filter(q=>/draftkings|fanduel/i.test(q.bookmaker||q.sportsbook||""));
   const reported=row.quotedPrice;
   return quotes.length?'<div class="identity-odds-row"><div><b>'+e(row.selection||row.team)+'</b><small>'+e([row.sport,dayOf(row)].filter(Boolean).join(" · "))+'</small></div><span><small>Reported</small><b>'+e(Number.isFinite(reported)?(reported>0?"+":"")+reported:"—")+'</b></span>'+quotes.map(q=>{const price=q.price??q.odds??q.odds_american;return '<span><small>'+e(/fan/i.test(q.bookmaker||q.sportsbook)?"FanDuel":"DraftKings")+'</small><b>'+e(Number.isFinite(price)?(price>0?"+":"")+price:"—")+'</b></span>'}).join("")+'</div>':"";
  }).join("")||'<p class="identity-empty">No DraftKings or FanDuel quote matched these selections.</p>';
 }
 function recent(entries,verifyOnly=false){
  const rows=entries.filter(item=>!verifyOnly||item.quality==="verified").slice().sort((a,b)=>String(dayOf(b.row)).localeCompare(String(dayOf(a.row)))).slice(0,verifyOnly?10:30);
  if(!rows.length)return '<p class="identity-empty">No '+(verifyOnly?"verified selections":"historical graded results")+' in this timeframe.</p>';
  return rows.map(item=>{const r=item.row,result=item.settled?safe(r.scoreUrl)?grade(r):"Pending":"Upcoming",cls=result.toLowerCase();return '<details class="identity-pick"><summary><span><b>'+e(r.selection||r.team)+'</b><small>'+e([r.sport,r.market,dayOf(r)].filter(Boolean).join(" · "))+'</small></span><strong class="'+cls+'">'+e(result)+'</strong><span aria-hidden="true">⌄</span></summary><div><p>'+e(r.reason||"No additional commentary recorded.")+'</p><div class="identity-pick-facts"><span>Reported odds <b>'+e(Number.isFinite(r.quotedPrice)?(r.quotedPrice>0?"+":"")+r.quotedPrice:"—")+'</b></span><span>Reported stake <b>'+e(Number.isFinite(r.reportedUnits)?r.reportedUnits+"u":"—")+'</b></span><span>Book <b>'+e(r.quotedBookmaker||"—")+'</b></span></div><div class="profile-links">'+link(r.sourceUrl,"Original source")+link(r.scoreUrl,"Verified result")+'</div></div></details>'}).join("");
 }
 function streaks(entries){
  let current="",run=0,bestWin=0,bestLoss=0;
  const ordered=entries.slice().sort((a,b)=>String(dayOf(a.row)).localeCompare(String(dayOf(b.row)))||String(a.row.id).localeCompare(String(b.row.id)));
  for(const item of ordered){const value=grade(item.row);if(!["Win","Loss"].includes(value))continue;if(value===current)run++;else{current=value;run=1}if(value==="Win")bestWin=Math.max(bestWin,run);else bestLoss=Math.max(bestLoss,run)}
  return {currentWin:current==="Win"?run:0,currentLoss:current==="Loss"?run:0,bestWin,bestLoss};
 }
 function shift(todayValue,offset){const date=new Date(todayValue+"T12:00:00Z");date.setUTCDate(date.getUTCDate()+offset);return date.toISOString().slice(0,10)}
 function draw(){
  if(!current||!root)return;
  const data=getData(),person=S.cards(data).find(source=>source.id===current);
  if(!person){root.innerHTML='<button type="button" data-identity-close>‹ Sources</button>';return}
  const show=person.kind!=="person";
  const entries=show
   ? [...(data.history||[]).map(row=>({row,settled:true})),...(data.pendingPicks||[]).map(row=>({row,settled:false}))]
      .filter(({row})=>row.source===person.name).map(item=>({...item,id:current,quality:P.quality(item.row)}))
   : P.collect(data).filter(item=>item.id===current);
  const windowed=periodEntries(entries,period,today()),stored=globalThis.SignalSourceIntelligence?.stats(data,current,period),m=summary(data,person,entries,period);
  const graded=windowed.filter(item=>item.settled),recentVerified=entries.filter(item=>item.quality==="verified"&&!item.settled),followed=S.enabled(getSourceUI()?.getPreferences()||S.read(localStorage),person);
  const daily=globalThis.SignalSourceIntelligence?.daily(data,current)||[],graphDaily=daily.length?daily:fallbackDaily(entries,grade,"all",today()),streak=streaks(graded),storedStreak=stored?.row?.intelligence?.streaks;
  const record=m.w+"–"+m.l+(m.p?"–"+m.p:""),podcasts=show?[person.name]:[...(person.feeds||[]),person.feed].filter((value,index,array)=>value&&array.indexOf(value)===index),sourceRows=(data.sources||[]).filter(source=>podcasts.includes(source.name));
  root.innerHTML='<div class="identity-back"><button type="button" class="identity-back-button" data-identity-close>‹ Sources</button><span>Source Identity</span></div><section class="identity-hero"><div class="identity-person">'+(globalThis.SignalUIIcons?.avatar(person.name,person.mark,"identity-avatar",person.feed||person.name)||"")+'<div><small class="identity-kicker">'+(show?'Podcast record':'Verified individual record')+'</small><h1>'+e(person.name)+'</h1><p>'+e(podcasts.join(" · "))+'</p><div class="profile-sports">'+person.sports.map(s=>'<span class="signal-source-sport">'+(globalThis.SignalUIIcons?.sport(s)||"")+e(s)+'</span>').join("")+'</div></div></div><button type="button" class="btn identity-follow '+(followed?"is-following":"")+'" data-identity-follow aria-pressed="'+followed+'">'+(followed?"✓ Following":"+ Follow")+'</button></section><section class="identity-primary" aria-label="Primary performance"><div class="identity-metrics"><div><small>Net units</small><strong class="'+tone(m.paper??m.net)+'">'+units(m.paper??m.net)+'</strong></div><div><small>ROI</small><strong class="'+tone(m.roi)+'">'+pct(m.roi)+'</strong></div><div><small>Win percentage</small><strong>'+pct(m.rate)+'</strong></div><div><small>Record</small><strong>'+e(record)+'</strong></div><div><small>Total graded</small><strong>'+e(m.n||0)+'</strong></div></div><div class="identity-chart-head"><div><h2>Performance</h2><small>Simulated 1u at recorded units where available</small></div><div class="identity-periods" role="group" aria-label="Performance timeframe">'+["7","14","30","60","all"].map(p=>'<button type="button" data-identity-period="'+p+'" class="'+(period===p?"active":"")+'" aria-pressed="'+(period===p)+'">'+(p==="all"?"ALL":p+"D")+'</button>').join("")+'</div></div>'+graph(entries,graphDaily)+'</section>'+calendar(entries,graphDaily,today())+'<div class="identity-trays"><details open class="identity-tray"><summary><span class="identity-tray-icon">⌖</span><span><b>Performance breakdown</b><small>Sport, league and bet type</small></span><i>⌄</i></summary><div class="identity-tray-grid"><section><h3>Sports & leagues</h3>'+breakdown(graded,"sport")+'</section><section><h3>Bet types</h3>'+breakdown(graded,"market")+'</section></div></details><details class="identity-tray"><summary><span class="identity-tray-icon">⌖</span><span><b>Betting profile</b><small>Favorites, underdogs, overs and unders</small></span><i>⌄</i></summary><div class="identity-tendencies">'+[["Favorites",graded.filter(x=>["spread","spreads","puck line","run line"].includes(String(x.row.market).toLowerCase())&&x.row.line<0).length],["Underdogs",graded.filter(x=>["spread","spreads","puck line","run line"].includes(String(x.row.market).toLowerCase())&&x.row.line>0).length],["Overs",graded.filter(x=>/total/i.test(x.row.market||"")&&String(x.row.direction).toLowerCase()==="over").length],["Unders",graded.filter(x=>/total/i.test(x.row.market||"")&&String(x.row.direction).toLowerCase()==="under").length]].map(([name,value])=>'<div><strong>'+value+'</strong><small>'+name+'</small></div>').join("")+'</div><div class="identity-streaks">'+[["Current winning streak",storedStreak?.currentWin??streak.currentWin],["Current losing streak",storedStreak?.currentLoss??streak.currentLoss],["Historical winning streak",storedStreak?.bestWin??streak.bestWin],["Historical losing streak",storedStreak?.bestLoss??streak.bestLoss]].map(([label,value])=>'<div><small>'+label+'</small><strong>'+value+'</strong></div>').join("")+'</div></details><details class="identity-tray"><summary><span class="identity-tray-icon">⌖</span><span><b>Individual Source DNA</b><small>Identity-specific historical pattern</small></span><i>⌄</i></summary><div class="identity-dna">'+dna(person,graded,today())+'</div></details><details class="identity-tray"><summary><span class="identity-tray-icon">⌖</span><span><b>Original vs captured odds</b><small>DraftKings and FanDuel when available</small></span><i>⌄</i></summary>'+capturedOdds(graded)+'</details><details class="identity-tray"><summary><span class="identity-tray-icon">⌖</span><span><b>Verified selections</b><small>'+recentVerified.length+' upcoming · '+graded.length+' graded in view</small></span><i>⌄</i></summary>'+recent([...recentVerified.map(item=>({...item,settled:false})),...graded],true)+'</details><details class="identity-tray"><summary><span class="identity-tray-icon">⌖</span><span><b>Historical graded results</b><small>All verified results in this timeframe</small></span><i>⌄</i></summary>'+recent(graded)+'</details><details class="identity-tray"><summary><span class="identity-tray-icon">⌖</span><span><b>Podcasts</b><small>Associated sources</small></span><i>⌄</i></summary><div class="identity-sources">'+sourceRows.map(source=>'<div><span>'+globalThis.SignalUIIcons?.sourceBadge(source.name,"identity-source-art")+'</span><div><b>'+e(source.name)+'</b>'+'</div></div>').join("")+'</div></details></div>';
  attachGraph(graphDaily,period);
 }
 function open(id){current=id;period="30";calendarMonth=today().slice(0,7);calendarSelected=null;draw()}
 root.addEventListener("click",ev=>{
  const monthButton=ev.target.closest("[data-identity-month]");if(monthButton){const next=moveMonth(calendarMonth||today().slice(0,7),Number(monthButton.dataset.identityMonth));if(next<=today().slice(0,7)){calendarMonth=next;calendarSelected=null;draw();root.querySelector('[data-identity-month="'+monthButton.dataset.identityMonth+'"]')?.focus({preventScroll:true})}return}
  const dayButton=ev.target.closest("[data-identity-day]");if(dayButton){calendarSelected=calendarSelected===dayButton.dataset.identityDay?null:dayButton.dataset.identityDay;draw();root.querySelector('[data-identity-day="'+dayButton.dataset.identityDay+'"]')?.focus({preventScroll:true});return}
  const periodButton=ev.target.closest("[data-identity-period]");if(periodButton){period=periodButton.dataset.identityPeriod;draw();root.querySelector('[data-identity-period="'+period+'"]')?.focus({preventScroll:true});return}
  if(ev.target.closest("[data-identity-close]")){document.dispatchEvent(new CustomEvent("signal-source-back"));return}
  if(ev.target.closest("[data-identity-follow]")){const person=S.cards(getData()).find(source=>source.id===current),ui=getSourceUI();if(!person||!ui)return;ui.setFollow(person.id,!S.enabled(ui.getPreferences(),person));draw()}
 });
 return {open,refresh:draw,getCurrent:()=>current};
});
