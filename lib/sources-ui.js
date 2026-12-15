globalThis.mountSignalSources=(function mountSourcesUI(onPreferenceChange=()=>{},onProfile=()=>{}){
 const model=globalThis.SignalSourcePreferences;const $=id=>document.getElementById(id);
 const storage={getItem:k=>window.localStorage.getItem(k),setItem:(k,v)=>window.localStorage.setItem(k,v)};
 let prefs=model.read(storage),view="all",last=null;
 const e=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 function render(data,feed,metrics,record){last={data,feed,metrics,record};const all=model.list(data),selected=all.filter(s=>prefs.followed.includes(s.id)),root=$("sourcelist");
 $("sourceCount").textContent=selected.length+" following · "+all.length+" sources";
 document.querySelectorAll("[data-source-view]").forEach(b=>{const active=b.dataset.sourceView===view;b.classList.toggle("active",active);b.setAttribute("aria-pressed",String(active))});
 const focus=document.activeElement?.dataset?.followId;
 const rows=model.filter(all,prefs,{view,sport:$("sourceSport").value,platform:$("sourcePlatform").value,query:$("sourceSearch").value});
 root.innerHTML=rows.map(s=>{
 const gate=globalThis.SignalResearchRegistry?.find(x=>x.id===s.id),followed=prefs.followed.includes(s.id),feedName=s.feed||s.name,obs=feed?.feeds?.find(f=>f.source===feedName),episode=(data.episodes||[]).filter(x=>x.source===feedName).sort((a,b)=>String(b.date).localeCompare(String(a.date)))[0],research=data.feedResearch?.[feedName];
 const m=s.kind==='person'?metrics(globalThis.SignalProfiles.collect(data).filter(x=>x.id===s.id&&x.settled&&x.row.scoreUrl).map(x=>x.row)):s.active?metrics((data.history||[]).filter(x=>x.source===s.name)):null;
 const latest=s.kind==='person'?(globalThis.SignalProfiles.collect(data).filter(x=>x.id===s.id).map(x=>x.row.date).filter(Boolean).sort().at(-1)||'No attributed activity'):s.active?(obs?.latest?.publishedAt?new Date(obs.latest.publishedAt).toLocaleString("en-US",{timeZone:"America/Detroit",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"})+" ET":episode?.date||"Not recorded"):"Not monitored";
 const safeUrl=typeof s.url==="string"&&/^https:\/\//i.test(s.url)?s.url:null;
 return '<article class="source-person"><div class="source-person-head"><span class="source-avatar" aria-hidden="true">'+e(s.mark)+'</span><div class="source-person-title"><strong>'+e(s.name)+'</strong><small>'+e(s.detail)+'</small><small class="gold">'+e(s.sports.join(" · "))+'</small></div><button type="button" class="btn source-follow '+(followed?"is-following":"")+'" data-follow-id="'+e(s.id)+'" aria-pressed="'+followed+'" aria-label="'+(followed?"Unfollow ":"Follow ")+e(s.name)+'">'+(followed?"Following":"+ Follow")+'</button></div><div class="source-person-meta"><small>'+e(s.platforms.join(" · "))+'</small><span class="pill">'+e(s.active?(s.kind==="person"?"Existing personality":"Existing integration"):(gate?.stage==="hold"?"On hold · qualification concern":"Validation · inactive"))+'</span></div><div class="source-person-data"><div><small>Latest activity</small><b>'+e(latest)+'</b></div><div><small>Historical record</small><b>'+e(m?.n?record(m)+" · "+m.n+" graded (archive)":"Not rated")+'</b></div></div><small>'+e(s.active?(research?.status||episode?.status||"Research status not recorded"):(gate?.reason||"Research not enabled; source validation pending."))+'</small>'+(s.note?'<p class="source-detail">'+e(s.note)+'</p>':'')+(s.kind==="person"?'<button type="button" class="btn profile-open" data-profile-id="'+e(s.id)+'">View profile ↗</button>':"")+(safeUrl?'<a class="source-evidence" href="'+e(safeUrl)+'" target="_blank" rel="noopener noreferrer">Source page ↗</a>':'')+'</article>';
 }).join("")||'<p class="muted empty">No matching sources. Change filters or discover a new source.</p>';
 if(focus){const next=[...root.querySelectorAll("[data-follow-id]")].find(b=>b.dataset.followId===focus);if(next)next.focus({preventScroll:true});else $("sourceSearch").focus({preventScroll:true})}
 }
 const redraw=()=>{if(last)render(last.data,last.feed,last.metrics,last.record)};
 $("sourcelist").addEventListener("click",ev=>{const profile=ev.target.closest("[data-profile-id]");if(profile){onProfile(profile.dataset.profileId);return}const button=ev.target.closest("[data-follow-id]");if(!button||!last||!model.list(last.data).some(s=>s.id===button.dataset.followId))return;prefs=model.toggle(prefs,button.dataset.followId);const saved=model.write(storage,prefs);$("sourcePrefStatus").textContent=saved?"Preferences saved on this device.":"Storage unavailable; preferences apply to this session only.";redraw();onPreferenceChange(prefs)});
 document.querySelectorAll("[data-source-view]").forEach(b=>b.addEventListener("click",()=>{view=b.dataset.sourceView;redraw()}));
 $("sourceSearch").addEventListener("input",redraw);["sourceSport","sourcePlatform"].forEach(id=>$(id).addEventListener("change",redraw));
 window.addEventListener("storage",ev=>{if(ev.key===model.KEY||ev.key===null){prefs=model.read(storage);redraw();onPreferenceChange(prefs)}});
 return {render,getPreferences:()=>prefs};
});
