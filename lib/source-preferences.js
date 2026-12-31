(function(root){root.SignalSourcePreferences=(function createSourcePreferences(catalog){
 const KEY="signal.sources.preferences.v1",sports=["NFL","NCAAF","NBA","NCAAB","NHL","MLB"];
 const defaults={"The Daily Juice":"feed:daily-juice","Sharp or Square":"feed:sharp-or-square","Kickoff with Boomer and Valenti":"feed:boomer-valenti"};
 const defaultIds=Object.values(defaults);
 const candidates=catalog.map(([id,name,mark,detail,sports,platforms,url,note])=>({id,name,mark,detail,sports,platforms,url,note,active:false}));
 const hosts=[["person:matt-perrault","Matt Perrault","MP","The Daily Juice",["NFL","NCAAF","NBA","NCAAB","NHL","MLB"]],["person:simon-hunter","Simon Hunter","SH","Sharp or Square",["NFL"]],["person:chad-millman","Chad Millman","CM","Sharp or Square",["NFL"]],["person:boomer-esiason","Boomer Esiason","BE","Kickoff with Boomer and Valenti",["NFL"]],["person:mike-valenti","Mike Valenti","MV","Kickoff with Boomer and Valenti",["NFL"]]].map(([id,name,mark,feed,sports])=>({id,name,mark,feed,detail:feed,sports,platforms:["Podcast"],active:true,kind:"person"}));
 const people=[...hosts,...candidates.map(s=>({...s,kind:"person"}))];
 const feedId=name=>defaults[name]||"feed:"+name.replace(/[^a-zA-Z0-9 ._-]/g,"-");
 function registeredPeople(data={}){
  const byId=new Map();
  for(const {source,name} of (data.sourceHosts||[])){
   const feed=(data.sources||[]).find(x=>x.name===source);
   if(!feed||typeof name!=="string"||hosts.some(h=>h.name===name))continue;
   const id="person:"+name.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
   if(id==="person:")continue;
   const prior=byId.get(id),feeds=[...new Set([...(prior?.feeds||[]),source])];
   byId.set(id,{id,name,mark:name.split(/\s+/).slice(0,2).map(v=>v[0]).join(""),feed:feeds[0],feeds,detail:feeds.join(" · "),sports:[...new Set([...(prior?.sports||[]),...(feed.sport==="Multi-sport"?sports:String(feed.sport||"").split(/\s*\/\s*/))])],platforms:["Podcast"],url:feed.url,note:"Only explicitly attributed selections count toward this personality.",active:true,kind:"person"});
  }
  return [...byId.values()];
 }
 function publishedPeople(data){if(data?.dataSource!=="supabase")return [];const byName=new Map();for(const row of [...(data.history||[]),...(data.pendingPicks||[])]){if(typeof row.handicapper!=="string"||!row.handicapper.trim()||!(data.sources||[]).some(s=>s.name===row.source)||hosts.some(h=>h.name===row.handicapper))continue;const name=row.handicapper.trim(),id="person:"+name.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");if(id==="person:")continue;const known=people.find(p=>p.id===id),prior=byName.get(id);const sports=[...new Set([...(prior?.sports||[]),row.sport].filter(Boolean))];byName.set(id,{...known,id,name,mark:name.split(/\s+/).slice(0,2).map(v=>v[0]).join(""),feed:row.source,detail:row.source,sports,platforms:known?.platforms||["Podcast"],url:known?.url||row.sourceUrl,active:true,kind:"person"})}return [...byName.values()]}
 function personId(row,data){
  if(typeof row.handicapperId==="string"&&people.some(p=>p.id===row.handicapperId))return row.handicapperId;
  if(typeof row.handicapper!=="string")return null;
  const match=hosts.find(p=>p.feed===row.source&&p.name===row.handicapper);
  return match?.id||registeredPeople(data).find(p=>p.name===row.handicapper&&p.feeds.includes(row.source))?.id||publishedPeople(data).find(p=>p.name===row.handicapper&&p.feed===row.source)?.id||null;
 }
 const canonicalId=id=>id===feedId("Tony's Picks Best Bets")?feedId("Tony's Picks"):id;
 const unique=a=>[...new Set(a.filter(x=>typeof x==="string"&&x.length>0&&x.length<200).map(canonicalId))];
 function read(storage){try{const raw=storage.getItem(KEY);if(raw===null)return {version:1,followed:[...defaultIds]};const v=JSON.parse(raw);if(v?.version===1&&Array.isArray(v.followed))return {version:1,followed:unique(v.followed),...(Array.isArray(v.disabled)&&v.disabled.length?{disabled:unique(v.disabled)}:{})};}catch{}return {version:1,followed:[...defaultIds]}}
 function write(storage,prefs){try{storage.setItem(KEY,JSON.stringify({version:1,followed:unique(prefs.followed),...(prefs.disabled?.length?{disabled:unique(prefs.disabled)}:{})}));return true}catch{return false}}
 function toggle(prefs,id){return {...prefs,version:1,followed:prefs.followed.includes(id)?prefs.followed.filter(x=>x!==id):unique([...prefs.followed,id])}}
 function enabled(prefs,s){return !prefs.disabled?.includes(s.id)&&(unique(prefs.followed).includes(s.id)||!!(s.feed&&unique(prefs.followed).includes(feedId(s.feed))))}
 function setEnabled(prefs,s,on){const followed=unique(prefs.followed).filter(x=>x!==s.id),disabled=(prefs.disabled||[]).filter(x=>x!==s.id);if(on)followed.push(s.id);else if(s.kind==="person")disabled.push(s.id);return {version:1,followed:unique(followed),...(disabled.length?{disabled:unique(disabled)}:{})}}

 function list(data){const newHosts=registeredPeople(data),published=publishedPeople(data).filter(p=>!newHosts.some(h=>h.id===p.id)),registered=(data.sources||[]).filter(s=>s.kind==="person").map(s=>s.id);return [...(data.sources||[]).map(s=>({id:s.kind==="person"?s.id:feedId(s.name),name:s.name,mark:({"The Daily Juice":"DJ","Sharp or Square":"S/S","Kickoff with Boomer and Valenti":"BV"})[s.name]||s.name.split(/\s+/).slice(0,2).map(v=>v[0]).join(""),detail:s.feeds?.length>1?s.platforms.join(" · "):s.platform&&s.platform!=="Podcast"?(s.handle?"@"+s.handle+" · "+s.platform:"Registered "+s.platform+" source"):"Existing podcast",sports:s.sport==="Multi-sport"?[...sports]:[s.sport].filter(Boolean),platforms:Array.isArray(s.platforms)?s.platforms:[s.platform||"Podcast"],url:s.url,note:s.note,sourceStatus:s.status,active:true,kind:s.kind})),...hosts.filter(h=>(data.sources||[]).some(s=>s.name===h.feed)).map(h=>({...h,url:(data.sources||[]).find(s=>s.name===h.feed)?.url,note:"Individual attribution only where explicitly recorded."})),...newHosts,...candidates.filter(s=>!published.some(p=>p.id===s.id)&&!newHosts.some(p=>p.id===s.id)).map(s=>({...s,kind:"person"})),...published.filter(s=>!registered.includes(s.id))]}
 function cards(data){
  // Catalog and roster entries provide metadata only. A show-level pick
  // belongs to the show until a person is explicitly credited.
  const shows=new Set(),showOnly=new Set(),ids=new Set(),names=new Set();
  for(const row of [...(data.history||[]),...(data.pendingPicks||[])]){
   if(row.source){shows.add(row.source);if(!row.handicapperId&&!(typeof row.handicapper==="string"&&row.handicapper.trim()))showOnly.add(row.source);}
   if(row.handicapperId)ids.add(row.handicapperId);
   else if(typeof row.handicapper==="string")names.add(row.handicapper.trim());
  }
  const rows=list(data).filter(s=>s.kind==="person"
   ? ids.has(s.id)||names.has(s.name)||(!s.feed&&shows.has(s.name))
   : shows.has(s.name));
  const represented=new Set(rows.filter(s=>s.kind==="person"&&s.feed).map(s=>s.feed));
  return rows.filter(s=>s.kind==="person"||!represented.has(s.name)||showOnly.has(s.name));
 }
 function filter(rows,prefs,{view="all",sport="all",platform="all",query=""}={}){const q=query.trim().toLowerCase();return rows.filter(s=>(view==="all"||(view==="following"?enabled(prefs,s):!enabled(prefs,s)))&&(sport==="all"||s.sports.includes(sport))&&(platform==="all"||s.platforms.includes(platform))&&(!q||[s.name,s.detail,...s.sports,...s.platforms].join(" ").toLowerCase().includes(q)))}
 const scope=function sourceScope(data,prefs,mode="following"){
 const known=new Map((data.sources||[]).map(s=>[s.name,feedId(s.name)]));
 const ids=new Set(unique(prefs.followed));
 const registeredHosts=registeredPeople(data);
 const today=new Intl.DateTimeFormat("en-CA",{timeZone:"America/Detroit",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
 const historicalPending=(data.pendingPicks||[]).filter(row=>{
  const start=Date.parse(row.startTime||"");
  if(Number.isFinite(start))return start<=Date.now();
  return typeof row.gameDate==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(row.gameDate)&&row.gameDate<today;
 });
 const history=[...(data.history||[])],seen=new Set(history.map(row=>row.id).filter(Boolean));
 for(const row of historicalPending)if(!row.id||!seen.has(row.id)){history.push(row);if(row.id)seen.add(row.id)}
 const includes=row=>{if(mode==="all")return true;const person=personId(row,data);if(person&&prefs.disabled?.includes(person))return false;if(person)return ids.has(known.get(row.source)||"feed:"+row.source)||ids.has(person);const associated=hosts.filter(h=>h.feed===row.source);if(associated.length){const active=associated.filter(h=>enabled(prefs,h));return active.length>0&&(ids.has(known.get(row.source)||"feed:"+row.source)||associated.length===1)}return ids.has(known.get(row.source)||"feed:"+row.source)||(!row.handicapper&&registeredHosts.some(h=>h.feeds.includes(row.source)&&enabled(prefs,h)))};
 const scopedHistory=history.filter(includes);
 const sources=(data.sources||[]).filter(s=>mode==="all"||includes({source:s.name})||scopedHistory.some(x=>x.source===s.name)||hosts.some(h=>h.feed===s.name&&enabled(prefs,h)));
 return {includes,history:scopedHistory,sources};
};
 return {KEY,defaultIds,read,write,toggle,list,cards,filter,scope,personId,enabled,setEnabled};
})([["person:rob-donaldson","Rob Donaldson","RD","Rob’s Best Bets",["NCAAB","NCAAF","MLB","NFL"],["YouTube","X"],"https://www.youtube.com/RobDonaldson","Commercial affiliations; personal selection history unverified."],["person:drew-dinsick","Drew Dinsick","DD","Deep Dive",["NFL","NBA"],["Podcast","X"],"https://podcasts.apple.com/us/podcast/deep-dive-gambling-podcast/id1270364139","Feed and personal selections require validation."],["person:andy-molitor","Andy Molitor","AM","Deep Dive",["NFL"],["Podcast","Newsletter","X"],"https://deepdivenews.beehiiv.com/","Newsletter and feed require validation."],["person:greg-peterson","Greg Peterson","GP","Coast to Coast Hoops / Baseball Betting Show",["NCAAB","MLB"],["Podcast","Website"],"https://vsin.com/hosts/greg-peterson/","Commercial network affiliation; distinguish projections from selections."],["person:ryan-gilbert","Ryan Gilbert","RG","Hockey Gambling Podcast",["NHL"],["Podcast","X"],"https://www.sportsgamblingpodcast.com/podcasts/hockey-gambling-podcast/","Commercial network affiliation; speaker attribution required."],["person:eric-wright","Eric Wright","EW","Free NFL Bets",["NFL"],["Podcast","X","YouTube"],"https://podcasts.apple.com/us/podcast/free-nfl-bets/id1578985617","Named host; historical losing records in episode descriptions. Original pregame access, complete records and independence unverified."]]);})(globalThis);


