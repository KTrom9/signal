globalThis.SignalProfiles=(function createProfileModel(){
 const model=globalThis.SignalSourcePreferences;
 const norm=v=>String(v??"").trim().toLowerCase().replace(/\s+/g," ");
 const safe=v=>typeof v==="string"&&/^https:\/\//i.test(v);
 const finite=v=>typeof v==="number"&&Number.isFinite(v);
 const market=row=>{const m=norm(row.market);return ({spreads:"spread",totals:"total",h2h:"moneyline"})[m]||m};
 const date=row=>row.gameDate||row.date||"";
 const exactDate=v=>typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v);
 function event(row){if(row.eventId)return norm(row.eventId);const a=norm(row.team),b=norm(row.opponent);return exactDate(date(row))&&a&&b&&row.sport?[norm(row.sport),date(row),...[a,b].sort()].join("|"):null}
 function pickKey(row){
  const ev=event(row),m=market(row),team=norm(row.team),direction=norm(row.direction);
  if(!ev||!m)return null;
  if(m==="moneyline")return team?JSON.stringify([ev,m,team]):null;
  if(!finite(row.line))return null;
  if(m.includes("spread"))return team?JSON.stringify([ev,m,team,row.line]):null;
  if(m.includes("total")&&["over","under"].includes(direction))return JSON.stringify([ev,m,m.includes("team")?team:"",direction,row.line]);
  return null;
 }
 function quality(row){
  if(!safe(row.sourceUrl))return "unverified";
  if(row.attributionVerified===true&&row.selectionVerified===true)return "verified";
  if(/publisher transcript verified/i.test(row.evidenceStatus||"")&&/speaker verified/i.test(row.provenance||""))return "verified";
  return "provisional";
 }
 const isExplicit=row=>!/lean|discussion|speculat|hypothetic|retrospective|conditional/i.test(String(row.type||""))&&!!(row.selection||row.team);
 function collect(data){
  const settledIds=new Set((data.history||[]).map(x=>x.id).filter(Boolean));
  const entries=[...(data.history||[]).map(row=>({row,settled:true})),...(data.pendingPicks||[]).filter(x=>!settledIds.has(x.id)).map(row=>({row,settled:false}))];
  const seen=new Map(),out=[];
  for(const {row,settled} of entries){
   const id=model.personId(row,data);if(!id||!isExplicit(row)||!safe(row.sourceUrl))continue;
   const key=pickKey(row),keys=[row.id&&id+"|id|"+row.id,key&&id+"|pick|"+key].filter(Boolean),existing=keys.map(k=>seen.get(k)).find(Boolean);
   if(existing){for(const k of keys)seen.set(k,existing);if(!existing.evidence.includes(row.sourceUrl))existing.evidence.push(row.sourceUrl);if(settled&&!existing.settled){existing.row=row;existing.settled=true;existing.quality=quality(row)}continue}
   const item={id,row,settled,quality:quality(row),key,evidence:[row.sourceUrl]};keys.forEach(k=>seen.set(k,item));out.push(item);
  }
  return out;
 }
 function stats(entries,grade){
  let w=0,l=0,p=0,pending=0,verified=0,verifiedGraded=0,reportedStake=0,stakeCount=0,paper=0,reportedRisk=0,reportedNet=0,priced=0;
  for(const item of entries){const x=item.row,g=item.settled&&safe(x.scoreUrl)?grade(x):"Pending";if(item.quality==="verified")verified++;if(g==="Win")w++;else if(g==="Loss")l++;else if(g==="Push")p++;else pending++;
   if(g!=="Pending"&&item.quality==="verified")verifiedGraded++;
   const stake=x.reportedUnits,odds=x.quotedPrice;
   if(finite(stake)&&stake>0){reportedStake+=stake;stakeCount++}
   if(g==="Win")paper+=100/110;else if(g==="Loss")paper--;
   if(g!=="Pending"&&item.quality==="verified"&&x.wagerVerified===true&&finite(stake)&&stake>0&&finite(odds)&&Math.abs(odds)>=100){reportedRisk+=stake;reportedNet+=g==="Win"?stake*(odds>0?odds/100:100/Math.abs(odds)):g==="Loss"?-stake:0;priced++}
  }
  const n=w+l+p;
  const clv=entries.filter(({row:r,quality:q})=>q==="verified"&&r.closingLineVerified===true&&finite(r.clvProbabilityPoints)&&safe(r.closingSourceUrl));
  return {w,l,p,n,pending,verified,verifiedGraded,total:entries.length,rate:w+l?100*w/(w+l):null,paper:n?paper:null,roi:n?100*paper/n:null,reportedStake:stakeCount?reportedStake:null,stakeCount,reportedROI:reportedRisk?100*reportedNet/reportedRisk:null,priced,actualROI:null,clv:clv.length?clv.reduce((a,b)=>a+b.row.clvProbabilityPoints,0)/clv.length:null,clvCount:clv.length};
 }
 function windowed(entries,days,today){if(days==="all")return entries;const start=new Date(today+"T12:00:00Z");start.setUTCDate(start.getUTCDate()-Number(days)+1);const from=start.toISOString().slice(0,10);return entries.filter(({row})=>exactDate(row.date)&&row.date>=from&&row.date<=today)}
 function leaderboard(data,grade,days,today){
  const validDate=value=>exactDate(value)&&Number.isFinite(Date.parse(value+"T12:00:00Z"))&&new Date(value+"T12:00:00Z").toISOString().slice(0,10)===value;
  if(!validDate(today))return [];
  const start=new Date(today+"T12:00:00Z");if(!Number.isFinite(start.getTime()))return [];
  if(days!=="all")start.setUTCDate(start.getUTCDate()-Number(days)+1);
  const from=days==="all"?"0000-01-01":start.toISOString().slice(0,10),byPerson=new Map();
  for(const item of collect(data)){
   const row=item.row,settledDate=row.settledDate||row.gameDate||row.date,result=grade(row);
   if(item.quality!=="verified"||!item.settled||!safe(row.scoreUrl)||!validDate(settledDate)||settledDate<from||settledDate>today||!["Win","Loss","Push"].includes(result))continue;
   if(!byPerson.has(item.id))byPerson.set(item.id,[]);
   byPerson.get(item.id).push({item,settledDate,result});
  }
  const people=new Map(model.cards(data).filter(person=>person.kind==="person").map(person=>[person.id,person]));
  return [...byPerson].map(([id,results])=>{
   const person=people.get(id);if(!person)return null;
   const result=stats(results.map(x=>x.item),grade),daily=new Map();
   for(const row of results)daily.set(row.settledDate,(daily.get(row.settledDate)||0)+(row.result==="Win"?100/110:row.result==="Loss"?-1:0));
   const dates=[...daily.keys()].sort(),trendFrom=days==="all"?dates[0]:from,points=[{date:trendFrom,net:0}];let net=0;
   for(const date of dates){net+=daily.get(date);points.push({date,net})}
   if(dates.at(-1)!==today)points.push({date:today,net});
   return {id,name:person.name,feed:person.feed||person.name,entries:result.n,w:result.w,l:result.l,p:result.p,rate:result.rate,net:result.paper,trend:{from:trendFrom,to:today,points}};
  }).filter(Boolean).sort((a,b)=>b.net-a.net||(b.rate??-1)-(a.rate??-1)||b.entries-a.entries||a.name.localeCompare(b.name));
 }
 function showLeaderboard(data,grade,days,today){
  const validDate=value=>exactDate(value)&&Number.isFinite(Date.parse(value+"T12:00:00Z"))&&new Date(value+"T12:00:00Z").toISOString().slice(0,10)===value;
  if(!validDate(today))return [];
  const start=new Date(today+"T12:00:00Z");if(days!=="all")start.setUTCDate(start.getUTCDate()-Number(days)+1);
  const from=days==="all"?"0000-01-01":start.toISOString().slice(0,10),byShow=new Map(),seen=new Set();
  for(const row of data.history||[]){
   const day=row.settledDate||row.gameDate||row.date;
   if(!row.source||!safe(row.scoreUrl)||!validDate(day)||day<from||day>today)continue;
   const result=grade(row);if(!["Win","Loss","Push"].includes(result))continue;
   const key=row.id&&JSON.stringify([row.source,row.id]);if(key&&seen.has(key))continue;if(key)seen.add(key);
   if(!byShow.has(row.source))byShow.set(row.source,[]);
   byShow.get(row.source).push({row,settledDate:day,result});
  }
  return [...byShow].map(([name,results])=>{
   const daily=new Map();let w=0,l=0,p=0;
   for(const item of results){if(item.result==="Win")w++;else if(item.result==="Loss")l++;else p++;daily.set(item.settledDate,(daily.get(item.settledDate)||0)+(item.result==="Win"?100/110:item.result==="Loss"?-1:0))}
   const dates=[...daily.keys()].sort(),trendFrom=days==="all"?dates[0]:from,points=[{date:trendFrom,net:0}];let net=0;
   for(const date of dates){net+=daily.get(date);points.push({date,net})}
   if(dates.at(-1)!==today)points.push({date:today,net});
   return {id:name,name,feed:name,entries:w+l+p,w,l,p,rate:w+l?100*w/(w+l):null,net,trend:{from:trendFrom,to:today,points}};
  }).sort((a,b)=>b.net-a.net||(b.rate??-1)-(a.rate??-1)||b.entries-a.entries||a.name.localeCompare(b.name));
 }
 function trend14(rows,metrics,today){
  if(!exactDate(today))return null;
  const end=new Date(today+"T12:00:00Z");if(!Number.isFinite(end.getTime()))return null;
  const dates=Array.from({length:14},(_,i)=>{const d=new Date(end);d.setUTCDate(d.getUTCDate()-13+i);return d.toISOString().slice(0,10)});
  const grouped=new Map(dates.map(d=>[d,[]]));
  for(const row of rows){const d=row.settledDate||row.gameDate||row.date;if(grouped.has(d))grouped.get(d).push(row)}
  let net=0,w=0,l=0,p=0;const values=[0];
  for(const d of dates){const m=metrics(grouped.get(d));w+=m.w;l+=m.l;p+=m.p;net+=m.w-m.l;values.push(net)}
  return {dates,values,w,l,p,n:w+l+p,net,direction:net>0?"up":net<0?"down":"flat"};
 }
 // Use a labeled show-level fallback only when no individual graded results exist in the window.
 function cardTrend(person,individual,archive,metrics,today){
  const own=trend14(individual,metrics,today);
  if(own?.n)return {trend:own,scope:person.kind==="person"?"individual":"show"};
  const shared=person.feed?trend14(archive,metrics,today):null;
  return shared?.n?{trend:shared,scope:"show"}:{trend:null,scope:"none"};
 }
 function relation(a,b){
  if(a.id===b.id||!a.key||!b.key||a.quality!=="verified"||b.quality!=="verified")return null;
  const x=a.row,y=b.row;if(event(x)!==event(y)||market(x)!==market(y))return null;
  if(a.key===b.key)return "agree";
  const m=market(x),opposite=norm(x.team)===norm(y.opponent)&&norm(x.opponent)===norm(y.team);
  if(m==="moneyline"&&opposite)return "disagree";
  if(m.includes("spread")&&opposite&&x.line===-y.line)return "disagree";
  if(m.includes("total")&&x.line===y.line&&(!m.includes("team")||norm(x.team)===norm(y.team))&&["over","under"].includes(norm(x.direction))&&["over","under"].includes(norm(y.direction))&&norm(x.direction)!==norm(y.direction))return "disagree";
  return null;
 }
 function comparisons(own,all){const rows=[];for(const a of own)for(const b of all){const kind=relation(a,b);if(kind)rows.push({a,b,kind})}return rows}
 function isPodcastFailure(health){return !!health&&['pipeline_error','feed_unavailable'].includes(health.status)}
 function podcastStatus(person,data,day,now=Date.now()){
  const source=person.feed||person.name;
  const meta=(data.sources||[]).find(s=>s.name===source);
  const feeds=meta?.feeds?.length?meta.feeds:[{name:source,platform:meta?.platform||"Podcast"}];
  const errors=[];
  for(const feed of feeds){
   const progress=(data.feedProgress||[]).find(x=>x.source===feed.name);
   if(progress?.failed>0){
    const unit=feed.platform==="YouTube"?"videos":"episodes";
    errors.push((feeds.length>1?feed.platform+" · ":"")+progress.completed+"/"+progress.indexed+" "+unit+" processed · "+progress.failed+" retrieval failure"+(progress.failed===1?"":"s"));
   }else if(!progress||feeds.length===1){
    const health=(data.podcastHealth||[]).find(x=>x.source===feed.name&&x.coverage_date===day);
    if(health?.status==="feed_unavailable")errors.push(feed.platform+" feed check failed · retry pending");
   }
  }
  if(errors.length)return {message:errors.join(" | "),status:"pipeline_error",count:null,checkedAt:null};
  // The feed monitor owns release-check results. A completed inventory should
  // not inherit an old feed-unavailable warning after successful discovery.
  if(feeds.length>1&&feeds.some(f=>(data.feedProgress||[]).some(x=>x.source===f.name))&&(data.podcastHealth||[]).some(x=>feeds.some(f=>f.name===x.source)&&x.status==="feed_unavailable"))return null;
  if(!["The Daily Juice","Sharp or Square","Kickoff with Boomer and Valenti"].includes(source)&&!(data.podcastHealth||[]).some(x=>x.source===source))return null;
  const row=(data.podcastHealth||[]).find(x=>x.source===source&&x.coverage_date===day);
  if(!row)return {message:"Today's podcast coverage has not been confirmed yet.",status:"pending",count:null,checkedAt:null};
  if(!Number.isFinite(Date.parse(row.checked_at))||(row.status!=="published"&&row.status!=="awaiting_release"&&now-Date.parse(row.checked_at)>4*3600000))return {message:"Latest coverage check is stale; current status may have changed.",status:"pending",count:row.selection_count,checkedAt:row.checked_at};
  return {message:row.message,status:row.status,count:row.selection_count,checkedAt:row.checked_at};
 }
 return {isPodcastFailure,podcastStatus,collect,stats,windowed,leaderboard,showLeaderboard,comparisons,quality,pickKey,trend14,cardTrend};
})();

