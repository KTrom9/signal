// Shared daily Signal/DNA presentation. Counts verified independent source records, not probabilities.
(function(root){
 const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 function browserEvidenceUrl(value){
  if(typeof value!=="string")return null;
  try{const u=new URL(value);if(u.protocol!=="https:"||u.username||u.password)return null;
   if(/^(?:rss|feeds)\.[^.]+\./i.test(u.hostname)||/(?:^|\/)(?:rss|feed|feeds)(?:\/|$)|\.(?:rss|xml|atom)$/i.test(u.pathname))return null;
   return value;
  }catch{return null}
 }
 const norm=v=>String(v??"").trim().toLowerCase();
 const dayOf=r=>new Date(r.startTime).toLocaleDateString("en-CA",{timeZone:"America/Detroit"});
 function groups(data,today,scope,now=Date.now()){
  const picks=root.SignalProfiles?.collect(data)||[],byKey=new Map();
  for(const item of picks){
   const r=item.row;
   if(item.settled||item.quality!=="verified"||!item.key||!r.source||!(Date.parse(r.startTime)>now)||dayOf(r)!==today||(scope&&!scope.includes(r)))continue;
   // Date/start appended so distinct events cannot be merged by the legacy key.
   const key=JSON.stringify([item.key,Date.parse(r.startTime)]),group=byKey.get(key)||{key,row:r,items:[],people:new Set(),sources:new Set()};
   if(group.people.has(item.id)||group.sources.has(norm(r.source)))continue;
   group.people.add(item.id);group.sources.add(norm(r.source));group.items.push(item);byKey.set(key,group);
  }
  return [...byKey.values()].sort((a,b)=>b.items.length-a.items.length||Date.parse(a.row.startTime)-Date.parse(b.row.startTime)||a.key.localeCompare(b.key));
 }
 function opposed(a,b){
  let x,y;try{x=JSON.parse(JSON.parse(a.key)[0]);y=JSON.parse(JSON.parse(b.key)[0])}catch{return false}
  if(x[0]!==y[0]||x[1]!==y[1]||Date.parse(a.row.startTime)!==Date.parse(b.row.startTime))return false;
  if(x[1]==="moneyline")return x[2]!==y[2];
  if(x[1].includes("spread"))return x[2]!==y[2]&&x[3]===-y[3];
  if(x[1].includes("total"))return x[2]===y[2]&&x[3]!==y[3]&&x[4]===y[4];
  return false;
 }
 function split(groups){
  const pairs=[];
  for(let i=0;i<groups.length;i++)for(let j=i+1;j<groups.length;j++){
   const a=groups[i],b=groups[j];if(!opposed(a,b))continue;
   // Exclude people/shows that appear on both sides, rather than count them twice.
   const left=a.items.filter(p=>!b.people.has(p.id)&&!b.sources.has(norm(p.row.source))),right=b.items.filter(p=>!a.people.has(p.id)&&!a.sources.has(norm(p.row.source)));
   if(left.length&&right.length)pairs.push({a,b,left,right});
  }
  return pairs.sort((a,b)=>b.left.length+b.right.length-a.left.length-a.right.length||Math.abs(a.left.length-a.right.length)-Math.abs(b.left.length-b.right.length))[0];
 }
 const initials=name=>String(name||"").trim().split(/\s+/).slice(0,2).map(x=>x[0]).join("").toUpperCase();
 const mark=(sport,name)=>root.SignalUIIcons?.teamBadge(sport,name)||root.SignalUIIcons?.sport?.(sport)||'<span class="signal-team-art sdna-fallback-team" aria-hidden="true">'+esc(initials(name))+'</span>';
 const art=r=>mark(r.sport,r.team),opp=r=>mark(r.sport,r.opponent);
 const stamp=r=>{
  const start=Date.parse(r.startTime||"");
  if(Number.isFinite(start)){
   return new Date(start).toLocaleString("en-US",{
    timeZone:"America/Detroit",
    weekday:"short",month:"short",day:"numeric",
    hour:"numeric",minute:"2-digit"
   })+" ET";
  }
  if(r.gameDate){
   return new Date(r.gameDate+"T12:00:00Z").toLocaleDateString("en-US",{
    timeZone:"UTC",weekday:"short",month:"short",day:"numeric"
   })+" · Time pending";
  }
  return "Game date pending";
 };
 function matchup(r){return '<div class="sdna-matchup">'+art(r)+opp(r)+'</div><div class="sdna-match-name">'+esc(r.team+" vs "+r.opponent)+'</div><small class="sdna-time">'+esc(r.sport+" · "+stamp(r))+'</small>'}
 const bars=n=>'<div class="sdna-segments" aria-hidden="true">'+Array.from({length:Math.min(n,8)},()=>'<i></i>').join("")+'</div>';
 const avatars=g=>'<div class="sdna-avatars">'+g.items.slice(0,8).map(({row:r})=>root.SignalUIIcons?.avatar(r.handicapper||r.host||r.source,String(r.source).slice(0,2).toUpperCase(),"sdna-avatar",r.source)||"").join("")+'</div>';
 const evidence=g=>'<details class="sdna-evidence"><summary>View sources <span>›</span></summary>'+g.items.map(({row:r})=>'<a href="'+esc(r.sourceUrl)+'" target="_blank" rel="noopener noreferrer">'+esc((r.handicapper||r.host||r.source)+" · "+r.source)+'</a>').join("")+'</details>';
 // The hero must remain useful even when no two sources agree. This is a published
 // selection, not an algorithmic recommendation, and it never invents a count.
 function featured(data,today,scope,now=Date.now()){
  const settled=new Set((data.history||[]).map(r=>r.id).filter(Boolean));
  return (data.pendingPicks||[]).filter(r=>r.selection&&r.source&&r.team&&r.opponent&&typeof r.sourceUrl==="string"&&/^https:\/\//i.test(r.sourceUrl)&&!settled.has(r.id)&&!/^settled$|^win$|^loss$|^push$|^void$|^won$|^lost$|^cancelled$|^canceled$/i.test(String(r.status||r.result||""))&&Date.parse(r.startTime)>now&&(!scope||scope.includes(r))).sort((a,b)=>Date.parse(a.startTime)-Date.parse(b.startTime)||String(a.id||a.selection).localeCompare(String(b.id||b.selection)))[0]||null;
 }
 function featureMarkup(r,today,getQuotes){
  const odds=r.quotedPrice??r.reportedOdds,price=typeof odds==="number"&&Math.abs(odds)>=100?(odds>0?"+":"")+odds:"";
  const date="";
  const name=r.handicapper||r.host||r.source;
  return matchup(r).replace('<small class="sdna-time">'+esc(r.sport+" · "+stamp(r)),'<small class="sdna-time">'+esc(date+r.sport+" · "+stamp(r)))+'<strong class="sdna-selection sdna-feature-pick">'+esc(r.selection)+'</strong><div class="sdna-feature-source">'+(root.SignalUIIcons?.avatar(name,String(r.source).slice(0,2).toUpperCase(),"sdna-avatar",r.source)||"")+'<span>'+esc(r.source)+(price?' · '+esc(price):"")+'</span></div>'+publicOddsControls(r,getQuotes);
 }
 // Rank verified, independent same-day selections. This is an evidence ordering, not a win probability.
 function rankPOTD(data,today,scope,now=Date.now(),getQuotes=()=>[]){
  const candidates=groups(data,today,scope,now);
  const history=(root.SignalProfiles?.collect(data)||[]).filter(x=>x.settled&&x.quality==="verified"&&/^https:\/\//i.test(x.row.scoreUrl||"")&&["win","loss"].includes(norm(x.row.result))&&isDay(x.row.settledDate||x.row.gameDate||x.row.date)&&(x.row.settledDate||x.row.gameDate||x.row.date)<today);
  const rate=rows=>{const w=rows.filter(x=>norm(x.row.result)==="win").length,n=rows.length;return {w,n,adjusted:(w+5)/(n+10)}};
  return candidates.map(g=>{
   const opposing=new Set(),opposingShows=new Set();
   for(const h of candidates)if(opposed(g,h))for(const x of h.items)if(!g.people.has(x.id)&&!g.sources.has(norm(x.row.source))&&!opposingShows.has(norm(x.row.source))){opposing.add(x.id);opposingShows.add(norm(x.row.source))}
   const own=history.filter(x=>g.people.has(x.id)),specific=own.filter(x=>norm(x.row.sport)===norm(g.row.sport)&&market(x.row)===market(g.row));
   const overall=rate(own),specialty=rate(specific);
   const quotes=g.items.flatMap(x=>getQuotes(x.row)||[]).filter(q=>!q.stale&&Number.isFinite(q.price)&&Math.abs(q.price)>=100&&Date.parse(q.start)>now);
   const isMoney=market(g.row)==="Moneyline";
   const exact=quotes.filter(q=>isMoney?q.line==null:q.line===g.row.line);
   const best=exact.sort((a,b)=>b.price-a.price)[0]||null;
   // Market evidence: compare only same-line prices against a reported price,
   // or a compatible spread/total line against the reported line.
   let marketEvidence=0.5;
   const original=g.row.quotedPrice??g.row.reportedOdds;
   if(best&&Number.isFinite(original)&&Math.abs(original)>=100)marketEvidence=best.price>original?1:best.price<original?0:0.5;
   else if(!best&&Number.isFinite(g.row.line)&&quotes.length){
    const moves=quotes.filter(q=>Number.isFinite(q.line)).map(q=>q.market==="spreads"?q.line-g.row.line:q.market==="totals"?(norm(g.row.direction)==="over"?g.row.line-q.line:norm(g.row.direction)==="under"?q.line-g.row.line:0):0);
    if(moves.length)marketEvidence=Math.max(...moves)>0?1:Math.max(...moves)<0?0:0.5;
   }
   const score=40*Math.min(g.items.length/4,1)+30*overall.adjusted+15*specialty.adjusted+10*marketEvidence+5*g.items.length/(g.items.length+opposing.size);
   return {...g,score,overall,specialty,opponents:opposing.size,best};
  }).sort((a,b)=>b.score-a.score||b.items.length-a.items.length||Date.parse(a.row.startTime)-Date.parse(b.row.startTime)||a.key.localeCompare(b.key));
 }
 // Owner-only shared slip controls. No provider call until a user taps a tile.
 const slipCache=new Map();
 const slipKey=v=>JSON.stringify([v.id,v.eventId,v.sport,v.start,v.market,v.team,v.book,v.line]);
 const signed=v=>v>0?'+'+v:String(v);
 function potdLine(r){const m=market(r);return m==='Moneyline'?'ML':m==='Totals'?(norm(r.direction)==='over'?'O':'U')+r.line:signed(r.line)}
 function potdTeamStyle(r){
  if(!r)return '';
  const teamColor=name=>{const c=root.SignalUIIcons?.potdTeamColor?.(r.sport,name)||root.SignalUIIcons?.team?.(r.sport,name)?.color;return /^#[0-9a-f]{6}$/i.test(c||'')?c:'#68615a';};
  return ' style="--potd-team:'+teamColor(r.team)+';--potd-opponent:'+teamColor(r.opponent)+'"';
 }
 function potdExactQuote(r,q,now=Date.now()){
  const m=market(r),type=m==='Moneyline'?'h2h':m==='Spreads'?'spreads':m==='Totals'?'totals':null;
  const teamKey=name=>root.SignalUIIcons?.team?.(r.sport,name)?.id??norm(name);
  const observed=Date.parse(q?.observedAt);
  return !!type&&validBook(q)&&!q.stale&&!q.frozen&&q.market===type&&q.sport===r.sport&&
   (!r.independentPOTD||q.eventId===r.eventId)&&
   Math.abs(Date.parse(q.start)-Date.parse(r.startTime))<=900000&&
   (type==='h2h'?q.line===null:q.line===r.line)&&
   (type==='totals'?norm(q.team)===norm(r.direction):teamKey(q.team)===teamKey(r.team))&&
   observed<=now&&now-observed<=3600000;
 }
 function potdBestQuote(r,rows,now=Date.now()){
  const valid=rows.filter(q=>potdExactQuote(r,q,now));
  if(new Set(valid.map(q=>q.bookmaker)).size!==2)return null;
  const a=valid.filter(q=>q.bookmaker==='draftkings'),b=valid.filter(q=>q.bookmaker==='fanduel');
  if(new Set(a.map(q=>q.price)).size!==1||new Set(b.map(q=>q.price)).size!==1||a[0].price===b[0].price)return null;
  return a[0].price>b[0].price?a[0]:b[0];
 }
 function potdBookName(book){return book==='draftkings'?'DraftKings':book==='fanduel'?'FanDuel':'';}
 function potdBestBadge(q,best){return q&&best&&q.bookmaker===best.bookmaker&&q.price===best.price&&q.line===best.line?'<span class="potd-best-odds">BEST ODDS</span>':'';}
 // Only quote-level estimates from the exact displayed price are current.
 function evText(ev,now=Date.now(),historical=false){
  if(!ev||!Number.isFinite(ev.conditionalEV)||(!historical&&!(Date.parse(ev.observedAt)<=now&&now-Date.parse(ev.observedAt)<=3600000)))return '';
  const v=ev.conditional?ev.conditionalEV:ev.ev;
  if(!Number.isFinite(v))return '';
  return (v>0?'+':'')+(v*100).toFixed(2)+'% '+(ev.conditional?'EV excl. push':'est. EV');
 }
 function quoteEV(q,now=Date.now()){
  return q&&!q.stale&&!q.frozen&&Date.parse(q.start)>now&&q.estimatedEV?.price===q.price&&q.estimatedEV?.line===q.line?evText(q.estimatedEV,now):'';
 }
 function evMarkup(q,now=Date.now()){
  const label=quoteEV(q,now);
  return label?'<small class="signal-ev" title="Estimated from the other sportsbook; not a guaranteed edge">'+esc(label)+'</small>':'';
 }
 function slipTile(payload,{value,odds,logo,label,enabled=true,moneyline=false,stale=false,quote=null,hero=false,best=null,showEV=true}){
  const cached=slipCache.get(slipKey(payload)),good=enabled&&cached&&cached.expiresAt>Date.now();
  const price=good?cached.price:odds,shown=moneyline&&good?signed(price):value;
  const badge=hero&&(!good||price===quote?.price)?potdBestBadge(quote,best):'';
  const values=badge+'<span class="market-quote-values"><b>'+esc(shown)+'</b>'+(moneyline?'':'<small>'+esc(Number.isFinite(price)?signed(price):'Check odds')+'</small>')+(showEV&&!hero&&(!good||price===quote?.price)?evMarkup(quote):'')+'</span>'+logo+(!good&&stale?'<span class="market-quote-stale" aria-hidden="true">Last seen</span>':'');
  const attrs=' class="market-quote-tile" data-book="'+payload.book+'"'+(hero&&good&&price!==quote?.price?' data-potd-price-changed="true"':'')+(moneyline?' data-slip-moneyline="true"':'')+' '+(enabled?'data-potd-slip="'+esc(JSON.stringify(payload))+'"':'disabled');
  if(good)return '<a'+attrs+' href="'+esc(cached.url)+'" data-potd-expiry="'+cached.expiresAt+'" rel="noopener noreferrer" aria-label="'+esc(label+' · Open verified bet slip')+'">'+values+'</a>';
  return '<button type="button"'+attrs+' aria-label="'+esc(label+' · Check odds')+'">'+values+'</button>';
 }
 function pilotControls(g,getQuotes,pilot,useMarket=false,hero=false,best=null){
  const r=g.row,m=market(r),ml=m==='Moneyline',eligible=/^(?:moneyline|h2h|money line|spread|spreads|puck line|run line|total|totals)$/i.test(r.market||'')&&!!r.id&&Date.parse(r.startTime)>Date.now()&&['Moneyline','Spreads','Totals'].includes(m)&&(ml||Number.isFinite(r.line))&&(m!=='Totals'||['over','under'].includes(norm(r.direction)));
  if(!eligible)return '';
  const marketKey=ml?'h2h':m==='Totals'?'totals':'spreads';
  const marketPayload=q=>q?.eventId&&q.sport===r.sport&&q.market===marketKey&&q.team&&typeof q.start==='string'?{eventId:q.eventId,sport:q.sport,start:q.start,market:q.market,team:q.team,line:q.line,book:q.bookmaker}:null;
  const matches=g.items.flatMap(x=>getQuotes?.(x.row)||[]).filter(q=>!q.stale&&Date.parse(q.start)>Date.now()&&(ml?q.line===null:q.line===r.line||!r.independentPOTD&&useMarket&&Number.isFinite(q.line)&&marketPayload(q)));
  const lineLabel=potdLine(r);
  return '<div class="potd-tiles" data-slip-controls>'+['draftkings','fanduel'].map(book=>{
   const quote=matches.find(q=>q.bookmaker===book),marketSelection=useMarket&&marketPayload(quote),payload=marketSelection||{id:r.id,book,line:ml?null:r.line};
   if(r.independentPOTD&&!marketSelection){
    const logo=root.SignalUIIcons?.book(book)||book;
    return '<button type="button" class="market-quote-tile" data-book="'+book+'" disabled>'+
     '<span class="market-quote-values"><b>'+esc(lineLabel)+'</b>'+
     '<small>Unavailable</small></span>'+logo+'</button>';
   }
   const shown=marketSelection&&!ml?(m==='Totals'?(norm(r.direction)==='over'?'O':'U')+quote.line:signed(quote.line)):lineLabel;
   const label=(book==='fanduel'?'FanDuel':'DraftKings')+' '+shown,logo=root.SignalUIIcons?.book(book)||'<span class="signal-book-mark '+(book==='fanduel'?'fd':'dk')+'">'+(book==='fanduel'?'FD':'DK')+'</span>';
   return slipTile(payload,{value:hero&&ml&&quote?signed(quote.price):shown,odds:quote?.price,logo,label,enabled:pilot,quote,moneyline:hero&&ml&&!!quote,hero,best});
  }).join('')+'</div><small class="potd-status" data-potd-slip-status role="status"></small>';
 }
 function publicOddsControls(row,getQuotes,hero=false,best=null){
  const rows=(getQuotes?.(row)||[]).filter(q=>validBook(q)&&(!hero||!q.stale&&!q.frozen));
  const tile=['draftkings','fanduel'].map(book=>{
   const q=rows.find(item=>item.bookmaker===book),label=book==='draftkings'?'DraftKings':'FanDuel',logo=root.SignalUIIcons?.book(book)||'<span class="signal-book-mark '+(book==='fanduel'?'fd':'dk')+'">'+(book==='fanduel'?'FD':'DK')+'</span>';
   const lineValue=q?(q.line===null?'ML':signed(q.line)): 'Open',price=q?signed(q.price):(book==='draftkings'?'DK':'FD');
   return '<a class="market-quote-tile" data-book="'+book+'" href="https://sportsbook.'+(book==='draftkings'?'draftkings':'fanduel')+'.com/" target="_blank" rel="noopener noreferrer" aria-label="'+esc(q?label+' · '+lineValue+' · '+price:'Open '+label+' sportsbook')+'">'+(hero?potdBestBadge(q,best):'')+'<span class="market-quote-values"><b>'+esc(hero&&q?.line===null?price:lineValue)+'</b>'+(hero&&q?.line===null?'':'<small>'+esc(price)+'</small>')+(hero?'':evMarkup(q))+'</span>'+logo+'</a>';
  }).join('');
  return '<div class="potd-tiles" data-live-market-quotes>'+tile+'</div>';
 }
 function validBook(q){return q&&['draftkings','fanduel'].includes(q.bookmaker)&&Number.isFinite(q.price)&&Math.abs(q.price)>=100&&Date.parse(q.start)>Date.now()}
 function pickSlipControls(row,getQuotes){return pilotControls({row,items:[{row}]},getQuotes,true,true)}
 async function prepareSlip(ev,container){
  let button=ev.target.closest?.('[data-potd-slip]');if(!button||button.disabled)return;
  const scope=button.closest('[data-slip-scope],.reference-pick,.sdna-hero,.market-game')||container;
  const status=scope.querySelector('[data-potd-slip-status]');
  let payload;try{payload=JSON.parse(button.dataset.potdSlip)}catch{return}
  if(button.dataset.potdExpiry){
   if(Number(button.dataset.potdExpiry)>Date.now())return;
   ev.preventDefault();slipCache.delete(slipKey(payload));
   const retry=container.ownerDocument.createElement('button');retry.type='button';retry.className=button.className;retry.dataset.book=payload.book;retry.dataset.potdSlip=button.dataset.potdSlip;if(button.dataset.slipMoneyline)retry.dataset.slipMoneyline='true';
   while(button.firstChild)retry.appendChild(button.firstChild);button.replaceWith(retry);button=retry;
  }
  ev.preventDefault();
  const priceEl=button.querySelector(button.dataset.slipMoneyline?'b':'small'),prior=priceEl?.textContent;button.disabled=true;if(priceEl)priceEl.textContent='Checking…';if(status)status.textContent='';
  try{
   const res=await fetch('/api/account?action=potd-link',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
   const result=await res.json();if(!res.ok)throw Error(result.error||'Link unavailable');
   const url=new URL(result.url);if(url.protocol!=='https:'||url.username||url.password||url.port||url.hostname!==(payload.book==='fanduel'?'sportsbook.fanduel.com':'sportsbook.draftkings.com')||!Number.isFinite(result.expiresAt)||result.expiresAt<=Date.now()||!Number.isFinite(result.price))throw Error('Invalid link');
   for(const [k,v] of slipCache)if(v.expiresAt<=Date.now())slipCache.delete(k);
   if(slipCache.size>=150)slipCache.delete(slipCache.keys().next().value);
   slipCache.set(slipKey(payload),result);
   const a=container.ownerDocument.createElement('a');a.className='market-quote-tile';a.dataset.book=payload.book;a.dataset.potdSlip=button.dataset.potdSlip;a.dataset.potdExpiry=result.expiresAt;if(button.dataset.slipMoneyline)a.dataset.slipMoneyline='true';a.href=url.href;a.rel='noopener noreferrer';a.setAttribute('aria-label','Open verified bet slip');if(priceEl)priceEl.textContent=signed(result.price);button.querySelector('.market-quote-stale')?.remove();if(scope.classList?.contains('sdna-hero')&&String(prior)!==signed(result.price)){scope.querySelectorAll('.potd-best-odds,.potd-ev-current').forEach(el=>el.remove());}while(button.firstChild)a.appendChild(button.firstChild);button.replaceWith(a);if(status)status.textContent='Tap again to open slip';
  }catch(err){button.disabled=false;if(priceEl)priceEl.textContent=prior;if(status)status.textContent=err.message||'Link unavailable'}
 }

 // Same 104-unit SVG geometry, glow layers and rounded arc as FlexCue Today's Flex.
 // A Signal score is a rating out of 100, not a percentage probability.
 function potdScoreDial(intelligence){
  const valid=Number.isFinite(intelligence?.score)&&intelligence.score>=0&&intelligence.score<=100;
  const score=valid?Math.round(intelligence.score):null,rating=valid?(intelligence.rating||""):"Pending";
  const p=score??0,radius=40,stroke=8,c=2*Math.PI*radius,offset=c*(1-p/100);
  const arc=(color,w,opacity,extra='')=>'<circle cx="52" cy="52" r="'+radius+'" fill="none" stroke="'+color+'" stroke-width="'+w+'" stroke-linecap="round" stroke-dasharray="'+c+'" stroke-dashoffset="'+offset+'" opacity="'+opacity+'" '+extra+'/>';
  const angle=p/100*2*Math.PI,tipX=52+radius*Math.cos(angle),tipY=52+radius*Math.sin(angle);
  const tip=p>0&&p<100?'<circle cx="'+tipX+'" cy="'+tipY+'" r="3.5" fill="#fff0b4" stroke="#f5d97c" stroke-width="1" filter="url(#potdPointGlow)"/>':'';
  return '<div class="potd-score-dial" style="--signal-score:'+p+'%" role="img" aria-label="'+esc(valid?'Signal score '+score+' out of 100, '+rating:'Signal score pending')+'">'+
   '<svg viewBox="0 0 104 104" aria-hidden="true"><defs><filter id="potdRingGlow" x="-80%" y="-80%" width="260%" height="260%" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="7"/></filter><filter id="potdRingNearGlow" x="-80%" y="-80%" width="260%" height="260%" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="2.6"/></filter><filter id="potdPointGlow" x="-100%" y="-100%" width="300%" height="300%" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="3.2" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs><circle cx="52" cy="52" r="'+radius+'" fill="none" stroke="#ffffff" stroke-opacity=".09" stroke-width="'+stroke+'"/>'+
   (p>0?arc('#d4af37',17,.88,'filter="url(#potdRingGlow)"')+arc('#ffcb45',11,.85,'filter="url(#potdRingNearGlow)"')+arc('#e8c66a',stroke,1)+arc('#ffe896',4.5,1)+arc('#fff4c6',1.6,.92)+tip:'')+
   '</svg><div class="potd-score-inner"><b>'+esc(score??"—")+'</b><small>'+esc(rating)+'</small></div></div>';
 }

 let potdCountdownTimer=null;

 function potdCountdown(day,now=Date.now()){
  const parts=Object.fromEntries(
   new Intl.DateTimeFormat("en-US",{
    timeZone:"America/New_York",
    year:"numeric",month:"2-digit",day:"2-digit",
    hour:"2-digit",minute:"2-digit",second:"2-digit",
    hourCycle:"h23"
   }).formatToParts(new Date(now))
   .map(p=>[p.type,p.value])
  );

  const today=parts.year+"-"+parts.month+"-"+parts.day;
  const published=day===today;
  const seconds=Number(parts.hour)*3600+
   Number(parts.minute)*60+Number(parts.second);

  if(!published&&seconds>=36000)return "Analyzing";

  const targetDay=new Date(Date.UTC(
   Number(parts.year),Number(parts.month)-1,
   Number(parts.day)+(published?1:0),10
  ));

  // Resolve 10 AM Eastern, including DST transitions.
  const formatter=new Intl.DateTimeFormat("en-US",{
   timeZone:"America/New_York",
   timeZoneName:"shortOffset"
  });

  let target=targetDay.getTime();
  for(let i=0;i<2;i++){
   const zone=formatter.formatToParts(new Date(target))
    .find(p=>p.type==="timeZoneName")?.value||"GMT";
   const m=zone.match(/GMT([+-])(\d+)(?::(\d+))?/);
   const offset=m?(m[1]==="-"?-1:1)*
    (Number(m[2])*60+Number(m[3]||0)):0;
   target=targetDay.getTime()-offset*60000;
  }

  const remaining=Math.max(0,Math.floor((target-now)/1000));
  return [
   Math.floor(remaining/3600),
   Math.floor(remaining%3600/60),
   remaining%60
  ].map(n=>String(n).padStart(2,"0")).join(":");
 }

 function updatePOTDCountdown(daily,day){
  if(potdCountdownTimer!==null)
   clearInterval(potdCountdownTimer);

  const node=daily.querySelector?.("[data-potd-countdown]");
  if(!node)return;

  const tick=()=>{node.textContent=potdCountdown(day)};
  tick();

  if(typeof window!=="undefined"){
   potdCountdownTimer=setInterval(tick,1000);
  }
 }

 function potdPremiumMarkup(g,getQuotes,pilot,intelligence){
  const r=g.row,publication=intelligence?.publicationEV;
  const sourceRows=(pilot&&!r.independentPOTD&&g.items.length?g.items:[{row:r}]).flatMap(x=>getQuotes?.(x.row)||[]);
  const candidates=sourceRows.filter(q=>validBook(q)&&!q.stale&&!q.frozen&&(!pilot||(market(r)==='Moneyline'?q.line===null:q.line===r.line)));
  const displayed=['draftkings','fanduel'].map(book=>candidates.find(q=>q.bookmaker===book)).filter(Boolean);
  const exactRows=displayed.filter(q=>potdExactQuote(r,q));
  const best=potdBestQuote(r,exactRows);
  // Use one identifiable, displayed pregame quote, not an older publication
  // estimate mislabeled as live. On a tie, show the first verified estimate.
  const live=(best?[best]:exactRows.slice().sort((a,b)=>b.price-a.price)).find(q=>quoteEV(q));
  const currentEV=live?.estimatedEV;
  const shown=currentEV||publication;
  const evLabel=shown?evText(shown,Date.now(),!currentEV):'';
  const publicationLabel=publication?evText(publication,Date.now(),true):'';
  const value=shown?.conditional?shown.conditionalEV:shown?.ev;
  const badge=evLabel?'<div class="potd-ev-badge '+(currentEV?'potd-ev-current':'')+'" data-ev-tone="'+(value>0?'positive':value<0?'negative':'neutral')+'" title="'+esc((currentEV?'Current estimated return':'Estimated return at publication')+' · '+potdBookName(shown.book)+' '+signed(shown.price)+' · Based on the other sportsbook, not a guaranteed edge')+'">'+esc(evLabel)+'<small>'+esc(currentEV?'Current price':'At pick')+'</small></div>':'';
  const labels={marketMovement:"Market movement",lineValue:"Line value",handicapperPerformance:"Handicapper performance",handicapperAgreement:"Agreement",bettingSplits:"Betting splits",recentPerformance:"Recent form"};
  const factors=Object.entries(intelligence?.breakdown||{}).filter(([k,v])=>v.available&&Number.isFinite(v.points)&&Number.isFinite(v.weight)&&v.weight>0).sort((a,b)=>b[1].points-a[1].points);
  const breakdown=factors.map(([k,v])=>'<div class="potd-factor-row potd-factor-progress"><span>'+esc(labels[k]||k)+'</span><b>'+esc(v.points)+'/'+esc(v.weight)+'</b><i style="--factor-progress:'+Math.max(0,Math.min(100,100*v.points/v.weight))+'%"></i></div>').join('');
  const m=market(r),team=m==='Totals'?'Game total':r.team;
  const selection=m==='Moneyline'?'MONEYLINE':m==='Spreads'&&Number.isFinite(r.line)?signed(r.line):r.selection;
  const books=pilot&&r.independentPOTD?pilotControls({...g,items:[{row:r}]},getQuotes,true,true,true,best):
   pilot&&g.items.length?pilotControls(g,getQuotes,true,false,true,best):publicOddsControls(r,getQuotes,true,best);
  const label=name=>root.SignalUIIcons?.team?.(r.sport,name)?.name||name;
  const analysis=g.evaluation;
  const analysisLine=Number.isInteger(analysis?.ranked)&&analysis.ranked>0&&Number.isInteger(analysis?.marketEvents)&&analysis.marketEvents>0
   ?'<div class="potd-analysis-count">'+esc(analysis.ranked.toLocaleString('en-US'))+' '+(analysis.ranked===1?'candidate':'candidates')+' ranked · '+esc(analysis.marketEvents.toLocaleString('en-US'))+' market '+(analysis.marketEvents===1?'game':'games')+'</div>':'';
  return '<div class="potd-matchup-hero" aria-label="'+esc(r.team+' vs '+r.opponent)+'"><div class="potd-logo-matchup"><div class="potd-team-slot">'+art(r)+'<span class="potd-team-name">'+esc(label(r.team))+'</span></div><div class="potd-versus"><span>VS</span></div><div class="potd-team-slot">'+opp(r)+'<span class="potd-team-name">'+esc(label(r.opponent))+'</span></div></div></div>'+
   '<div class="potd-premium-main"><div class="potd-premium-pick">'+
   '<div class="potd-pick-team">'+esc(team)+'</div><strong class="sdna-selection">'+esc(selection)+'</strong>'+badge+
   '<div class="potd-compact-books">'+books+'</div></div><div class="potd-dial-wrapper">'+potdScoreDial(intelligence)+'</div></div>'+analysisLine+
   '<details class="potd-intelligence-details"><summary>Signal intelligence</summary>'+
   '<div class="potd-factor-row"><span>Next POTD</span><b><span data-potd-countdown></span></b></div>'+
   (publication?'<div class="potd-factor-row"><span>EV at pick</span><b>'+esc(publicationLabel+' · '+potdBookName(publication.book)+' '+signed(publication.price))+'</b></div><div class="potd-factor-row"><span>Reference probability'+(publication.conditional?' (excl. push)':'')+'</span><b>'+esc((publication.probability*100).toFixed(2))+'%</b></div>':'')+
   (live?'<div class="potd-factor-row"><span>Current estimate</span><b>'+esc(quoteEV(live)+' · '+potdBookName(live.bookmaker)+' '+signed(live.price))+'</b></div>':'')+
   (breakdown||'<div class="potd-factor-row">Signal intelligence pending</div>')+
   '<div class="potd-consensus">'+avatars(g)+'<span>'+g.items.length+' sources</span></div></details>';
 }

 function potdMarkup(g,getQuotes,pilot){
  return potdPremiumMarkup(g,getQuotes,pilot,g.intelligence);
 }
 let lastPOTDs=[];
 const potdOutcome=e=>({win:"WIN",loss:"LOSS",push:"PUSH",void:"VOID",cancelled:"VOID",canceled:"VOID",awaiting:"Awaiting results",upcoming:"Upcoming"})[e.outcome]||"Awaiting results";
 function potdRecord(entries){
  const count=outcome=>entries.filter(e=>e.outcome===outcome).length,w=count("win"),l=count("loss"),p=count("push");
  return w+"–"+l+"–"+p+(w+l?" · "+(100*w/(w+l)).toFixed(1)+"% wins":"");
 }

 function potdPerformance(entries){
  const settled=entries.filter(e=>
   ["win","loss","push"].includes(e.outcome)
  );

  let units=0,risk=0,estimatedWins=0;
  const points=[0];

  for(const e of settled){
   const validPrice=price=>typeof price==="number"&&Number.isFinite(price)&&Math.abs(price)>=100;
   const odds=[e.row.quotedPrice,e.intelligence?.publicationEV?.price,e.intelligence?.bestPrice,e.row.reportedOdds].find(validPrice);
   // Flat one-unit risk on every settled POTD. Only winning returns depend
   // on price; mark any standard -110 simulation for a missing winner.
   risk+=1;
   if(e.outcome==="win"){
    if(odds===undefined)estimatedWins++;
    const price=odds??-110;
    units+=price>0?price/100:100/Math.abs(price);
   }else if(e.outcome==="loss")units-=1;
   points.push(units);
  }

  const signedValue=(v,d=1)=>
   (v>0?"+":"")+v.toFixed(d);

  const w=settled.filter(e=>e.outcome==="win").length;
  const l=settled.filter(e=>e.outcome==="loss").length;
  const p=settled.filter(e=>e.outcome==="push").length;

  const min=Math.min(0,...points);
  const max=Math.max(0,...points);
  const range=max-min||1;

  const coords=points.map((v,i)=>[
   4+i*312/Math.max(1,points.length-1),
   8+(max-v)*64/range
  ]);

  const line=coords.map((xy,i)=>
   (i?"L":"M")+xy.join(" ")
  ).join(" ");

  const graph=points.length>1&&risk===settled.length&&!estimatedWins?
   '<svg class="potd-profit-graph" viewBox="0 0 320 80" '+
   'role="img" aria-label="Cumulative POTD profit">'+
   '<path d="M4 '+(8+max*64/range)+' H316" stroke="#ffffff12" '+
   'stroke-dasharray="4 5"/>'+
   '<path d="'+line+'" fill="none" stroke="#d8b76b" '+
   'stroke-width="2.5" stroke-linecap="round" '+
   'stroke-linejoin="round"/></svg>':"";

  const evSettled=settled.filter(e=>Number.isFinite(e.intelligence?.publicationEV?.ev));
  const evMean=evSettled.length?evSettled.reduce((sum,e)=>sum+e.intelligence.publicationEV.ev,0)/evSettled.length:null;
  const evROI=evSettled.length?evSettled.reduce((sum,e)=>sum+(e.outcome==='win'?e.intelligence.publicationEV.decimalOdds-1:e.outcome==='loss'?-1:0),0)/evSettled.length:null;
  const evStats=evMean===null?'':'<div class="potd-factor-row"><span>Estimated EV / ROI ('+evSettled.length+')</span><b>'+signedValue(evMean*100,2)+'% / '+signedValue(evROI*100,2)+'%</b></div>';

  const lastTen=settled.slice(-10);

  const recent=Array.from({length:10},(_,i)=>{
   const e=lastTen[i];

   if(!e)return '<span class="potd-empty-day" aria-hidden="true"></span>';

   const score=e.settlement?.score??e.row.score;
   const opponentScore=e.settlement?.opponentScore??e.row.opponentScore;

   const description=[
    e.day,
    e.row.selection,
    evText(e.intelligence?.publicationEV,Date.now(),true),
    e.lastPregameEV?'Last pregame '+evText(e.lastPregameEV,Date.now(),true):'',
    e.outcome.toUpperCase(),
    Number.isFinite(score)&&Number.isFinite(opponentScore)
     ?score+'–'+opponentScore:''
   ].filter(Boolean).join(' · ');

   return '<button type="button" data-result="'+esc(e.outcome)+'" '+
    'data-potd-detail="'+esc(description)+'" '+
    'aria-label="'+esc(description)+'">'+
    (e.outcome==="win"?"W":e.outcome==="loss"?"L":"P")+
    '</button>';
  }).join("");

  const returnTone=risk?(units>0?'positive':units<0?'negative':'neutral'):'neutral';
  const method=risk?'<details class="potd-performance-method"><summary aria-label="Performance calculation details" title="Performance calculation details"><svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.5v.5" stroke-linecap="round"/></svg></summary><div class="potd-price-assumption">1u risked per pick.'+(estimatedWins?' '+estimatedWins+' '+(estimatedWins===1?'win':'wins')+' estimated at −110.':' Recorded odds used.')+'</div></details>':'';
  return '<section class="potd-performance-card">'+
   '<div class="potd-performance-heading"><h3>POTD PERFORMANCE</h3>'+method+'</div>'+
   '<div class="potd-performance-stats">'+
   '<div><b>'+w+'–'+l+'–'+p+'</b><span>Record</span></div>'+
   '<div data-return-tone="'+returnTone+'"><b>'+(risk?signedValue(units,2)+"u":"—")+
   '</b><span>'+(estimatedWins?'Est. Profit':'Profit')+'</span></div>'+
   '<div data-return-tone="'+returnTone+'"><b>'+(risk?signedValue(100*units/risk)+"%":"—")+
   '</b><span>'+(estimatedWins?'Est. ROI':'ROI')+'</span></div></div>'+
   graph+evStats+
   '<div class="potd-recent-results">'+recent+'</div>'+
   '<div class="potd-result-detail" hidden></div>'+
   '</section>';
 }

 function potdArchive(entries){
  return '<details class="potd-archive"><summary>POTD history <span>'+esc(potdRecord(entries))+'</span></summary>'+(entries.length?[...entries].reverse().map(e=>'<div class="potd-archive-row"><span>'+esc(e.day)+'</span><b>'+esc(e.row.selection)+(e.intelligence?.publicationEV?' · '+esc(evText(e.intelligence.publicationEV,Date.now(),true)):'')+'</b><strong data-potd-outcome="'+esc(e.outcome)+'">'+esc(potdOutcome(e))+'</strong></div>').join(""):'<div class="potd-archive-row">No POTDs recorded yet.</div>')+'</details>';
 }
 function render({data,today,scope,allScope,daily,dna,getQuotes,pilot=false}){
  if(Array.isArray(data.potdHistory))lastPOTDs=data.potdHistory;
  const entries=lastPOTDs,current=entries.at(-1);
  const retained=current?.row&&{row:current.row,items:current.items||[],opponents:current.opponents||0,evaluation:current.evaluation};
  const original=retained?.row.quotedPrice??retained?.row.reportedOdds;
  const gameMeta=retained&&Number.isFinite(Date.parse(retained.row.startTime))?esc(retained.row.sport+' · '+(retained.row.gameDate&&retained.row.gameDate!==today?new Date(retained.row.startTime).toLocaleDateString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric'})+' · ':'')+new Date(retained.row.startTime).toLocaleTimeString('en-US',{timeZone:'America/New_York',hour:'numeric',minute:'2-digit'})+' ET'):'';
  const body=retained?(potdPremiumMarkup(retained,getQuotes,pilot,current.intelligence))+'<div class="potd-retained-result" data-potd-outcome="'+esc(current.outcome)+'">'+esc(potdOutcome(current))+(retained.items.length&&Number.isFinite(original)?' · Original '+esc(signed(original)):'')+'</div>':'<div class="sdna-empty">'+(data.potdHistory===null?"POTD tracking temporarily unavailable.":"Waiting for the next published POTD.")+'</div>';

  const potdCanBet=retained&&
   current?.outcome==="upcoming"&&
   Date.parse(retained.row.startTime)>Date.now()&&
   !/prediction[\s_-]*market/i.test(
    String(retained.row.market||"")
   );
  const wasExpanded=!!daily.querySelector?.('.potd-intelligence-details')?.open;
  const methodWasExpanded=!!daily.querySelector?.('.potd-performance-method')?.open;
  daily.innerHTML='<article class="sdna-card sdna-hero"'+potdTeamStyle(retained?.row)+'><h2 class="potd-premium-title"><span class="potd-title-label"><span aria-hidden="true">&#9889;</span> PICK OF THE DAY</span><span class="potd-header-tools">'+(gameMeta?'<span class="potd-header-game">'+gameMeta+'</span>':'<span class="potd-countdown" data-potd-countdown></span>')+'<button type="button" class="potd-header-crosshair" aria-label="Expand Signal intelligence" aria-expanded="false"><svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="12" r="8"/><path d="M12 1v6m0 10v6M1 12h6m10 0h6"/><circle cx="12" cy="12" r="2"/></svg></button></span></h2>'+body+'</article>'+potdPerformance(entries);

  if(daily.querySelector?.('[data-potd-price-changed]'))daily.querySelectorAll('.potd-best-odds,.potd-ev-current').forEach(node=>node.remove());
  updatePOTDCountdown(daily,current?.day);
  const methodDetails=daily.querySelector?.('.potd-performance-method');
  if(methodDetails&&methodWasExpanded)methodDetails.open=true;

  daily.querySelectorAll?.("[data-potd-detail]").forEach(button=>{
   button.onclick=()=>{
    const detail=daily.querySelector(".potd-result-detail");
    if(!detail)return;
    const value=button.getAttribute("data-potd-detail");
    const close=!detail.hidden&&detail.textContent===value;
    detail.textContent=value;
    detail.hidden=close;
   };
  });


  const crosshair=daily.querySelector?.(".potd-header-crosshair");
  const details=daily.querySelector?.(".potd-intelligence-details");

  if(crosshair){
   if(details&&wasExpanded){details.open=true;crosshair.setAttribute('aria-expanded','true');}
   crosshair.disabled=!details;
   crosshair.onclick=()=>{
    if(!details)return;
    details.open=!details.open;
    crosshair.setAttribute("aria-expanded",String(details.open));
   };
  }

  if(!potdCanBet){
   daily.querySelectorAll?.(
    '.potd-tiles,[data-slip-controls],'+
    '[data-live-market-quotes],'+
    '[data-potd-slip-status],[data-potd-slip]'
   ).forEach(node=>node.remove());
  }

  if(pilot)daily.onclick=ev=>prepareSlip(ev,daily);else daily.onclick=null;
  const overview=daily.ownerDocument?.getElementById("historyOverview");
  if(overview){let archive=daily.ownerDocument.getElementById("potdArchive");if(!archive){archive=daily.ownerDocument.createElement("div");archive.id="potdArchive";overview.after(archive)}const wasOpen=archive.querySelector("details")?.open;archive.innerHTML=potdArchive(entries);if(wasOpen&&archive.querySelector("details"))archive.querySelector("details").open=true}
  if(dna)renderHistory(dna,data,today,scope);
 }
 // Historical DNA uses published settled records only. FlexCue's adaptive radar
 // geometry, layered glow, gold gradient, prior-period outline and tracks are
 // adapted here to a fixed 0–100% win-rate scale (never an invented DNA score).
 const finite=x=>typeof x==="number"&&Number.isFinite(x);
 const numeric=x=>finite(x)?x:typeof x==="string"&&/^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(x.trim())&&Number.isFinite(Number(x))?Number(x):null;
 const normalizedRow=r=>{const row={...r};for(const key of ["line","score","opponentScore","observed","quotedPrice","reportedUnits","actualUnits"])row[key]=numeric(r[key]);return row};
 const day=x=>x.settledDate||x.gameDate||x.date||"";
 const isDay=x=>typeof x==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x+"T12:00:00Z"));
 const shift=(x,n)=>{const d=new Date(x+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
 const fmtDay=x=>new Date(x+"T12:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",timeZone:"UTC"});
 const result=x=>norm(x.result);
 const market=x=>{const m=norm(x.market);return /prop/.test(m)?"Props":/spread|puck line|run line/.test(m)?"Spreads":/total/.test(m)?"Totals":/moneyline|h2h|money line/.test(m)?"Moneyline":"Other"};
 const stats=rows=>{let w=0,l=0,p=0;for(const r of rows){const g=result(r);if(g==="win")w++;else if(g==="loss")l++;else if(g==="push")p++}const n=w+l+p,net=w*100/110-l;return {w,l,p,n,rate:w+l?100*w/(w+l):null,net:n?net:null,roi:n?100*net/n:null}};
 const pct=x=>finite(x)?x.toFixed(1)+"%":"—",units=x=>finite(x)?(x>0?"+":"")+x.toFixed(1)+"u":"—";
 const record=m=>m.w+"–"+m.l+(m.p?"–"+m.p:"");
 const validRows=(data,today,scope)=>{const seen=new Set();return (data.history||[]).filter(r=>{
  if(!r.id||seen.has(r.id)||!["win","loss","push"].includes(result(r))||!isDay(day(r))||day(r)>today||!/^https:\/\//i.test(r.scoreUrl||"")||(scope&&!scope.includes(r)))return false;
  seen.add(r.id);return true;
 }).map(normalizedRow)};
 const groupBy=(rows,key)=>{const map=new Map();for(const r of rows){const k=key(r);if(!k)continue;if(!map.has(k))map.set(k,[]);map.get(k).push(r)}return map};
 const breakdown=(rows,key)=>[...groupBy(rows,key)].map(([label,rs])=>({label,...stats(rs),rows:rs})).sort((a,b)=>b.n-a.n||a.label.localeCompare(b.label));
 const fixedAxes=(rows,prior,labels,key)=>labels.map(label=>({label,current:stats(rows.filter(r=>key(r)===label)),prior:stats(prior.filter(r=>key(r)===label))}));
 function margin(r){
  if(!finite(r.line))return null;
  // Full-game spreads and totals only. Do not silently substitute full-game
  // scores for team totals, player props, first half or other partial markets.
  const m=norm(r.market),dir=norm(r.direction);
  if(["spread","spreads","puck line","run line"].includes(m)&&finite(r.score)&&finite(r.opponentScore))return Math.round((r.score+r.line-r.opponentScore)*1e6)/1e6;
  if(["total","totals"].includes(m)&&["over","under"].includes(dir)){
   const o=finite(r.observed)?r.observed:finite(r.score)&&finite(r.opponentScore)?r.score+r.opponentScore:null;
   return finite(o)?Math.round((dir==="over"?o-r.line:r.line-o)*1e6)/1e6:null;
  }
  return null;
 }
 function agreements(rows){
  const keyed=groupBy(rows,r=>root.SignalProfiles?.pickKey?.(r));
  const buckets={"1 source":[],"2 sources":[],"3+ sources":[]};let inconsistent=0;
  for(const rs of keyed.values()){
   const independent=[],people=new Set(),shows=new Set();
   for(const r of rs){const show=norm(r.source),person=norm(r.handicapper);if(!show||shows.has(show)||(person&&people.has(person)))continue;
    shows.add(show);if(person)people.add(person);independent.push(r);
   }
   if(!independent.length)continue;
   if(new Set(rs.map(result)).size!==1){inconsistent++;continue}
   buckets[independent.length===1?"1 source":independent.length===2?"2 sources":"3+ sources"].push(independent[0]);
  }
  return {buckets:Object.entries(buckets).map(([label,rs])=>({label,...stats(rs)})),inconsistent};
 }
 function lineType(r){
  const m=norm(r.market);if(["spread","spreads","puck line","run line"].includes(m)&&finite(r.line))return r.line<0?"Favorites":r.line>0?"Underdogs":"Pick'em";
  if(m.includes("total")&&["over","under"].includes(norm(r.direction)))return norm(r.direction)==="over"?"Overs":"Unders";
  return null;
 }
 const oddsBand=r=>finite(r.quotedPrice)&&Math.abs(r.quotedPrice)>=100?(r.quotedPrice>=100?"Plus odds":r.quotedPrice>=-120?"−100 to −120":"Below −120"):null;
 function timeline(rows,from,to){
  const by=groupBy(rows,day),out=[];let w=0,l=0,p=0;
  for(let d=from;d<=to;d=shift(d,1)){
   const m=stats(by.get(d)||[]);w+=m.w;l+=m.l;p+=m.p;const n=w+l+p,net=w*100/110-l;
   out.push({date:d,w,l,p,n,net:n?net:null,rate:w+l?100*w/(w+l):null,roi:n?100*net/n:null});
  }return out;
 }
 function buildHistory(data,today,scope,period){
  const all=validRows(data,today,scope),from=period==="all"?(all.map(day).sort()[0]||today):shift(today,1-Number(period)),priorTo=shift(from,-1),priorFrom=period==="all"?null:shift(from,-Number(period));
  const rows=all.filter(r=>day(r)>=from),prior=priorFrom?all.filter(r=>day(r)>=priorFrom&&day(r)<=priorTo):[];
  const m=stats(rows),previous=stats(prior),sports=[...new Set(["NFL","NBA","NCAAF","NCAAB","NHL","MLB",...all.map(r=>r.sport).filter(Boolean)])];
  const sources=breakdown(rows,r=>r.handicapper||r.source),teams=breakdown(rows,r=>r.team&&r.sport?r.team+" · "+r.sport:null);
  const base=timeline(rows,from,today),ref=priorFrom?timeline(prior,priorFrom,priorTo):[];
  const marginRows=rows.map(r=>({sport:r.sport,value:margin(r),result:result(r)})).filter(x=>finite(x.value)&&((x.value>0&&x.result==="win")||(x.value<0&&x.result==="loss")||(x.value===0&&x.result==="push")));
  const publication=rows.filter(r=>Array.isArray(r.publicationQuote?.quotes)&&r.publicationQuote.quotes.length);
  let streak=0,last="",winStreak=0,lossStreak=0; // Only unambiguous daily runs: no arbitrary ordering of simultaneous picks.
  for(let d=from;d<=today;d=shift(d,1)){const g=stats(rows.filter(r=>day(r)===d));if(!g.w&&!g.l)continue;const next=g.w>g.l?"win":g.l>g.w?"loss":"tie";streak=next===last?streak+1:1;last=next;if(next==="win")winStreak=Math.max(winStreak,streak);if(next==="loss")lossStreak=Math.max(lossStreak,streak)}
  return {from,to:today,priorFrom,priorTo,rows,prior,m,previous,base,ref,sports:fixedAxes(rows,prior,sports,r=>r.sport),markets:fixedAxes(rows,prior,["Spreads","Totals","Moneyline","Props"],market),sources,teams,marginRows,agreement:agreements(rows),lines:breakdown(rows,lineType),odds:breakdown(rows,oddsBand),publication,winStreak,lossStreak};
 }
 // Scientific views are projections of the same settled, scoped historical records.
 const sourceName=r=>r.handicapper||r.source;
 const dimensions=[
  ["Sport",r=>r.sport],["Market",market],["Line",lineType],["Source",sourceName],
  ["Source / sport",r=>sourceName(r)&&r.sport?sourceName(r)+" · "+r.sport:null],
  ["Sport / market",r=>r.sport?r.sport+" · "+market(r):null],
  ["Sport / line",r=>r.sport&&lineType(r)?r.sport+" · "+lineType(r):null],
  ["Source / market",r=>sourceName(r)?sourceName(r)+" · "+market(r):null],
  ["Source / sport / market",r=>sourceName(r)&&r.sport?sourceName(r)+" · "+r.sport+" · "+market(r):null]
 ];
 // Collapse exact repeated selections within a pattern; conflicting results are
 // omitted. Other distinct lines on the same event may still be correlated.
 function distinctResults(rows){
  const grouped=groupBy(rows,r=>root.SignalProfiles?.pickKey?.(r)||"id:"+r.id);
  return [...grouped.values()].filter(rs=>new Set(rs.map(result)).size===1).map(rs=>rs[0]);
 }
 function discoverTrends(rows,prior){
  const patterns=[],seen=new Set();
  for(const [category,key] of dimensions){
   const old=groupBy(prior,key);
   for(const [label,records] of groupBy(rows,key)){
    const current=distinctResults(records),previous=distinctResults(old.get(label)||[]),a=stats(current),b=stats(previous),n=a.w+a.l,pn=b.w+b.l;
    if(!n)continue;
    // Suppress identical cohorts across dimensions rather than repeating the same finding.
    const signature=current.map(r=>r.id).sort().join("|")+" // "+previous.map(r=>r.id).sort().join("|");
    if(seen.has(signature))continue;seen.add(signature);
    const delta=pn? a.rate-b.rate:null;
    const repeated=n>=15&&pn>=15&&a.rate>50&&b.rate>50;
    patterns.push({category,label,current:a,prior:b,delta,repeated,n,pn});
   }
  }
  const byEvidence=(a,b)=>b.n-a.n||Math.abs(b.current.rate-50)-Math.abs(a.current.rate-50)||a.label.localeCompare(b.label);
  const byChange=(a,b)=>Math.abs(b.delta)-Math.abs(a.delta)||byEvidence(a,b);
  const changing=patterns.filter(p=>p.n>=10&&p.pn>=10&&Math.abs(p.delta)>=5);
  const positives=patterns.filter(p=>p.n>=10&&p.current.rate>50).sort((a,b)=>Number(b.repeated)-Number(a.repeated)||byEvidence(a,b)).slice(0,3);
  const negatives=patterns.filter(p=>p.n>=10&&p.current.rate<50).sort(byEvidence).slice(0,2);
  const emerging=patterns.filter(p=>p.n>=3&&p.n<10&&Math.abs(p.current.rate-50)>=15).sort(byEvidence).slice(0,3);
  return {patterns,positives,negatives,emerging,improving:changing.filter(p=>p.delta>0).sort(byChange).slice(0,2),declining:changing.filter(p=>p.delta<0).sort(byChange).slice(0,2)};
 }
 const signedPP=n=>finite(n)?(n>0?"+":"")+n.toFixed(1)+" pp":"—";
 function trendRow(p,mode){
  const cls=mode==="limited"?"limited":mode==="negative"?"negative":"positive",a=p.current,b=p.prior;
  return '<div class="sdna-trend-row '+cls+'"><div class="sdna-trend-meta"><b>'+esc(p.label)+'</b><small>'+esc(p.category)+' · '+record(a)+' · '+a.n+' graded'+(p.repeated?' · above 50% in both periods':mode==="limited"?' · limited sample':'')+'</small><small>'+(b.w+b.l?'Prior: '+pct(b.rate)+' · '+record(b)+' · '+b.n+' graded':'No comparable prior results')+'</small></div><div class="sdna-trend-val"><strong>'+pct(a.rate)+'</strong><small>'+ (finite(p.delta)?signedPP(p.delta):"—")+'</small></div></div>';
 }
 function trendMarkup(t){
  if(!t.patterns.length)return empty("No settled historical records in this view.");
  const used=new Set(),key=p=>p.category+"|"+p.label;
  const choose=(list,mode,title)=>{const p=list.find(x=>!used.has(key(x)));if(!p)return null;used.add(key(p));return {p,mode,title}};
  const cards=[choose(t.improving,"positive","Improving"),choose(t.positives,"positive","Above 50%"),choose(t.emerging,"limited","Limited sample"),choose(t.declining,"negative","Declining")||choose(t.negatives,"negative","Below 50%")].filter(Boolean);
  const card=({p,mode,title})=>'<div class="sdna-trend-tile '+mode+'"><small class="sdna-tile-status">'+(title==="Improving"?"↗ ":title==="Declining"?"↘ ":"") +title+'</small><strong>'+pct(p.current.rate)+'</strong><b>'+esc(p.label)+'</b><small>'+record(p.current)+' · '+p.current.n+' graded</small>'+(p.n>=10&&p.pn>=10&&finite(p.delta)?'<small>vs prior '+signedPP(p.delta)+'</small>':"")+'</div>';
  const sections=[["Improving vs previous period",t.improving,"positive"],["Above 50% historical win rate",t.positives,"positive"],["Declining vs previous period",t.declining,"negative"],["Below 50% historical win rate",t.negatives,"negative"],["Limited historical samples",t.emerging,"limited"]];
  const detail=sections.map(([name,list,mode])=>{const unique=list.filter(p=>{if(used.has(key(p)))return false;used.add(key(p));return true});return unique.length?'<div class="sdna-trend-group"><h4 class="'+mode+'">'+name+'</h4>'+unique.map(p=>trendRow(p,mode)).join("")+'</div>':""}).join("");
  return (cards.length?'<div class="sdna-trend-tiles">'+cards.map(card).join("")+'</div>':empty("Not enough settled results to highlight a pattern yet."))+
   (detail?tray("trendDetails","More historical trends","Additional patterns",detail,false):"")+
   '<details class="sdna-explain"><summary>About trend evidence</summary><p>At least 10 decisions for larger observations and in each disjoint period for a comparison. Limited samples have fewer than 10 decisions. Exact repeated selections count once where matchable. Groups can overlap. Historical win rates are not forecasts or proof of profit; 50% is not the break-even rate for variable odds.</p></details>';
 }
 function genomeData(rows,mode){
  const leftKey=mode==="markets"?r=>r.sport:sourceName,rightKey=mode==="markets"?market:r=>r.sport;
  const usable=rows.filter(r=>leftKey(r)&&rightKey(r));const top=breakdown(usable,leftKey).slice(0,5).map(r=>r.label),other=usable.some(r=>!top.includes(leftKey(r))),otherLabel="Other "+(mode==="markets"?"sports":"sources"),left=[...top,...(other?[otherLabel]:[])],right=breakdown(usable,rightKey).map(r=>r.label);
  const edges=[];for(const a of left)for(const b of right){const rs=usable.filter(r=>(top.includes(leftKey(r))?leftKey(r):otherLabel)===a&&rightKey(r)===b);if(rs.length)edges.push({a,b,...stats(rs)})}
  return {left,right,edges,total:usable.length};
 }

 function genomeMarkup(g){
  if(!g.edges.length)
   return empty("No recorded relationships in this period.");

  const cx=210,cy=150,radius=103;
  const max=Math.max(...g.edges.map(e=>e.n));

  const edgeColor=e=>
   e.w+e.l<10?"#cdb46e":
   e.rate>50?"#78bda4":
   e.rate<50?"#c17b79":"#bcb8ac";

  const pos=(i,n,side)=>{
   const angle=(side==="left"?Math.PI/2+.30:
      -Math.PI/2+.30)+(n===1?1.27:i*2.54/(n-1));
   return [
    cx+radius*Math.cos(angle),
    cy+radius*Math.sin(angle)
   ];
  };

  const describe=e=>
   e.a+" × "+e.b+" · "+record(e)+
   " · "+pct(e.rate)+" · "+units(e.net)+
   " · "+e.n+" graded";

  const labels=(names,side)=>names.map((name,i)=>{
   const [x,y]=pos(i,names.length,side);
   const color=side==="left"?"#e4c474":"#8ac4b1";
   const anchor=side==="left"?"end":"start";
   const lx=x+(side==="left"?-11:11);

   // Wrap long names rather than truncate them.
   const words=name.split(/\s+/);
   const parts=[];
   let line="";

   for(const word of words){
    if(line && (line+" "+word).length>17){
     parts.push(line);
     line=word;
    }else{
     line+=(line?" ":"")+word;
    }
   }
   if(line)parts.push(line);

   return '<g class="sdna-genome-node" '+
    'data-genome-node="'+side+':'+i+'" '+
    'role="button" tabindex="0" aria-label="'+esc(name)+'">'+
    '<circle cx="'+x+'" cy="'+y+'" r="14" fill="transparent"/>'+
    '<circle cx="'+x+'" cy="'+y+'" r="9" fill="'+color+
    '" opacity=".10"/>'+
    '<circle cx="'+x+'" cy="'+y+'" r="4.5" fill="'+color+'"/>'+
    '<text x="'+lx+'" y="'+(y+3-(parts.length-1)*5)+
    '" text-anchor="'+anchor+'" fill="#e8e4d7" '+
    'font-size="10" font-weight="500">'+
    parts.map((part,j)=>
     '<tspan x="'+lx+'" dy="'+(j?11:0)+'">'+
     esc(part)+'</tspan>'
    ).join("")+'</text></g>';
  }).join("");

  const lines=g.edges.map((e,i)=>{
   const ai=g.left.indexOf(e.a);
   const bi=g.right.indexOf(e.b);
   const [x,y]=pos(ai,g.left.length,"left");
   const [u,v]=pos(bi,g.right.length,"right");
   const color=edgeColor(e);
   const width=1+5.5*Math.sqrt(e.n/max);

   const path="M"+x+" "+y+
    " C"+(cx-40)+" "+y+
    " "+(cx+40)+" "+v+
    " "+u+" "+v;

   return '<g class="sdna-genome-edge" '+
    'data-genome-edge="'+i+'" '+
    'data-genome-left="'+ai+'" '+
    'data-genome-right="'+bi+'" '+
    'data-genome-name="'+esc(e.a+" × "+e.b)+'" '+
    'data-genome-record="'+esc(record(e))+'" '+
    'data-genome-rate="'+esc(pct(e.rate))+'" '+
    'data-genome-net="'+esc(units(e.net))+'" '+
    'data-genome-count="'+e.n+'" '+
    'role="button" tabindex="0" '+
    'aria-label="'+esc(describe(e))+'">'+
    '<path d="'+path+'" fill="none" stroke="transparent" '+
    'stroke-width="14" pointer-events="stroke"/>'+
    '<path class="sdna-genome-line" d="'+path+
    '" fill="none" stroke="'+color+
    '" stroke-width="'+width+
    '" stroke-linecap="round" opacity=".65" '+
    'pointer-events="none"/>'+
    '<title>'+esc(describe(e))+'</title></g>';
  }).join("");

  const rings=[75,90,105,119].map(r=>
   '<circle cx="'+cx+'" cy="'+cy+'" r="'+r+
   '" fill="none" stroke="#bda05b" '+
   'stroke-width=".65" stroke-opacity=".19"/>'
  ).join("");

  return '<div class="sdna-genome-visual">'+
   '<svg class="sdna-genome" viewBox="0 0 420 300" '+
   'role="group" aria-label="Interactive relationship network">'+
   '<defs><radialGradient id="genomeHalo">'+
   '<stop offset="0%" stop-color="#b99b52" stop-opacity=".07"/>'+
   '<stop offset="100%" stop-color="#b99b52" stop-opacity="0"/>'+
   '</radialGradient></defs>'+
   '<circle cx="'+cx+'" cy="'+cy+
   '" r="135" fill="url(#genomeHalo)"/>'+
   rings+lines+
   labels(g.left,"left")+labels(g.right,"right")+
   '</svg>'+

   '<div class="sdna-genome-selection" '+
   'data-genome-selection hidden aria-live="polite"></div>'+

   '<div class="sdna-genome-key">'+
   '<span class="positive">● Above 50%</span>'+
   '<span class="negative">● Below 50%</span>'+
   '<span class="limited">● Small sample</span>'+
   '<span>● Exactly 50%</span></div>'+
   '</div>'+

   tray("genomeDetails","Relationship results",
    g.edges.length+" relationships",
    '<div class="sdna-network-list">'+
    [...g.edges].sort((a,b)=>b.n-a.n).map(e=>
     '<div class="sdna-network-row"><div><b>'+
     esc(e.a+" × "+e.b)+'</b><small>'+
     record(e)+' · '+e.n+' graded · '+
     esc(units(e.net))+'</small></div>'+
     '<strong class="'+
     (e.w+e.l<10?"limited":e.rate>50?
      "positive":e.rate<50?"negative":"neutral")+
     '">'+pct(e.rate)+'</strong></div>'
    ).join("")+'</div>',false);
 }

 function selectGenome(target){
  const selected=target.closest?.(
   "[data-genome-edge],[data-genome-node]"
  );

  if(!selected || !selected.getAttribute)return false;

  const panel=selected.closest(".sdna-genome-visual");
  if(!panel)return false;

  const edges=[...panel.querySelectorAll(".sdna-genome-edge")];
  const nodes=[...panel.querySelectorAll(".sdna-genome-node")];
  const detail=panel.querySelector("[data-genome-selection]");

  const already=selected.classList.contains("genome-selected");

  [...edges,...nodes].forEach(el=>{
   el.classList.remove("genome-selected","genome-dimmed");
  });

  detail.hidden=true;
  detail.innerHTML="";

  if(already)return true;

  selected.classList.add("genome-selected");

  if(selected.hasAttribute("data-genome-edge")){
   const d=selected.dataset;

   edges.forEach(el=>{
    if(el!==selected)el.classList.add("genome-dimmed");
   });

   nodes.forEach(el=>{
    const key=el.dataset.genomeNode;
    if(key!=="left:"+d.genomeLeft &&
       key!=="right:"+d.genomeRight)
     el.classList.add("genome-dimmed");
   });

   detail.innerHTML=
    '<b>'+esc(d.genomeName)+'</b>'+
    '<div class="sdna-genome-metrics">'+
    '<div><strong>'+esc(d.genomeRecord)+
    '</strong><small>Record</small></div>'+
    '<div><strong>'+esc(d.genomeRate)+
    '</strong><small>Win rate</small></div>'+
    '<div><strong>'+esc(d.genomeNet)+
    '</strong><small>Sim. units</small></div>'+
    '</div><small>'+esc(d.genomeCount)+' graded bets</small>';

   detail.hidden=false;

  }else{
   const [side,index]=selected.dataset.genomeNode.split(":");
   const field=side==="left"?"genomeLeft":"genomeRight";
   const other=side==="left"?"right":"left";
   const otherField=side==="left"?"genomeRight":"genomeLeft";

   const connected=edges.filter(el=>el.dataset[field]===index);
   const active=new Set(connected.map(el=>el.dataset[otherField]));

   edges.forEach(el=>{
    el.classList.toggle("genome-dimmed",
     el.dataset[field]!==index);
   });

   nodes.forEach(el=>{
    const key=el.dataset.genomeNode;
    const [nodeSide,nodeIndex]=key.split(":");
    if(el!==selected &&
       !(nodeSide===other && active.has(nodeIndex)))
     el.classList.add("genome-dimmed");
   });
  }

  return true;
 }

 const ds={scope:"following",period:"30",radar:"sports",metric:"rate",genome:"sources",marginSport:"",cursor:null,opened:new Map(),lastLive:null};
 const fmtMetric=(x,k)=>k==="net"?units(x):pct(x);
 const metricName=k=>({rate:"Win rate",net:"Sim. net",roi:"Sim. ROI"})[k];
 const buttons=(key,opts,current)=>'<div class="sdna-switch" role="group" aria-label="'+esc(key)+'">'+opts.map(([value,label])=>'<button type="button" data-dna-'+(key==="marginSport"?"margin-sport":key)+'="'+esc(value)+'" class="'+(value===current?"active":"")+'" aria-pressed="'+(value===current)+'">'+esc(label)+'</button>').join("")+'</div>';
 const info=txt=>'<details class="sdna-method"><summary aria-label="How this calculation works">i</summary><p>'+esc(txt)+'</p></details>';
 const empty=txt=>'<p class="sdna-no-data">'+esc(txt)+'</p>';
 const kpi=(label,value,note="")=>'<div class="sdna-kpi"><strong>'+esc(value)+'</strong><span>'+esc(label)+'</span>'+(note?'<small>'+esc(note)+'</small>':"")+'</div>';
 const bar=(label,m,prior)=>'<div class="sdna-data-row"><div class="sdna-row-label"><b>'+esc(label)+'</b><small>'+m.n+' graded'+(m.n>0&&m.n<10?' · small sample':'')+'</small></div><div class="sdna-track" aria-hidden="true">'+(finite(m.rate)?'<i style="width:'+m.rate+'%"></i>':'')+(finite(prior?.rate)?'<em style="left:'+prior.rate+'%"></em>':'')+'</div><strong>'+pct(m.rate)+'</strong></div>';
 const glow=id=>'<defs><radialGradient id="'+id+'Area" cx="50%" cy="50%" r="72%"><stop offset="0%" stop-color="#f5d97c" stop-opacity=".48"/><stop offset="35%" stop-color="#d4af37" stop-opacity=".36"/><stop offset="68%" stop-color="#a67823" stop-opacity=".23"/><stop offset="100%" stop-color="#a67823" stop-opacity=".10"/></radialGradient><filter id="'+id+'Glow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="5"/></filter><filter id="'+id+'Point" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="2.4" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>';
 function radar(axes,showPrior){
  if(!axes.some(a=>finite(a.current.rate)||finite(a.prior.rate)))return empty("No graded win/loss records in this view.");
  const n=axes.length,id="sdnaRadar",radius=91,point=(i,r)=>{const t=(i*360/n-90)*Math.PI/180;return [180+r*Math.cos(t),150+r*Math.sin(t)]},coords=(i,v)=>point(i,v).map(x=>x.toFixed(1)).join(",");
  const rings=[.25,.5,.75,1].map(k=>'<polygon points="'+axes.map((_,i)=>coords(i,radius*k)).join(" ")+'" fill="none" stroke="#71644b" stroke-opacity="'+(k===1?.85:.55)+'" stroke-width="'+(k===1?1.4:1)+'"/>').join("");
  const spokes=axes.map((_,i)=>'<line x1="180" y1="150" x2="'+point(i,radius)[0]+'" y2="'+point(i,radius)[1]+'" stroke="#71644b" stroke-opacity=".5"/>').join("");
  const ticks=[.25,.5,.75,1].map(k=>'<text x="186" y="'+(154-radius*k)+'" font-size="8" fill="#a69b80">'+k*100+'%</text>').join("");
  function series(key,dashed){
   const points=axes.map((a,i)=>finite(a[key].rate)?coords(i,radius*a[key].rate/100):null),full=points.every(Boolean),p=points.join(" "),stroke=dashed?"#b4b1a5":"#e9c86c";
   let h=full?(dashed?'<polygon points="'+p+'" fill="none" stroke="'+stroke+'" stroke-width="1.6" stroke-dasharray="4 4"/>':'<polygon points="'+p+'" fill="none" stroke="#d4af37" stroke-width="8" filter="url(#'+id+'Glow)" opacity=".65"/><polygon points="'+p+'" fill="url(#'+id+'Area)" stroke="'+stroke+'" stroke-width="2.5" stroke-linejoin="round"/>'):"";
   if(!full)for(let i=0;i<n;i++){const j=(i+1)%n;if(points[i]&&points[j])h+='<polyline points="'+points[i]+' '+points[j]+'" fill="none" stroke="'+stroke+'" stroke-width="2"'+(dashed?' stroke-dasharray="4 4"':"")+'/>'}
   return h+points.map((p,i)=>p?'<g transform="translate('+p.replace(","," ")+' )"'+(dashed?"":' filter="url(#'+id+'Point)"')+'><circle r="'+(dashed?2:3.4)+'" fill="'+stroke+'"><title>'+esc(axes[i].label+" "+pct(axes[i][key].rate)+" · "+axes[i][key].n+" graded")+'</title></circle></g>':"").join("");
  }
  const labels=axes.map((a,i)=>{const [x,y]=point(i,125);return '<text x="'+x+'" y="'+(y-4)+'" text-anchor="middle" fill="#f2f0e7" font-size="11" font-weight="750">'+esc(a.label)+'<tspan x="'+x+'" dy="13" fill="#e9c86c" font-size="11">'+pct(a.current.rate)+'</tspan><tspan x="'+x+'" dy="11" fill="#b5ac98" font-size="8">n='+a.current.n+'</tspan></text>'}).join("");
  return '<svg class="sdna-radar" viewBox="0 0 360 310" role="img" aria-label="'+esc(axes.map(a=>a.label+" "+pct(a.current.rate)+", "+a.current.n+" graded").join("; "))+'">'+glow(id)+rings+spokes+(showPrior?series("prior",true):"")+series("current",false)+ticks+labels+'</svg><div class="sdna-legend"><span>━ Current period</span>'+(showPrior?'<span>┄ Previous period</span>':"")+'</div>';
 }
 function plot(series,key,cursor=null,large=true){
  const available=series.flatMap(s=>s.points.map(p=>p[key]).filter(finite));if(!available.length)return empty("No graded results to plot.");
  let lo=key==="rate"?0:Math.min(0,...available),hi=key==="rate"?100:Math.max(0,...available);if(hi===lo){hi=lo+1;lo-=1}
  const left=42,right=350,top=13,bottom=large?153:116,h=bottom+28,n=Math.max(...series.map(s=>s.points.length)),x=i=>left+(right-left)*i/Math.max(1,n-1),y=v=>bottom-(bottom-top)*(v-lo)/(hi-lo);
  const ticks=[0,.25,.5,.75,1].map(t=>{const v=lo+(hi-lo)*t,yy=y(v);return '<line x1="'+left+'" y1="'+yy+'" x2="'+right+'" y2="'+yy+'" stroke="#38352d" stroke-dasharray="3 5"/><text x="'+(left-6)+'" y="'+(yy+3)+'" text-anchor="end" fill="#aaa49a" font-size="9">'+esc(key==="net"?v.toFixed(1)+"u":v.toFixed(0)+"%")+'</text>'}).join("");
  const zero=key!=="rate"&&lo<=0&&hi>=0?'<line x1="'+left+'" y1="'+y(0)+'" x2="'+right+'" y2="'+y(0)+'" stroke="#777268" stroke-width="1"/>':"";
  const lines=series.map((s,j)=>{let d="",last=false;for(let i=0;i<s.points.length;i++){const v=s.points[i][key];if(!finite(v)){last=false;continue}d+=(last?" L":" M")+x(i).toFixed(2)+" "+y(v).toFixed(2);last=true}
   const lastIndex=s.points.findLastIndex(p=>finite(p[key]));return '<path d="'+d+'" fill="none" stroke="'+s.color+'" stroke-width="'+(j===0?2.7:1.7)+'" stroke-linejoin="round" stroke-linecap="round"'+(s.dashed?' stroke-dasharray="5 4"':"")+'/>'+(lastIndex>=0?'<circle cx="'+x(lastIndex)+'" cy="'+y(s.points[lastIndex][key])+'" r="3" fill="'+s.color+'"/>':"")}).join("");
  const first=series[0].points,indices=[...new Set([0,Math.floor((n-1)/2),n-1])],labels=indices.map(i=>first[i]?'<text x="'+x(i)+'" y="'+(h-7)+'" text-anchor="'+(i===0?"start":i===n-1?"end":"middle")+'" fill="#aaa49a" font-size="9">'+esc(fmtDay(first[i].date))+'</text>':"").join("");
  const marker=cursor!==null&&first[cursor]?'<line x1="'+x(cursor)+'" y1="'+top+'" x2="'+x(cursor)+'" y2="'+bottom+'" stroke="#e8c66a" stroke-opacity=".65"/>'+(finite(first[cursor][key])?'<circle cx="'+x(cursor)+'" cy="'+y(first[cursor][key])+'" r="4" fill="#e8c66a" stroke="#161310"/>':""):"";
  return '<svg class="sdna-plot" viewBox="0 0 360 '+h+'" role="img" aria-label="'+esc(metricName(key)+" over time")+'">'+ticks+zero+lines+marker+labels+'</svg><div class="sdna-legend">'+series.map(s=>'<span style="color:'+s.color+'">'+(s.dashed?"┄ ":"━ ")+esc(s.name)+'</span>').join("")+'</div>';
 }
 function histogram(rows){
  if(!rows.length)return empty("No compatible recorded full-game margins in this view.");
  const buckets=[["≤−15",v=>v<=-15],["−15 to −5",v=>v>-15&&v<=-5],["−5 to 0",v=>v>-5&&v<0],["0",v=>v===0],["0 to +5",v=>v>0&&v<5],["+5 to +15",v=>v>=5&&v<15],["≥+15",v=>v>=15]].map(([label,test])=>({label,n:rows.filter(x=>test(x.value)).length}));
  const max=Math.max(1,...buckets.map(b=>b.n));return '<svg class="sdna-plot" viewBox="0 0 360 155" role="img" aria-label="'+esc(buckets.map(b=>b.label+": "+b.n).join("; "))+'"><line x1="5" y1="117" x2="355" y2="117" stroke="#565043"/>'+buckets.map((b,i)=>{const h=90*b.n/max,x=8+i*50;return '<rect x="'+x+'" y="'+(117-h)+'" width="39" height="'+h+'" rx="3" fill="'+(i<3?"#975d5b":i===3?"#88847a":"#d5b35b")+'"/><text x="'+(x+19.5)+'" y="'+(112-h)+'" text-anchor="middle" fill="#f0eee7" font-size="10">'+b.n+'</text><text x="'+(x+19.5)+'" y="131" text-anchor="middle" fill="#aaa49a" font-size="8">'+esc(b.label)+'</text>'}).join("")+'</svg>';
 }
 function tray(key,title,summary,content,open=false){
  return '<details class="sdna-panel sdna-tray" data-dna-tray="'+key+'"'+((ds.opened.has(key)?ds.opened.get(key):open)?" open":"")+'><summary><div><h3>'+title+'</h3><small>'+esc(summary)+'</small></div><span class="sdna-tray-toggle" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" focusable="false"><path class="sdna-toggle-corners" d="M14 3.2A9 9 0 0 1 20.8 10 M20.8 14A9 9 0 0 1 14 20.8 M10 20.8A9 9 0 0 1 3.2 14 M3.2 10A9 9 0 0 1 10 3.2"/><path class="sdna-toggle-horizontal" d="M1.5 12h21 M6.5 10.5v3 M17.5 10.5v3"/><path class="sdna-toggle-vertical" d="M12 1.5v21 M10.5 6.5h3 M10.5 17.5h3"/><circle class="sdna-toggle-center" cx="12" cy="12" r="1.75"/></svg></span></summary><div class="sdna-tray-body">'+content+'</div></details>';
 }
 function snapshot(data,today,scope){
  if(data.dataSource==="supabase"){ds.lastLive=data;return {data,stale:false}}
  return ds.lastLive?{data:ds.lastLive,stale:true}:null;
 }
 function renderHistory(el,data,today,scope){
  if(!el)return;
  for(const t of el.querySelectorAll("[data-dna-tray]"))ds.opened.set(t.dataset.dnaTray,t.open);
  const snap=snapshot(data,today,scope);
  if(!snap){el.innerHTML='<div class="sdna-panel"><h2>Signal DNA</h2>'+empty("Waiting for the live database. Historical analytics will appear automatically.")+'</div>';return}
  const scoped=ds.scope==="following"?scope:null,m=buildHistory(snap.data,today,scoped,ds.period),axis=m[ds.radar],k=ds.metric;
  if(!m.marginRows.some(r=>r.sport===ds.marginSport))ds.marginSport=breakdown(m.rows,r=>r.sport).find(s=>m.marginRows.some(r=>r.sport===s.label))?.label||"";
  const cursor=Math.max(0,Math.min(m.base.length-1,ds.cursor===null?m.base.length-1:ds.cursor)),point=m.base[cursor],priorPoint=m.ref[cursor],series=[{name:"Current",color:"#e8c66a",points:m.base},...(m.previous.n?[{name:"Previous",color:"#a7a39a",dashed:true,points:m.ref}]:[])];
  const marginRows=m.marginRows.filter(r=>r.sport===ds.marginSport),marginSports=[...new Set(m.marginRows.map(r=>r.sport).filter(Boolean))].sort();
  const top=m.sources.slice(0,3),sourceLines=top.map((s,i)=>({name:s.label,color:["#e8c66a","#70b79a","#a7b5d5"][i],points:timeline(s.rows,m.from,m.to)}));
  const range=fmtDay(m.from)+" – "+fmtDay(m.to),priorLabel=m.priorFrom?fmtDay(m.priorFrom)+" – "+fmtDay(m.priorTo):"All recorded history";
  const trends=discoverTrends(m.rows,m.prior),genome=genomeData(m.rows,ds.genome);
  const coverage=m.rows.filter(r=>finite(r.quotedPrice)&&Math.abs(r.quotedPrice)>=100).length, actual=m.rows.filter(r=>finite(r.actualUnits)&&finite(r.reportedUnits)&&r.reportedUnits>0);
  el.innerHTML='<div class="sdna-v2"><div class="sdna-controls">'+buttons("scope",[["following","Following"],["all","All Sources"]],ds.scope)+buttons("period",[["7","7D"],["30","30D"],["60","60D"],["all","ALL"]],ds.period)+'</div><div class="sdna-range-status">'+esc(range)+(snap.stale?" · Stale data":"") +'</div>'+
   tray("genome","Signal Genome",genome.edges.length+" relationships"+(snap.stale?" · Stale data":""),buttons("genome",[["sources","Source × sport"],["markets","Sport × market"]],ds.genome)+genomeMarkup(genome),true)+
   tray("trends","Trend Intelligence",trends.patterns.length+" historical groups · "+trends.improving.length+" highlighted improvements",trendMarkup(trends),false)+
   tray("profile","Performance Profile",pct(m.m.rate)+" win rate · "+m.m.n+" graded",'<div class="sdna-kicker"><span>'+esc(ds.scope==="all"?"ALL SOURCES":"FOLLOWED SOURCES")+'</span>'+info("Win rate is wins divided by wins plus losses. Pushes count as graded, not in win rate. Each axis uses the same 0–100% scale; missing observations have no point. All values are historical, not forecasts.")+'</div><div class="sdna-date">'+esc(range)+'</div><small class="sdna-data-status">'+(snap.stale?"Stale · last database snapshot":"Live · published graded records")+'</small>'+buttons("radar",[["sports","Sports"],["markets","Bet types"]],ds.radar)+radar(axis,m.previous.n>0)+'<div class="sdna-kpis">'+kpi("Win rate",pct(m.m.rate))+kpi("Graded",String(m.m.n),record(m.m))+kpi("Sim. net",units(m.m.net))+kpi("Sim. ROI",pct(m.m.roi))+'</div>',false)+
   tray("performance","Performance DNA",m.m.n?record(m.m)+" · "+pct(m.m.rate):"No graded records",buttons("metric",[["rate","Win rate"],["net","Sim. units"],["roi","Sim. ROI"]],k)+'<div class="sdna-chart-head"><div><strong>'+fmtMetric(point?.[k],k)+'</strong><small>'+esc(point?fmtDay(point.date):range)+'</small></div>'+(m.previous.n?'<div><small>Prior period</small><b>'+fmtMetric(priorPoint?.[k],k)+'</b></div>':"")+'</div>'+plot(series,k,cursor)+'<label class="sdna-scrubber">Date <input type="range" min="0" max="'+(m.base.length-1)+'" value="'+cursor+'" data-dna-cursor aria-label="Scrub performance date" '+(m.base.length<2?"disabled":"")+'></label><div class="sdna-kpis">'+kpi("Winning-day run",String(m.winStreak))+kpi("Losing-day run",String(m.lossStreak))+'</div><details class="sdna-explain"><summary>How performance is calculated</summary><p>Cumulative results from the selected start date. Simulated returns use 1 unit risk at −110 for every W/L/P, not actual returns. Previous period: '+esc(priorLabel)+'. Day runs count consecutive active days with more wins or losses; tied days break a run.</p></details>',false)+
   tray("breakdown",ds.radar==="sports"?"Sport DNA":"Bet Type DNA",m.rows.length+" graded selections",axis.map(a=>bar(a.label,a.current,a.prior)).join("")+'<details class="sdna-explain"><summary>How the chart works</summary><p>Gold shows current win rate; the thin marker shows prior-period win rate. Sample sizes matter. Results with fewer than 10 graded records are marked as small samples.</p></details>',false)+
   tray("lines","Line DNA",m.lines.reduce((s,r)=>s+r.n,0)+" classified",m.lines.map(r=>bar(r.label,r)).join("")||empty("No classified spread or total selections."),false)+
   tray("margin","Margin DNA",m.marginRows.length+" compatible scores",marginSports.length?buttons("marginSport",marginSports.map(s=>[s,s]),ds.marginSport)+histogram(marginRows)+'<div class="sdna-kpis">'+kpi("Mean margin",marginRows.length?(marginRows.reduce((s,r)=>s+r.value,0)/marginRows.length).toFixed(1):"—")+kpi("Scored",String(marginRows.length))+'</div><details class="sdna-explain"><summary>How margins are calculated</summary><p>Selection-relative full-game spread/total margin; positive means the reported line was exceeded. Only scores consistent with the graded outcome are included. Separate sports are not pooled.</p></details>':empty("No compatible score data."),false)+
   tray("consensus","Consensus DNA",m.agreement.buckets.reduce((s,r)=>s+r.n,0)+" distinct matched selections",m.agreement.buckets.map(r=>bar(r.label,r)).join("")+'<details class="sdna-explain"><summary>How agreement is calculated</summary><p>Exact event, market, side and line; one outcome per distinct selection. Repeated shows or attributed personalities count once. Conflicting graded records are excluded ('+m.agreement.inconsistent+'). Agreement is historical, not a probability.</p></details>',false)+
   tray("sources","Source DNA",m.sources.length+" attributed sources",sourceLines.length?plot(sourceLines,"net",null,false)+m.sources.slice(0,12).map(s=>bar(s.label,s)).join("")+'<details class="sdna-explain"><summary>Source attribution</summary><p>Top three lines by number of graded selections; simulated net at −110. Named personalities only when attributed; otherwise grouped by show. Bars show win rate.</p></details>':empty("No attributed records in this view."),false)+
   tray("teams","Team DNA",m.teams.length+" team / sport groups",m.teams.slice(0,12).map(r=>bar(r.label,r)).join("")||empty("No team-attributed selections."),false)+
   tray("market","Market DNA",coverage+" quoted odds · "+m.publication.length+" snapshots",'<div class="sdna-kpis">'+kpi("Quoted odds",coverage+" / "+m.rows.length)+kpi("Visible snapshots",String(m.publication.length))+kpi("Reported stakes",String(m.rows.filter(r=>finite(r.reportedUnits)&&r.reportedUnits>0).length))+kpi("Actual results",String(actual.length))+'</div>'+(m.publication.length?'<p class="sdna-no-data">Publication snapshots are available; closing-line history is not implied.</p>':empty("Historical sportsbook snapshots are not available in this view."))+m.odds.map(r=>bar(r.label,r)).join("")+'<details class="sdna-explain"><summary>Market coverage</summary><p>Quotes are original reported prices. Publication snapshots are counted only when the API provides recorded quotes. No closing-line value or actual ROI is inferred from simulated units.</p></details>',false)+
   '</div>';
  // Delegation survives the existing 60-second application refresh. Preserve tray,
  // scope, time range, metric and scrubber state across automatic data updates.
  el.onkeydown=ev=>{
   if((ev.key==="Enter"||ev.key===" ")&&selectGenome(ev.target))
    ev.preventDefault();
  };
  el.onclick=ev=>{
   if(selectGenome(ev.target))return;
   const b=ev.target.closest("button");if(!b)return;for(const key of ["scope","period","radar","metric","marginSport","genome"]){const val=b.dataset["dna"+key[0].toUpperCase()+key.slice(1)];if(val!==undefined){ds[key]=val;if(key==="period"||key==="scope")ds.cursor=null;renderHistory(el,data,today,scope);break}}};
  el.oninput=ev=>{if(ev.target.matches("[data-dna-cursor]")){ds.cursor=Number(ev.target.value);const point=m.base[ds.cursor],priorPoint=m.ref[ds.cursor],head=el.querySelector(".sdna-chart-head"),svg=el.querySelector('[data-dna-tray="performance"] .sdna-plot');if(head)head.innerHTML='<div><strong>'+fmtMetric(point?.[k],k)+'</strong><small>'+esc(fmtDay(point.date))+'</small></div>'+(m.previous.n?'<div><small>Prior period</small><b>'+fmtMetric(priorPoint?.[k],k)+'</b></div>':"");if(svg){const holder=el.ownerDocument.createElement("div");holder.innerHTML=plot(series,k,ds.cursor);svg.replaceWith(holder.firstElementChild)}}};
 }

 root.SignalDNA={evMarkup,quoteEV,potdRecord,potdArchive,pickSlipControls,slipTile,prepareSlip,browserEvidenceUrl,groups,split,featured,rankPOTD,render,buildHistory,margin,agreements,stats,radar,plot,discoverTrends,genomeData,distinctResults};
})(globalThis);






