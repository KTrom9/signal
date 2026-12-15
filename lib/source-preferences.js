(function(root){root.SignalSourcePreferences=(function createSourcePreferences(catalog){
 const KEY="signal.sources.preferences.v1",sports=["NFL","NCAAF","NBA","NCAAB","NHL","MLB"];
 const defaults={"The Daily Juice":"feed:daily-juice","Sharp or Square":"feed:sharp-or-square","Kickoff with Boomer and Valenti":"feed:boomer-valenti"};
 const defaultIds=Object.values(defaults);
 const candidates=catalog.map(([id,name,mark,detail,sports,platforms,url,note])=>({id,name,mark,detail,sports,platforms,url,note,active:false}));
 const hosts=[["person:matt-perrault","Matt Perrault","MP","The Daily Juice",["NFL","NCAAF","NBA","NCAAB","NHL","MLB"]],["person:simon-hunter","Simon Hunter","SH","Sharp or Square",["NFL"]],["person:chad-millman","Chad Millman","CM","Sharp or Square",["NFL"]],["person:boomer-esiason","Boomer Esiason","BE","Kickoff with Boomer and Valenti",["NFL"]],["person:mike-valenti","Mike Valenti","MV","Kickoff with Boomer and Valenti",["NFL"]]].map(([id,name,mark,feed,sports])=>({id,name,mark,feed,detail:feed,sports,platforms:["Podcast"],active:true,kind:"person"}));
 const people=[...hosts,...candidates.map(s=>({...s,kind:"person"}))];
 function personId(row){
  if(typeof row.handicapperId==="string"&&people.some(p=>p.id===row.handicapperId))return row.handicapperId;
  if(typeof row.handicapper!=="string")return null;
  const match=hosts.find(p=>p.feed===row.source&&p.name===row.handicapper);
  return match?.id||null;
 }
 const unique=a=>[...new Set(a.filter(x=>typeof x==="string"&&x.length>0&&x.length<200))];
 function read(storage){try{const raw=storage.getItem(KEY);if(raw===null)return {version:1,followed:[...defaultIds]};const v=JSON.parse(raw);if(v?.version===1&&Array.isArray(v.followed))return {version:1,followed:unique(v.followed)};}catch{}return {version:1,followed:[...defaultIds]}}
 function write(storage,prefs){try{storage.setItem(KEY,JSON.stringify({version:1,followed:unique(prefs.followed)}));return true}catch{return false}}
 function toggle(prefs,id){return {version:1,followed:prefs.followed.includes(id)?prefs.followed.filter(x=>x!==id):unique([...prefs.followed,id])}}
 function list(data){return [...(data.sources||[]).map(s=>({id:defaults[s.name]||"feed:"+s.name,name:s.name,mark:({"The Daily Juice":"DJ","Sharp or Square":"S/S","Kickoff with Boomer and Valenti":"BV"})[s.name]||s.name.split(/\s+/).slice(0,2).map(v=>v[0]).join(""),detail:"Existing podcast",sports:s.sport==="Multi-sport"?[...sports]:[s.sport].filter(Boolean),platforms:["Podcast"],url:s.url,note:s.note,sourceStatus:s.status,active:true})),...hosts.filter(h=>(data.sources||[]).some(s=>s.name===h.feed)).map(h=>({...h,url:(data.sources||[]).find(s=>s.name===h.feed)?.url,note:"Individual attribution only where explicitly recorded."})),...candidates.map(s=>({...s,kind:"person"}))]}
 function filter(rows,prefs,{view="all",sport="all",platform="all",query=""}={}){const q=query.trim().toLowerCase();return rows.filter(s=>(view==="all"||(view==="following"?prefs.followed.includes(s.id):!prefs.followed.includes(s.id)))&&(sport==="all"||s.sports.includes(sport))&&(platform==="all"||s.platforms.includes(platform))&&(!q||[s.name,s.detail,...s.sports,...s.platforms].join(" ").toLowerCase().includes(q)))}
 const scope=function sourceScope(data,prefs,mode="following"){
 const known=new Map((data.sources||[]).map(s=>[s.name,({"The Daily Juice":"feed:daily-juice","Sharp or Square":"feed:sharp-or-square","Kickoff with Boomer and Valenti":"feed:boomer-valenti"})[s.name]||"feed:"+s.name]));
 const ids=new Set(prefs.followed);
 const includes=row=>mode==="all"||ids.has(known.get(row.source)||"feed:"+row.source)||ids.has(personId(row));
 const history=(data.history||[]).filter(includes);
 const sources=(data.sources||[]).filter(s=>mode==="all"||ids.has(known.get(s.name))||history.some(x=>x.source===s.name));
 return {includes,history,sources};
};
 return {KEY,defaultIds,read,write,toggle,list,filter,scope,personId};
})([["person:rob-donaldson","Rob Donaldson","RD","Rob’s Best Bets",["NCAAB","NCAAF","MLB","NFL"],["YouTube","X"],"https://www.youtube.com/RobDonaldson","Commercial affiliations; personal selection history unverified."],["person:drew-dinsick","Drew Dinsick","DD","Deep Dive",["NFL","NBA"],["Podcast","X"],"https://podcasts.apple.com/us/podcast/deep-dive-gambling-podcast/id1270364139","Feed and personal selections require validation."],["person:andy-molitor","Andy Molitor","AM","Deep Dive",["NFL"],["Podcast","Newsletter","X"],"https://deepdivenews.beehiiv.com/","Newsletter and feed require validation."],["person:colby-dant","Colby Dant","CD","The College Experience",["NCAAF","NCAAB"],["Podcast","YouTube","X"],"https://podcasts.apple.com/us/podcast/the-college-experience-basketball/id1567990327","Commercial network affiliation; speaker attribution required."],["person:greg-peterson","Greg Peterson","GP","Coast to Coast Hoops / Baseball Betting Show",["NCAAB","MLB"],["Podcast","Website"],"https://vsin.com/hosts/greg-peterson/","Commercial network affiliation; distinguish projections from selections."],["person:alex-christenson","Alex Christenson","AC","NBA Gambling Podcast · Noops",["NBA"],["Podcast","YouTube","X"],"https://www.youtube.com/channel/UCveAnI10-bf5ZbkvURba4Qg","Commercial network affiliation; speaker attribution required."],["person:ryan-gilbert","Ryan Gilbert","RG","Hockey Gambling Podcast",["NHL"],["Podcast","X"],"https://www.sportsgamblingpodcast.com/podcasts/hockey-gambling-podcast/","Commercial network affiliation; speaker attribution required."]]);})(globalThis);
