// Account UI: authenticated preferences and bookmarks are server-owned; guest filters remain local.
globalThis.mountSignalAccount=function(sourceUI,{getData,redraw,navigate,grade,metrics,resultDate,getQuotes}){
 const $=id=>document.getElementById(id),button=$('signalAccountButton'),header=$('signalHeaderAccount'),status=$('signalAccountStatus'),root=$('mySignalContent');
 let user=null,profile=null,saved=new Set(),enabled=false,loaded=false,queued=Promise.resolve(),version=0,busy=new Set();
 const get=async(action,body)=>{const r=await fetch('/api/account?action='+action,{method:body===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});if(!r.ok)throw Error('Account request failed');return r.json()};
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
 const action=(text,fn)=>{const b=el('button',text,'btn');b.type='button';b.onclick=fn;return b};
 const say=text=>{status.textContent=text;$('mySignalStatus').textContent=text};
 const login=()=>location.assign('/api/account?action=login');
 function render(){
  header.textContent=user?'My Signal':'Sign in';header.disabled=!loaded||(!user&&!enabled);button.textContent=user?'Sign out':'Continue with Google';button.hidden=!user&&!enabled;$('mySignalLogout').hidden=!user;
  root.replaceChildren();
  const hero=el("div",undefined,"signal-account-hero"),mark=el("img",undefined,"signal-account-mark");mark.src="/signal.svg?v=2";mark.alt="";mark.width=52;mark.height=52;
  const info=el("div",undefined,"signal-account-identity");info.append(el("h2",user?(profile?.name||"Signal member"):"Make Signal yours"),el("small",user?(profile?.email||"Signal account"):"Sync saved signals across devices"));
  if(user)info.append(el("small",profile?.role==="admin"?"Administrator":"Member","signal-account-role"));hero.append(mark,info);root.append(hero);
  if(!user){if(enabled)root.append(action("Continue with Google",login));return}
  const data=getData(),pendingById=new Map((data.pendingPicks||[]).map(x=>[x.id,x])),settledById=new Map((data.history||[]).map(x=>[x.id,x]));
  const savedRows=[...saved].map(id=>({id,x:settledById.get(id)||pendingById.get(id),settled:settledById.has(id)}));
  const settled=savedRows.filter(v=>v.settled&&v.x).map(v=>v.x),m=metrics(settled),unknown=savedRows.filter(v=>!v.x).length;
  const strip=el("div",undefined,"signal-key-metrics signal-account-metrics");
  for(const [label,value] of [["Saved",String(saved.size)],["Pending",String(savedRows.filter(v=>v.x&&!v.settled).length)],["Settled",String(settled.length)]]){const cell=el("div");cell.append(el("small",label),el("strong",value));strip.append(cell)}root.append(strip);
  if(m.n){const detail=el("div",undefined,"signal-key-metrics signal-account-metrics");const fmt=n=>(n>0?"+":"")+n.toFixed(2)+"u";for(const [label,value,cls] of [["Saved record",m.w+"–"+m.l+(m.p?"–"+m.p:""),""],["Saved win rate",m.w+m.l?m.rate.toFixed(1)+"%":"—",""],["Sim. net",fmt(m.u),m.u>0?"green":m.u<0?"red":"muted"]]){const cell=el("div");cell.append(el("small",label),el("strong",value,cls));detail.append(cell)}root.append(detail)}
  if(data.dataSource!=="supabase")root.append(el("small","Last available snapshot · result data may be stale","signal-account-note"));
  if(unknown)root.append(el("small",unknown+" saved "+(unknown===1?"signal is":"signals are")+" not in the current snapshot.","signal-account-note"));
  const controls=el("div",undefined,"signal-account-actions");controls.append(action("Manage sources",()=>navigate("sources")),action("View results",()=>navigate("history")));root.append(controls);
  const heading=el("div",undefined,"signal-account-section");heading.append(el("h2","Saved signals"),el("small",String(saved.size)));root.append(heading);
  if(!savedRows.length){const empty=el("div",undefined,"signal-saved-empty");empty.append(el("p","No saved signals yet."),action("Explore today's board",()=>navigate("today")));root.append(empty);return}
  savedRows.sort((a,b)=>String(resultDate(b.x||{})||b.x?.date||"").localeCompare(String(resultDate(a.x||{})||a.x?.date||"")));
  for(const {id,x,settled} of savedRows){
   const card=el("article",undefined,"signal-saved-card"),header=el("div",undefined,"signal-saved-head"),art=el("span",undefined,"signal-saved-art");art.innerHTML=globalThis.SignalUIIcons?.teamBadge(x?.sport,x?.team)||globalThis.SignalUIIcons?.sport(x?.sport)||"";art.setAttribute("aria-hidden","true");
   const text=el("div",undefined,"signal-saved-title");const selection=x?.selection||(x?.team?[x.team,x.line].filter(v=>v!=null).join(" "):"Saved signal");const sourceLine=el("small",undefined,"signal-saved-source");if(x?.source){const logo=el("span");logo.innerHTML=globalThis.SignalUIIcons?.sourceBadge(x.source,"signal-inline-avatar")||"";sourceLine.append(logo,el("span",[x.source,x.handicapper].filter(Boolean).join(" · ")))}else sourceLine.textContent="Not in the current snapshot";text.append(sourceLine,el("strong",selection));header.append(art,text);
   const outcome=x?(settled?grade(x):"Pending"):"Unavailable";header.append(el("span",outcome,"signal-saved-status "+outcome.toLowerCase()));card.append(header);
   if(x){card.append(el("small",[x.sport,x.market,x.gameDate||x.date].filter(Boolean).join(" · "),"signal-saved-meta"));
    const metricsLine=el("div",undefined,"signal-saved-metrics"),stake=x.reportedUnits??x.units,price=x.quotedPrice??x.reportedOdds;
    for(const [label,value] of [["Reported stake",Number.isFinite(stake)&&stake>0?stake+"u":null],["Reported odds",Number.isFinite(price)&&Math.abs(price)>=100?(price>0?"+":"")+price:null],["Score",settled&&Number.isFinite(x.score)&&Number.isFinite(x.opponentScore)?x.score+"–"+x.opponentScore:null]])if(value!==null){const cell=el("div");cell.append(el("small",label),el("strong",value));metricsLine.append(cell)}
    if(metricsLine.children.length)card.append(metricsLine);
    if(!settled&&getQuotes){const prices=getQuotes(x);if(prices.length){const quoteRow=el("div",undefined,"signal-saved-quotes");for(const q of prices){const quote=el("span",undefined,"signal-saved-quote");const badge=el("span");badge.innerHTML=globalThis.SignalUIIcons?.book(q.bookmaker)||"";quote.append(badge,el("b",(q.line==null?"":(q.line>0?"+":"")+q.line+" · ")+(q.price>0?"+":"")+q.price));quoteRow.append(quote)}card.append(quoteRow);card.append(el("small","Current delayed odds","signal-saved-meta"))}}
   }
   const foot=el("div",undefined,"signal-saved-footer");if(x?.sourceUrl&&/^https:\/\//i.test(x.sourceUrl)){const link=el("a","Evidence ↗");link.href=x.sourceUrl;link.target="_blank";link.rel="noopener noreferrer";foot.append(link)}foot.append(action("Remove",()=>toggle(id)));card.append(foot);root.append(card)
  }
 }
 async function init(){try{const s=await get('session');enabled=s.googleEnabled===true;if(s.signedIn){user=s.userId;profile=s.profile;saved=new Set(s.saved||[]);const prefs=s.preferences||sourceUI.getGuestPreferences();sourceUI.setAccountPreferences(prefs);say('Preferences synchronized to your account.');if(!s.preferences)save(prefs)}else{sourceUI.setAccountPreferences(null);say(enabled?'Sign in to sync your preferences across devices.':'Google sign-in setup pending.')} }catch{say('Account temporarily unavailable. Device preferences still work.')}finally{loaded=true;render();redraw()}}
 function save(prefs){if(!user)return;const id=user,n=++version;queued=queued.catch(()=>{}).then(async()=>{if(user!==id||n!==version)return;try{await get('preferences',prefs);if(user===id&&n===version)say('Preferences synced to your account.')}catch{if(user===id)say('Could not sync preferences. Try again.')}});render()}
 async function toggle(id){if(!user){if(enabled)login();else say('Sign in is temporarily unavailable.');return}if(busy.has(id))return;busy.add(id);const owner=user,want=!saved.has(id);try{const r=await get('saved',{id,saved:want});if(user!==owner)return;if(r.saved)saved.add(id);else saved.delete(id);say(r.saved?'Signal saved.':'Signal removed.')}catch{say('Could not update saved signal. Please try again.')}finally{busy.delete(id);render();redraw()}}
 async function logout(){if(!user){if(enabled)login();return}button.disabled=true;try{await queued;await get('logout',{});user=null;profile=null;saved.clear();version++;sourceUI.setAccountPreferences(null);say('Signed out. Device preferences restored.')}catch{say('Sign-out unavailable. Try again.')}finally{button.disabled=false;render();redraw()}}
 button.onclick=logout;header.onclick=()=>user?navigate('mysignal'):login();$('mySignalLogout').onclick=logout;
 document.addEventListener('click',ev=>{const b=ev.target.closest('[data-save-signal]');if(b)toggle(b.dataset.saveSignal)});
 window.addEventListener('focus',()=>{if(user&&!busy.size)queued.then(async()=>{const owner=user,n=version;try{const s=await get('session');if(user!==owner||version!==n)return;if(s.signedIn&&s.userId===owner){profile=s.profile;saved=new Set(s.saved||[]);if(s.preferences)sourceUI.setAccountPreferences(s.preferences)}else{user=null;profile=null;saved.clear();sourceUI.setAccountPreferences(null)}render();redraw()}catch{}})});
 init();return {save,render,isSaved:id=>saved.has(id),canSave:()=>!!user||enabled};
};
