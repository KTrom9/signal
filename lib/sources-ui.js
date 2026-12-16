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
 function spark(t){
  if(!t?.n)return '<div class="source-trend source-trend-empty"><small>Last 14 days · Net wins</small><span>No graded selections</span></div>';
  const low=Math.min(-1,...t.values),high=Math.max(1,...t.values),y=n=>35-(n-low)/(high-low)*30,x=i=>3+i*114/14;
  const pts=t.values.map((n,i)=>x(i).toFixed(1)+","+y(n).toFixed(1)).join(" ");
  const color=t.direction==="up"?"#64d997":t.direction==="down"?"#ff777b":"#a4a4a4",delta=(t.net>0?"+":"")+t.net;
  return '<div class="source-trend"><div><small>Last 14 days · Net wins</small><b style="color:'+color+'">'+(t.direction==="up"?"↗ ":t.direction==="down"?"↘ ":"→ ")+delta+'</b><small>'+e(record(t))+' · '+t.n+' graded</small></div><svg viewBox="0 0 120 40" role="img" aria-label="'+e("14-day cumulative net wins: "+delta+", "+t.n+" graded selections")+'" class="source-spark"><path d="M3 '+y(0).toFixed(1)+' H117" stroke="#626262" stroke-dasharray="3 3" fill="none"/><polyline points="'+pts+'" stroke="'+color+'" fill="none" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/><circle cx="117" cy="'+y(t.net).toFixed(1)+'" r="2.5" fill="'+color+'"/></svg></div>';
 }
 root.innerHTML=rows.map(s=>{
 const gate=globalThis.SignalResearchRegistry?.find(x=>x.id===s.id),followed=model.enabled(prefs,s),feedName=s.feed||s.name,obs=feed?.feeds?.find(f=>f.source===feedName),episode=(data.episodes||[]).filter(x=>x.source===feedName).sort((a,b)=>String(b.date).localeCompare(String(a.date)))[0];
 const own=attributed.filter(x=>x.id===s.id),graded=s.kind==="person"?own.filter(x=>x.settled&&/^https:\/\//i.test(x.row.scoreUrl||"")).map(x=>x.row):(data.history||[]).filter(x=>x.source===s.name&&/^https:\/\//i.test(x.scoreUrl||""));
 const m=metrics(graded),archive=s.feed?metrics((data.history||[]).filter(x=>x.source===s.feed)):null;
 const latest=own.map(x=>x.row.date).filter(Boolean).sort().at(-1),feedLatest=obs?.latest?.publishedAt||episode?.date;
 const safeUrl=typeof s.url==="string"&&/^https:\/\//i.test(s.url)?s.url:null;
 return '<article class="source-person"><div class="source-person-head"><span class="source-avatar" aria-hidden="true">'+e(s.mark)+'</span><div class="source-person-title"><strong>'+e(s.name)+'</strong><small>'+e(s.detail)+'</small><small class="gold">'+e(s.sports.join(" · "))+'</small></div><button type="button" class="btn source-follow '+(followed?"is-following":"")+'" data-follow-id="'+e(s.id)+'" aria-pressed="'+followed+'" aria-label="'+(followed?"Unfollow ":"Follow ")+e(s.name)+'"><span aria-hidden="true">'+(followed?"✓":"+")+'</span> '+(followed?"Following":"Follow")+'</button></div><div class="source-person-data"><div><small>Individual record</small><b>'+e(m.n?record(m):"—")+'</b><small>'+e(m.n?m.n+" graded (archive)":"Not established")+'</small></div><div><small>'+e(archive?"Podcast archive":"Latest activity")+'</small><b>'+e(archive?(archive.n?archive.n+" picks":"—"):(latest||"—"))+'</b><small>'+e(archive&&archive.n?record(archive):"")+'</small></div></div>'+spark(globalThis.SignalProfiles.trend14(graded,metrics,day))+'<div class="source-person-meta"><small>'+e(s.platforms.join(" · "))+(latest?' · Last pick '+e(latest):feedLatest?' · Feed '+e(String(feedLatest).slice(0,10)):"")+'</small>'+(!s.active?'<small class="source-inactive">'+(gate?.stage==="hold"?"On hold":"Pending approval")+'</small>':"")+'</div><div class="source-actions">'+(s.kind==="person"?'<button type="button" class="btn profile-open" data-profile-id="'+e(s.id)+'">View profile ↗</button>':"")+(safeUrl?'<a class="source-evidence" href="'+e(safeUrl)+'" target="_blank" rel="noopener noreferrer">Source ↗</a>':"")+'</div></article>';
 }).join("")||'<p class="muted empty">No matching personalities. Change filters or discover a new source.</p>';
 if(focus){const next=[...root.querySelectorAll("[data-follow-id]")].find(b=>b.dataset.followId===focus);if(next)next.focus({preventScroll:true});else $("sourceSearch").focus({preventScroll:true})}
 }
 const redraw=()=>{if(last)render(last.data,last.feed,last.metrics,last.record)};
 $("sourcelist").addEventListener("click",ev=>{const profile=ev.target.closest("[data-profile-id]");if(profile){onProfile(profile.dataset.profileId);return}const button=ev.target.closest("[data-follow-id]");if(!button||!last||!model.cards(last.data).some(s=>s.id===button.dataset.followId))return;const s=model.cards(last.data).find(s=>s.id===button.dataset.followId);prefs=model.setEnabled(prefs,s,!model.enabled(prefs,s));const saved=account?true:model.write(storage,prefs);$("sourcePrefStatus").textContent=saved?(account?"Preferences updated. Syncing to account.":"Preferences saved on this device. All Sources still shows the complete archive."):"Storage unavailable; preferences apply to this session only.";redraw();onPreferenceChange(prefs)});
 document.querySelectorAll("[data-source-view]").forEach(b=>b.addEventListener("click",()=>{view=b.dataset.sourceView;redraw()}));
 $("sourceSearch").addEventListener("input",redraw);["sourceSport","sourcePlatform"].forEach(id=>$(id).addEventListener("change",redraw));
 window.addEventListener("storage",ev=>{if(!account&&(ev.key===model.KEY||ev.key===null)){prefs=model.read(storage);redraw();onPreferenceChange()}});
 return {render,getPreferences:()=>prefs,getGuestPreferences:()=>model.read(storage),setAccountPreferences:value=>{account=!!value;prefs=value||model.read(storage);redraw();onPreferenceChange()}};
});
