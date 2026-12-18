// Decorative, local SVG fallbacks. No external images or team identity implied.
(function(root){
 const art={
 NFL:'<ellipse cx="12" cy="12" rx="10" ry="6" transform="rotate(-42 12 12)"/><path d="m8 16 8-8m-7 3 4 4m-1-7 4 4m-9 2 4 4"/>',
 NBA:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3v18M5.5 5.5c8 3 10 10 13 13M18.5 5.5c-8 3-10 10-13 13"/>',
 NHL:'<ellipse cx="12" cy="16" rx="9" ry="3"/><path d="M3 16v3c0 4 18 4 18 0v-3M15 4l-7 8h6"/>',
 MLB:'<circle cx="12" cy="12" r="9"/><path d="M6 5c6 4 6 10 0 14M18 5c-6 4-6 10 0 14M6 9l3-1m-2 5 3 1m5-6 3 1m-4 5 3-1"/>'
 };
 const sport=key=>{const k=String(key||'').toUpperCase(),p=art[k==='NCAAF'?'NFL':k==='NCAAB'?'NBA':k];return p?'<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" class="signal-sport-icon" aria-hidden="true">'+p+'</svg>':''};

 // URLs are display-only; no identity or outcome inference. 
 const normalize=v=>String(v||"").trim().toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
 const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 // League-scoped exact aliases. Never infer identity from a substring or an ambiguous
 // city across sports. URLs use the existing ESPN CDN pattern; initials remain visible
 // until an image actually loads. College aliases are limited to known schools.
 const leagues={
 nfl:[
 ['ari','Arizona Cardinals','Cardinals','ARZ'],['atl','Atlanta Falcons','Falcons'],['bal','Baltimore Ravens','Ravens'],['buf','Buffalo Bills','Bills'],['car','Carolina Panthers','Panthers'],['chi','Chicago Bears','Bears'],['cin','Cincinnati Bengals','Bengals'],['cle','Cleveland Browns','Browns'],['dal','Dallas Cowboys','Cowboys'],['den','Denver Broncos','Broncos'],['det','Detroit Lions','Lions'],['gb','Green Bay Packers','Packers','GBP'],['hou','Houston Texans','Texans'],['ind','Indianapolis Colts','Colts'],['jax','Jacksonville Jaguars','Jaguars','JAC'],['kc','Kansas City Chiefs','Chiefs','KCC'],['lv','Las Vegas Raiders','Raiders','LVR'],['lac','Los Angeles Chargers','Chargers','LAC'],['lar','Los Angeles Rams','Rams'],['mia','Miami Dolphins','Dolphins'],['min','Minnesota Vikings','Vikings'],['ne','New England Patriots','Patriots','NEP'],['no','New Orleans Saints','Saints','NOS'],['nyg','New York Giants','Giants'],['nyj','New York Jets','Jets'],['phi','Philadelphia Eagles','Eagles'],['pit','Pittsburgh Steelers','Steelers'],['sea','Seattle Seahawks','Seahawks'],['sf','San Francisco 49ers','49ers','SFO'],['tb','Tampa Bay Buccaneers','Buccaneers','Bucs','TBB'],['ten','Tennessee Titans','Titans'],['wsh','Washington Commanders','Commanders','WAS']
 ],
 nba:[
 ['atl','Atlanta Hawks','Hawks'],['bos','Boston Celtics','Celtics'],['bkn','Brooklyn Nets','Nets','BRK'],['cha','Charlotte Hornets','Hornets'],['chi','Chicago Bulls','Bulls'],['cle','Cleveland Cavaliers','Cavaliers','Cavs'],['dal','Dallas Mavericks','Mavericks','Mavs'],['den','Denver Nuggets','Nuggets'],['det','Detroit Pistons','Pistons'],['gs','Golden State Warriors','Warriors','GSW'],['hou','Houston Rockets','Rockets'],['ind','Indiana Pacers','Pacers'],['lac','Los Angeles Clippers','LA Clippers','Clippers'],['lal','Los Angeles Lakers','LA Lakers','Lakers'],['mem','Memphis Grizzlies','Grizzlies'],['mia','Miami Heat','Heat'],['mil','Milwaukee Bucks','Bucks'],['min','Minnesota Timberwolves','Timberwolves','Wolves'],['no','New Orleans Pelicans','Pelicans','NOP'],['ny','New York Knicks','Knicks','NYK'],['okc','Oklahoma City Thunder','Thunder'],['orl','Orlando Magic','Magic'],['phi','Philadelphia 76ers','76ers','Sixers'],['phx','Phoenix Suns','Suns','PHO'],['por','Portland Trail Blazers','Trail Blazers','Blazers'],['sac','Sacramento Kings','Kings'],['sa','San Antonio Spurs','Spurs','SAS'],['tor','Toronto Raptors','Raptors'],['utah','Utah Jazz','Jazz','UTA'],['wsh','Washington Wizards','Wizards','WAS']
 ],
 nhl:[
 ['ana','Anaheim Ducks','Ducks'],['bos','Boston Bruins','Bruins'],['buf','Buffalo Sabres','Sabres'],['cgy','Calgary Flames','Flames'],['car','Carolina Hurricanes','Hurricanes'],['chi','Chicago Blackhawks','Blackhawks'],['col','Colorado Avalanche','Avalanche','Avs'],['cbj','Columbus Blue Jackets','Blue Jackets'],['dal','Dallas Stars','Stars'],['det','Detroit Red Wings','Red Wings'],['edm','Edmonton Oilers','Oilers'],['fla','Florida Panthers','Panthers'],['la','Los Angeles Kings','LA Kings','Kings','LAK'],['min','Minnesota Wild','Wild'],['mtl','Montreal Canadiens','Canadiens','Habs'],['nsh','Nashville Predators','Predators'],['nj','New Jersey Devils','Devils','NJD'],['nyi','New York Islanders','Islanders'],['nyr','New York Rangers','Rangers'],['ott','Ottawa Senators','Senators'],['phi','Philadelphia Flyers','Flyers'],['pit','Pittsburgh Penguins','Penguins'],['sj','San Jose Sharks','Sharks','SJS'],['sea','Seattle Kraken','Kraken'],['stl','St. Louis Blues','Blues'],['tb','Tampa Bay Lightning','Lightning','TBL'],['tor','Toronto Maple Leafs','Maple Leafs','Leafs'],['uta','Utah Mammoth','Mammoth'],['van','Vancouver Canucks','Canucks'],['vgk','Vegas Golden Knights','Golden Knights','Vegas'],['wsh','Washington Capitals','Capitals','WSH'],['wpg','Winnipeg Jets','Jets']
 ],
 mlb:[
 ['ari','Arizona Diamondbacks','Diamondbacks','D-backs'],['atl','Atlanta Braves','Braves'],['bal','Baltimore Orioles','Orioles'],['bos','Boston Red Sox','Red Sox'],['chc','Chicago Cubs','Cubs'],['chw','Chicago White Sox','White Sox','CWS'],['cin','Cincinnati Reds','Reds'],['cle','Cleveland Guardians','Guardians'],['col','Colorado Rockies','Rockies'],['det','Detroit Tigers','Tigers'],['hou','Houston Astros','Astros'],['kc','Kansas City Royals','Royals','KCR'],['laa','Los Angeles Angels','Angels'],['lad','Los Angeles Dodgers','Dodgers'],['mia','Miami Marlins','Marlins'],['mil','Milwaukee Brewers','Brewers'],['min','Minnesota Twins','Twins'],['nym','New York Mets','Mets'],['nyy','New York Yankees','Yankees'],['ath','Athletics','Oakland Athletics','OAK'],['phi','Philadelphia Phillies','Phillies'],['pit','Pittsburgh Pirates','Pirates'],['sd','San Diego Padres','Padres','SDP'],['sf','San Francisco Giants','Giants','SFG'],['sea','Seattle Mariners','Mariners'],['stl','St. Louis Cardinals','Cardinals'],['tb','Tampa Bay Rays','Rays','TBR'],['tex','Texas Rangers','Rangers'],['tor','Toronto Blue Jays','Blue Jays'],['wsh','Washington Nationals','Nationals','WSN','WAS']
 ],
 ncaa:[
 ['333','Alabama Crimson Tide','Alabama'],['252','BYU Cougars','BYU'],['156','Creighton Bluejays','Creighton'],['248','Houston Cougars','Houston'],['2294','Iowa Hawkeyes','Iowa'],['66','Iowa State Cyclones','Iowa State'],['2305','Kansas Jayhawks','Kansas'],['96','Kentucky Wildcats','Kentucky'],['97','Louisville Cardinals','Louisville'],['152','NC State Wolfpack','NC State'],['158','Nebraska Cornhuskers','Nebraska'],['153','North Carolina Tar Heels','North Carolina','UNC'],['2460','Northern Iowa Panthers','Northern Iowa'],['221','Pittsburgh Panthers','Pittsburgh','Pitt'],['163','Princeton Tigers','Princeton'],['2509','Purdue Boilermakers','Purdue'],['2633','Tennessee Volunteers','Tennessee'],['328','Utah State Aggies','Utah State'],['261','Vermont Catamounts','Vermont'],['277','West Virginia Mountaineers','West Virginia'],['349','Army Black Knights','Army'],['2050','Ball State Cardinals','Ball State'],['2084','Buffalo Bulls','Buffalo'],['356','Illinois Fighting Illini','Illinois'],['113','Massachusetts Minutemen','Massachusetts','UMass'],['2390','Miami Hurricanes','Miami (FL)'],['2426','Navy Midshipmen','Navy'],['167','New Mexico Lobos','New Mexico'],['2449','North Dakota State Bison','North Dakota State','NDSU'],['249','North Texas Mean Green','North Texas'],['77','Northwestern Wildcats','Northwestern'],['2483','Oregon Ducks','Oregon'],['2567','SMU Mustangs','SMU'],['26','UCLA Bruins','UCLA'],['259','Virginia Tech Hokies','Virginia Tech'],['154','Wake Forest Demon Deacons','Wake Forest'],['130','Michigan Wolverines','Michigan'],['127','Michigan State Spartans','Michigan State'],['194','Ohio State Buckeyes','Ohio State'],['87','Notre Dame Fighting Irish','Notre Dame'],['164','Rutgers Scarlet Knights','Rutgers'],['84','Indiana Hoosiers','Indiana'],['8','Arkansas Razorbacks','Arkansas'],['30','USC Trojans','USC'],['2440','Nevada Wolf Pack','Nevada'],['2439','UNLV Rebels','UNLV'],['228','Clemson Tigers','Clemson'],['2579','South Carolina Gamecocks','South Carolina'],['251','Texas Longhorns','Texas'],['245','Texas A&M Aggies','Texas A&M','Texas AM'],['344','Mississippi State Bulldogs','Mississippi State'],['145','Ole Miss Rebels','Ole Miss'],['2','Auburn Tigers','Auburn'],['258','Virginia Cavaliers','Virginia'],['2628','TCU Horned Frogs','TCU'],['2641','Texas Tech Red Raiders','Texas Tech'],['2005','Air Force Falcons','Air Force'],['254','Utah Utes','Utah'],['264','Washington Huskies','Washington'],['256','James Madison Dukes','James Madison','JMU'],['41','UConn Huskies','UConn','Connecticut Huskies'],['99','LSU Tigers','LSU'],['142','Missouri Tigers','Missouri'],['61','Georgia Bulldogs','Georgia'],['275','Wisconsin Badgers','Wisconsin'],['2247','Georgia State Panthers','Georgia State'],['2226','Florida Atlantic Owls','Florida Atlantic','FAU'],['2132','Cincinnati Bearcats','Cincinnati'],['68','Boise State Broncos','Boise State']
 ]
 };
 const teamMap=new Map(),colors={buf:"#16457c",chi:"#a73f19",min:"#513a83",det:"#197cae",nyg:"#235395",cle:"#a8491a"};
 const bundledAssets=[];
 for(const [league,items] of Object.entries(leagues))for(const [id,name,...aliases] of items){
  const url="https://a.espncdn.com/i/teamlogos/"+league+"/500/"+id+".png",short=league==="ncaa"?name.split(/\s+/).slice(0,2).map(x=>x[0]).join(""):id.toUpperCase();
  bundledAssets.push({league_group:league,provider_team_id:id,canonical_name:name,aliases:[...aliases,...(league==="ncaa"?[]:[id])],short_label:short,display_color:league==="nfl"?colors[id]||"#596674":"#596674",logo_url:url,asset_policy:"reference_only"});
 }
 const keyFor=r=>r.league_group+":"+r.provider_team_id;
 function validAsset(r){
  if(!r||!Object.hasOwn(leagues,r.league_group)||typeof r.provider_team_id!=="string"||!/^[-a-z0-9]{1,20}$/.test(r.provider_team_id)||typeof r.canonical_name!=="string"||!r.canonical_name.trim()||r.canonical_name.length>100||!Array.isArray(r.aliases)||r.aliases.length>30||r.aliases.some(a=>typeof a!=="string"||a.length>100)||typeof r.short_label!=="string"||!/^[-A-Za-z0-9]{1,8}$/.test(r.short_label)||!/^#[0-9a-f]{6}$/i.test(r.display_color||""))return false;
  try{const u=new URL(r.logo_url);if(u.protocol!=="https:"||u.username||u.password)return false;
   if(r.asset_policy==="reference_only")return u.href==="https://a.espncdn.com/i/teamlogos/"+r.league_group+"/500/"+r.provider_team_id+".png";
   return r.asset_policy==="approved_storage"&&u.hostname==="fczibzjmsmiwiuiifigb.supabase.co"&&u.pathname.startsWith("/storage/v1/object/public/team-logos/")&&!u.search&&!u.hash;
  }catch{return false}
 }
 const rebuildTeams=rows=>{
  teamMap.clear();
  for(const r of rows){
   const item={id:r.provider_team_id,name:r.canonical_name,short:r.short_label,color:r.display_color,url:r.logo_url};
   for(const alias of [r.canonical_name,...r.aliases]){const k=r.league_group+":"+normalize(alias);if(!teamMap.has(k))teamMap.set(k,item);else if(teamMap.get(k)?.id!==item.id)teamMap.set(k,null)}
  }
 };
 rebuildTeams(bundledAssets);
 // Database overrides are exact league+provider-team-ID entries. Missing data retains local fallbacks.
 const setTeamAssets=rows=>{if(!Array.isArray(rows)||!rows.length)return false;const valid=rows.filter(validAsset);if(!valid.length)return false;const combined=new Map(bundledAssets.map(r=>[keyFor(r),r]));for(const r of valid)combined.set(keyFor(r),r);rebuildTeams(combined.values());return true};
 const getBundledTeamAssets=()=>bundledAssets.map(r=>({...r,aliases:[...r.aliases]}));
 const portraitMap=new Map([
 ["chad millman",{url:"https://chadmillman.com/wp-content/uploads/2026/08/sCHlriZaToKJqaozKjnR8a0DN44cxOq14Q.jpg",source:"https://chadmillman.com/bio/"}],
 ["simon hunter",{url:"https://www.hardrock.bet/wp-content/uploads/2025/09/Simon-headshot.png",source:"https://www.hardrock.bet/news/author/simon-hunter/"}],
 ["matt perrault",{url:"https://www.unlv.edu/sites/default/files/styles/450_width/public/media/image/2022-12/mattperrault-6.jpeg?itok=0SW5lcYT",source:"https://www.unlv.edu/people/matt-perrault"}]
 ]);
 const team=(league,name)=>{const key=normalize(league),group=key==="ncaaf"||key==="ncaab"?"ncaa":key;return teamMap.get(group+":"+normalize(name))||null};
 const img=(url,fallback)=>'<img class="signal-identity-image" src="'+esc(url)+'"'+(fallback?' data-fallback-src="'+esc(fallback)+'"':"")+' alt="" width="48" height="48" loading="lazy" decoding="async" referrerpolicy="no-referrer">';
 const teamBadge=(league,name)=>{const t=team(league,name);if(!t)return "";return '<span class="signal-team-art" title="'+esc(t.name)+'" aria-hidden="true" style="--team-color:'+t.color+'"><span class="signal-identity-fallback">'+esc(t.short)+'</span>'+img(t.url)+'</span>'};
 const feedArt=new Map();const setFeedArt=feeds=>{feedArt.clear();for(const f of Array.isArray(feeds)?feeds:[]){if(f.status!=="ok"||!f.source||typeof f.artwork!=="string")continue;try{const u=new URL(f.artwork);if(u.protocol==="https:"&&!u.username&&!u.password)feedArt.set(normalize(f.source),u.href)}catch{}}};
 const avatar=(name,mark,cls="source-avatar",source="")=>{const p=portraitMap.get(normalize(name)),art=feedArt.get(normalize(source)),url=p?.url||art;return '<span class="'+esc(cls)+' signal-portrait" aria-hidden="true"><span class="signal-identity-fallback">'+esc(mark)+'</span>'+(url?img(url,p?.url&&art!==p.url?art:null):"")+'</span>'};
 const book=(name)=>name==="draftkings"?'<span class="signal-book-mark dk" aria-hidden="true">DK</span>':name==="fanduel"?'<span class="signal-book-mark fd" aria-hidden="true">FD</span>':"";
 // Avoid broken-image icons and keep the readable identity fallback.
 if(root.document){const hideBroken=ev=>{const el=ev.target;if(el?.matches?.("img.signal-identity-image")){if(el.dataset.fallbackSrc){el.src=el.dataset.fallbackSrc;delete el.dataset.fallbackSrc}else el.hidden=true}};root.document.addEventListener("error",hideBroken,true);root.document.addEventListener("load",ev=>{const el=ev.target;if(el?.matches?.("img.signal-identity-image")&&el.naturalWidth)el.classList.add("loaded")},true)}
 const sourceBadge=(name,cls="source-avatar")=>avatar(name,String(name||"Signal").split(/\s+/).filter(Boolean).slice(0,2).map(x=>x[0]).join("").toUpperCase()||"S",cls,name);
 root.SignalUIIcons={sport,team,teamBadge,avatar,book,sourceBadge,setFeedArt,setTeamAssets,getBundledTeamAssets};
})(globalThis);
