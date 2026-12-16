globalThis.mountSignalSources=(function mountSourcesUI(onPreferenceChange=()=>{},onProfile=()=>{}){
 const model=globalThis.SignalSourcePreferences;const $=id=>document.getElementById(id);
 const storage={getItem:k=>window.localStorage.getItem(k),setItem:(k,v)=>window.localStorage.setItem(k,v)};
 let prefs=model.read(storage),view="all",last=null,account=false;
 const e=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 function render(data,feed,metrics,record){last={data,feed,metrics,record};const all=model.cards(data),selected=all.filter(s=>model.enabled(prefs,s)),root=$("sourcelist");
 $("sourceCount").textContent=selected.length+" following · "+all.length+" personalities";
 document.querySelectorAll("[data-source-view]").forEach(b=>{const active=b.dataset.sourceView===view;b.classList.toggle("active",active);b.setAttribute("aria-pressed",String(active))});
 const focus=document.activeElement?.dataset?.followId;
 const rows=model.filter(all,prefs,{view,sport:$("sourceSport").value,platform:$("sourcePlatform").value,query:$("sourceSearch").value});
 const attributed=globalThis.SignalProfiles.collect(data),today=new Intl.DateTimeFormat("en-CA",{timeZone:"America/Detroit",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date());const part=k=>today.find(x=>x.type===k).value,day=part("year")+"-"+part("month")+"-"+part("day");
 function spark(t,scope){
  if(!t?.n)return '<div class="source-compact-trend"><div><small>14D</small><b>—</b></div><span class="source-no-trend">No results</span></div>';
  const low=Math.min(-1,...t.values),high=Math.max(1,...t.values),y=n=>35-(n-low)/(high-low)*30,x=i=>3+i*114/14;
  const pts=t.values.map((n,i)=>x(i).toFixed(1)+","+y(n).toFixed(1)).join(" ");
  const color=t.direction==="up"?"#39D98A":t.direction==="down"?"#F87171":"#a4a4a4",delta=(t.net>0?"+":"")+t.net,label=scope==="show"?"14D · Show":"14D · Personal";
  return '<div class="source-compact-trend"><div><small>'+label+'</small><b style="color:'+color+'">'+(t.direction==="up"?"↗ ":t.direction==="down"?"↘ ":"→ ")+delta+'</b><span class="source-trend-record">'+e(record(t))+'</span></div><svg viewBox="0 0 120 40" role="img" aria-label="'+e(label+", cumulative net wins "+delta+", "+t.n+" graded selections")+'" class="source-spark"><path d="M3 '+y(0).toFixed(1)+' H117" stroke="#626262" stroke-dasharray="3 3" fill="none"/><polyline points="'+pts+'" stroke="'+color+'" fill="none" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/><circle cx="117" cy="'+y(t.net).toFixed(1)+'" r="2.5" fill="'+color+'"/></svg></div>';
 }
 root.innerHTML=rows.map(s=>{
 const gate=globalThis.SignalResearchRegistry?.find(x=>x.id===s.id),followed=model.enabled(prefs,s);
 const own=attributed.filter(x=>x.id===s.id),graded=s.kind==="person"?own.filter(x=>x.settled&&/^https:\/\//i.test(x.row.scoreUrl||"")).map(x=>x.row):(data.history||[]).filter(x=>x.source===s.name&&/^https:\/\//i.test(x.scoreUrl||""));
 const archiveRows=s.feed?(data.history||[]).filter(x=>x.source===s.feed&&/^https:\/\//i.test(x.scoreUrl||"")):[],m=metrics(graded);
 const {trend,scope}=globalThis.SignalProfiles.cardTrend(s,graded,archiveRows,metrics,day);const formatU=n=>(n>0?"+":"")+n.toFixed(2)+"u",tone=n=>n>0?"green":n<0?"red":"muted";const summary=m.n?'<div class="source-reference-metrics"><div><strong class="'+tone(m.u)+'">'+formatU(m.u)+'</strong><small>Sim. net P/L</small></div><div><strong>'+(m.w+m.l?m.rate.toFixed(1)+"%":"—")+'</strong><small>Win rate</small></div><div><strong>'+e(record(m))+'</strong><small>'+m.n+' graded</small></div></div>':'<small class="source-no-trend">No graded results</small>';
 return '<article class="source-person source-person-compact"><div class="source-person-head">'+(globalThis.SignalUIIcons?.avatar(s.name,s.mark)||'<span class="source-avatar" aria-hidden="true">'+e(s.mark)+'</span>')+'<div class="source-person-title"><strong>'+e(s.name)+'</strong><small>'+e(s.detail)+'</small><small class="gold">'+s.sports.map(sport=>'<span class="signal-source-sport">'+(globalThis.SignalUIIcons?.sport(sport)||"")+e(sport)+'</span>').join(" ")+'</small></div><button type="button" class="btn source-follow '+(followed?"is-following":"")+'" data-follow-id="'+e(s.id)+'" aria-pressed="'+followed+'" aria-label="'+(followed?"Unfollow ":"Follow ")+e(s.name)+'"><span aria-hidden="true">'+(followed?"✓":"+")+'</span> '+(followed?"Following":"Follow")+'</button></div>'+summary+(trend?.n?'<div class="source-compact-body source-reference-trend">'+spark(trend,scope)+'</div>':"")+'<div class="source-actions">'+(s.kind==="person"?'<button type="button" class="btn profile-open" data-profile-id="'+e(s.id)+'">View profile ↗</button>':"")+(s.url&&/^https:\/\//i.test(s.url)?'<a class="source-evidence" href="'+e(s.url)+'" target="_blank" rel="noopener noreferrer">Source ↗</a>':"")+(!s.active?'<small class="source-inactive">'+(gate?.stage==="hold"?"On hold":"Pending approval")+'</small>':"")+'</div></article>';
 }).join("")||'<p class="muted empty">No matching personalities.</p>';
 if(focus){const next=[...root.querySelectorAll("[data-follow-id]")].find(b=>b.dataset.followId===focus);if(next)next.focus({preventScroll:true});else $("sourceSearch").focus({preventScroll:true})}
 }
 const redraw=()=>{if(last)render(last.data,last.feed,last.metrics,last.record)};
 $("sourcelist").addEventListener("click",ev=>{const profile=ev.target.closest("[data-profile-id]");if(profile){onProfile(profile.dataset.profileId);return}const button=ev.target.closest("[data-follow-id]");if(!button||!last||!model.cards(last.data).some(s=>s.id===button.dataset.followId))return;const s=model.cards(last.data).find(s=>s.id===button.dataset.followId);prefs=model.setEnabled(prefs,s,!model.enabled(prefs,s));const saved=account?true:model.write(storage,prefs);$("sourcePrefStatus").textContent=saved?(account?"Preferences updated. Syncing to account.":"Preferences saved on this device. All Sources still shows the complete archive."):"Storage unavailable; preferences apply to this session only.";redraw();onPreferenceChange(prefs)});
 document.querySelectorAll("[data-source-view]").forEach(b=>b.addEventListener("click",()=>{view=b.dataset.sourceView;redraw()}));
 $("sourceSearch").addEventListener("input",redraw);["sourceSport","sourcePlatform"].forEach(id=>$(id).addEventListener("change",redraw));
 window.addEventListener("storage",ev=>{if(!account&&(ev.key===model.KEY||ev.key===null)){prefs=model.read(storage);redraw();onPreferenceChange()}});
 return {render,getPreferences:()=>prefs,getGuestPreferences:()=>model.read(storage),setAccountPreferences:value=>{account=!!value;prefs=value||model.read(storage);redraw();onPreferenceChange()}};
});
