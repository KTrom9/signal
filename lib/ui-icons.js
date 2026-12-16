// Decorative, local SVG fallbacks. No external images or team identity implied.
(function(root){
 const art={
 NFL:'<ellipse cx="12" cy="12" rx="10" ry="6" transform="rotate(-42 12 12)"/><path d="m8 16 8-8m-7 3 4 4m-1-7 4 4m-9 2 4 4"/>',
 NBA:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3v18M5.5 5.5c8 3 10 10 13 13M18.5 5.5c-8 3-10 10-13 13"/>',
 NHL:'<ellipse cx="12" cy="16" rx="9" ry="3"/><path d="M3 16v3c0 4 18 4 18 0v-3M15 4l-7 8h6"/>',
 MLB:'<circle cx="12" cy="12" r="9"/><path d="M6 5c6 4 6 10 0 14M18 5c-6 4-6 10 0 14M6 9l3-1m-2 5 3 1m5-6 3 1m-4 5 3-1"/>'
 };
 const sport=key=>{const k=String(key||'').toUpperCase(),p=art[k==='NCAAF'?'NFL':k==='NCAAB'?'NBA':k];return p?'<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" class="signal-sport-icon" aria-hidden="true">'+p+'</svg>':''};

 // Curated identity assets: only exact NFL team aliases and named hosts.
 // URLs are presentation-only; never used to infer a team, host, or betting record.
 const normalize=v=>String(v||"").trim().toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
 const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 const teamNames=[
 ["buf","Buffalo Bills","Bills","#16457c"],["chi","Chicago Bears","Bears","#a73f19"],["min","Minnesota Vikings","Vikings","#513a83"],["det","Detroit Lions","Lions","#197cae"],["nyg","New York Giants","Giants","#235395"],["cle","Cleveland Browns","Browns","#a8491a"]
 ];
 const teamMap=new Map();for(const [id,name,alias,color] of teamNames){const item={id,name,color,url:"https://a.espncdn.com/i/teamlogos/nfl/500/"+id+".png"};for(const key of [id,name,alias])teamMap.set(normalize(key),item)}
 const portraitMap=new Map([
 ["chad millman",{url:"https://chadmillman.com/wp-content/uploads/2026/08/sCHlriZaToKJqaozKjnR8a0DN44cxOq14Q.jpg",source:"https://chadmillman.com/bio/"}],
 ["simon hunter",{url:"https://www.hardrock.bet/wp-content/uploads/2025/09/Simon-headshot.png",source:"https://www.hardrock.bet/news/author/simon-hunter/"}],
 ["matt perrault",{url:"https://www.unlv.edu/sites/default/files/styles/450_width/public/media/image/2022-12/mattperrault-6.jpeg?itok=0SW5lcYT",source:"https://www.unlv.edu/people/matt-perrault"}]
 ]);
 const team=(league,name)=>normalize(league)==="nfl"?teamMap.get(normalize(name))||null:null;
 const img=(url)=>'<img class="signal-identity-image" src="'+esc(url)+'" alt="" width="48" height="48" loading="lazy" decoding="async" referrerpolicy="no-referrer">';
 const teamBadge=(league,name)=>{const t=team(league,name);if(!t)return "";return '<span class="signal-team-art" title="'+esc(t.name)+'" aria-hidden="true" style="--team-color:'+t.color+'"><span class="signal-identity-fallback">'+esc(t.id.toUpperCase())+'</span>'+img(t.url)+'</span>'};
 const avatar=(name,mark,cls="source-avatar")=>{const p=portraitMap.get(normalize(name));return '<span class="'+esc(cls)+' signal-portrait" aria-hidden="true"><span class="signal-identity-fallback">'+esc(mark)+'</span>'+(p?img(p.url):"")+'</span>'};
 const book=(name)=>name==="draftkings"?'<span class="signal-book-mark dk" aria-hidden="true">DK</span>':name==="fanduel"?'<span class="signal-book-mark fd" aria-hidden="true">FD</span>':"";
 // Avoid broken-image icons and keep the readable identity fallback.
 if(root.document){const hideBroken=ev=>{const el=ev.target;if(el?.matches?.("img.signal-identity-image"))el.hidden=true};root.document.addEventListener("error",hideBroken,true);root.document.addEventListener("load",ev=>{const el=ev.target;if(el?.matches?.("img.signal-identity-image")&&el.naturalWidth)el.classList.add("loaded")},true)}
 root.SignalUIIcons={sport,team,teamBadge,avatar,book};
})(globalThis);
