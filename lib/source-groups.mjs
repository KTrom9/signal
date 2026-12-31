// Explicit publisher identities. Retrieval feeds and durable evidence remain independent.
// Add another publisher here once its shared ownership is established.
export const publisherGroups=[{name:"Tony's Picks",members:[{name:"Tony's Picks",platform:"YouTube"},{name:"Tony's Picks Best Bets",platform:"Podcast"}]}];
export function groupPublisherSources(picks,sources,episodes,hosts,stats,pickKey){
 const groups=new Map(),members=new Map();
 for(const group of publisherGroups){
  if(!group.members.some(m=>sources.some(s=>s.name===m.name)))continue;
  groups.set(group.name,group);
  for(const m of group.members)members.set(m.name,group.name);
 }
 const canonical=name=>members.get(name)||name;
 const normalizedSources=sources.filter(s=>!members.has(s.name));
 for(const [name,group] of groups){
  const feeds=group.members.flatMap(m=>sources.filter(s=>s.name===m.name).map(s=>({...m,id:s.id,url:s.url})));
  const base=sources.find(s=>s.name===name)||sources.find(s=>canonical(s.name)===name);
  normalizedSources.push({...base,id:name,name,platform:feeds[0]?.platform||base.platform,platforms:[...new Set(feeds.map(f=>f.platform))],feeds});
 }
 const aliasIds=new Map(sources.filter(s=>members.has(s.name)).map(s=>[s.id,canonical(s.name)]));
 const normalizedPicks=[],byKey=new Map();
 for(const row of picks){
  if(!members.has(row.source)){normalizedPicks.push(row);continue}
  const source=canonical(row.source),p={...row,source,originalSource:row.source};
  const key=pickKey(p);
  // Only collapse exact event/market/line matches with the same attribution
  // across the publisher's separate feeds. Distinct handicapper calls stay distinct.
  const k=key&&JSON.stringify([source,key,row.handicapperId||row.handicapper||null]);
  const prior=k&&(byKey.get(k)||[]).find(x=>x.originalSource!==p.originalSource&&!x.sourceEvidence?.some(e=>e.source===p.originalSource));
  if(prior){
   const evidence=[...(prior.sourceEvidence||[{source:prior.originalSource,id:prior.id,url:prior.sourceUrl}]),{source:p.originalSource,id:p.id,url:p.sourceUrl}];
   const settled=x=>["win","loss","push","void"].includes(String(x.result).toLowerCase());
   if(settled(p)&&!settled(prior)){Object.assign(prior,p)}
   prior.sourceEvidence=evidence;
  }else{normalizedPicks.push(p);if(k){if(!byKey.has(k))byKey.set(k,[]);byKey.get(k).push(p)}}
 }
 const normalizedHosts=[...new Map(hosts.map(h=>({...h,source:canonical(h.source)})).map(h=>[JSON.stringify([h.source,h.name]),h])).values()];
 return {picks:normalizedPicks,sources:normalizedSources,episodes:episodes.map(e=>aliasIds.has(e.source_id)?{...e,original_source_id:e.source_id,source_id:aliasIds.get(e.source_id)}:e),hosts:normalizedHosts,
  stats:stats.filter(s=>s.identity_kind==="person"||!members.has(s.source_id)&&!members.has(s.name)&&!aliasIds.has(s.source_id))};
}
