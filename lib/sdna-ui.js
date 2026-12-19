// Shared daily Signal/sDNA presentation. Counts verified independent source records, not probabilities.
(function(root){
 const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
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
 const art=r=>root.SignalUIIcons?.teamBadge(r.sport,r.team)||"",opp=r=>root.SignalUIIcons?.teamBadge(r.sport,r.opponent)||"";
 const stamp=r=>new Date(r.startTime).toLocaleTimeString("en-US",{timeZone:"America/Detroit",hour:"numeric",minute:"2-digit"})+" ET";
 function matchup(r){return '<div class="sdna-matchup">'+art(r)+'<span>VS</span>'+opp(r)+'</div><div class="sdna-match-name">'+esc(r.team+" vs "+r.opponent)+'</div><small class="sdna-time">'+esc(r.sport+" · "+stamp(r))+'</small>'}
 const bars=n=>'<div class="sdna-segments" aria-hidden="true">'+Array.from({length:Math.min(n,8)},()=>'<i></i>').join("")+'</div>';
 const avatars=g=>'<div class="sdna-avatars">'+g.items.slice(0,8).map(({row:r})=>root.SignalUIIcons?.avatar(r.handicapper||r.host||r.source,String(r.source).slice(0,2).toUpperCase(),"sdna-avatar",r.source)||"").join("")+'</div>';
 const evidence=g=>'<details class="sdna-evidence"><summary>View sources <span>›</span></summary>'+g.items.map(({row:r})=>'<a href="'+esc(r.sourceUrl)+'" target="_blank" rel="noopener noreferrer">'+esc((r.handicapper||r.host||r.source)+" · "+r.source)+'</a>').join("")+'</details>';
 // The hero must remain useful even when no two sources agree. This is a published
 // selection, not an algorithmic recommendation, and it never invents a count.
 function featured(data,today,scope,now=Date.now()){
  const settled=new Set((data.history||[]).map(r=>r.id).filter(Boolean));
  return (data.pendingPicks||[]).filter(r=>r.selection&&r.source&&r.team&&r.opponent&&typeof r.sourceUrl==="string"&&/^https:\/\//i.test(r.sourceUrl)&&!settled.has(r.id)&&!/^settled$|^win$|^loss$|^push$|^void$|^won$|^lost$|^cancelled$|^canceled$/i.test(String(r.status||r.result||""))&&Date.parse(r.startTime)>now&&(!scope||scope.includes(r))).sort((a,b)=>Date.parse(a.startTime)-Date.parse(b.startTime)||String(a.id||a.selection).localeCompare(String(b.id||b.selection)))[0]||null;
 }
 function featureMarkup(r,today){
  const odds=r.quotedPrice??r.reportedOdds,price=typeof odds==="number"&&Math.abs(odds)>=100?(odds>0?"+":"")+odds:"";
  const gameDay=dayOf(r),date=gameDay!==today?new Date(r.startTime).toLocaleDateString("en-US",{timeZone:"America/Detroit",weekday:"short",month:"short",day:"numeric"})+" · ":"";
  const name=r.handicapper||r.host||r.source;
  return '<div class="sdna-matchup">'+art(r)+'<span>VS</span>'+opp(r)+'</div><div class="sdna-match-name">'+esc(r.team+" vs "+r.opponent)+'</div><small class="sdna-time">'+esc(date+r.sport+" · "+stamp(r))+'</small><strong class="sdna-selection sdna-feature-pick">'+esc(r.selection)+'</strong><div class="sdna-feature-source">'+(root.SignalUIIcons?.avatar(name,String(r.source).slice(0,2).toUpperCase(),"sdna-avatar",r.source)||"")+'<span>'+esc(r.source)+(price?' · '+esc(price):"")+'</span></div><a class="sdna-action" href="'+esc(r.sourceUrl)+'" target="_blank" rel="noopener noreferrer">View source <span>›</span></a>';
 }
 function render({data,today,scope,allScope,daily,dna}){
  const all=groups(data,today),dailyGroups=groups(data,today,allScope),follow=groups(data,today,scope),top=all.find(g=>g.items.length>=2),mine=follow.find(g=>g.items.length>=2),dailyTop=dailyGroups.find(g=>g.items.length>=2),divided=split(all),single=featured(data,today,allScope);
  daily.innerHTML='<article class="sdna-card sdna-hero"><h2>THE DAILY SIGNAL</h2>'+(dailyTop?matchup(dailyTop.row)+'<strong class="sdna-selection">'+esc(dailyTop.row.selection)+'</strong>'+bars(dailyTop.items.length)+'<div>'+dailyTop.items.length+' sources agree</div><a class="sdna-action" href="#sdna">View agreement <span>›</span></a>':single?featureMarkup(single,today):'<div class="sdna-empty">No upcoming published selections in this view.</div><a class="sdna-action" href="#sdna">View sDNA <span>›</span></a>')+'</article>';
  dna.innerHTML='<article class="sdna-card sdna-hero"><h2>STRONGEST AGREEMENT</h2>'+(top?matchup(top.row)+'<strong class="sdna-selection">'+esc(top.row.selection)+'</strong>'+avatars(top)+bars(top.items.length)+'<div>'+top.items.length+' sources agree</div>'+evidence(top):'<p class="sdna-empty">No verified agreement yet today.</p>')+'</article>'+
   '<article class="sdna-card"><h2>MOST DIVIDED</h2>'+(divided?matchup(divided.a.row)+'<div class="sdna-split-label"><span>'+esc(divided.a.row.selection)+' · '+divided.left.length+'</span><span>'+esc(divided.b.row.selection)+' · '+divided.right.length+'</span></div><div class="sdna-split"><i style="width:'+(100*divided.left.length/(divided.left.length+divided.right.length))+'%"></i></div>'+evidence({...divided.a,items:divided.left})+evidence({...divided.b,items:divided.right}):'<p class="sdna-empty">No opposing verified selections today.</p>')+'</article>'+
   '<article class="sdna-card"><h2>YOUR CIRCLE AGREES</h2>'+(mine?'<strong class="sdna-selection">'+esc(mine.row.selection)+'</strong>'+avatars(mine)+'<small>'+mine.items.length+' followed sources agree</small>'+evidence(mine):'<p class="sdna-empty">No agreement among followed sources yet.</p>')+'</article>';
 }
 root.SignalDNA={groups,split,featured,render};
})(globalThis);
