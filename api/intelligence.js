// Public read path: the publishable key can only see rows allowed by RLS.
export async function readPages(table, query, {url,key,fetcher=fetch,pageSize=250}){
 const rows=[];
 for(let offset=0;offset<20000;offset+=pageSize){
  const endpoint=new URL('/rest/v1/'+table,url);
  for(const [k,v] of Object.entries({...query,limit:pageSize,offset}))endpoint.searchParams.set(k,String(v));
  const headers={apikey:key,Accept:'application/json'};
  if(key.startsWith('eyJ'))headers.Authorization='Bearer '+key;
  const res=await fetcher(endpoint,{headers,signal:AbortSignal.timeout(8000)});
  if(!res.ok)throw Error('Database read failed');
  const batch=await res.json();
  if(!Array.isArray(batch))throw Error('Invalid database response');
  rows.push(...batch);if(batch.length<pageSize)return rows;
 }
 throw Error('Database pagination limit reached');
}
export function buildIntelligence(picks,sources,episodes){
 const history=[],pendingPicks=[];
 for(const row of picks){
  const p={...row,result:row.result[0].toUpperCase()+row.result.slice(1)};
  if(typeof p.quotedPriceRange==='string'){try{p.quotedPriceRange=JSON.parse(p.quotedPriceRange)}catch{p.quotedPriceRange=null}}
  if(row.result==='pending')pendingPicks.push({...p,result:undefined,status:'pending'});
  else history.push(p);
 }
 const sourceNames=new Map(sources.map(s=>[s.id,s.name]));
 const archive=episodes.map(e=>({guid:e.guid,source:sourceNames.get(e.source_id)||e.source_id,date:e.episode_date,title:e.title,url:e.url,publishedAt:e.published_at,calls:[]}));
 const byGuid=new Map(archive.filter(e=>e.guid).map(e=>[e.guid,e]));
 for(const p of [...history,...pendingPicks]){const ep=byGuid.get(p.episodeGuid);if(ep)ep.calls.push(p)}
 const current=[],episodeArchive=[],seen=new Set();
 for(const ep of archive){if(seen.has(ep.source))episodeArchive.push(ep);else{seen.add(ep.source);current.push(ep)}}
 const dates=picks.map(p=>p.updatedAt).filter(d=>Number.isFinite(Date.parse(d))).sort();
 return {asOf:dates.at(-1)||new Date(0).toISOString(),dataSource:'supabase',history,pendingPicks,sources,episodes:current,episodeArchive};
}
export default async function handler(req,res){
 if(req.method!=='GET')return res.status(405).json({error:'Method not allowed'});
 const url=process.env.SIGNAL_SUPABASE_URL,key=process.env.SIGNAL_SUPABASE_PUBLISHABLE_KEY;
 if(!url||!key)return res.status(503).json({error:'Database unavailable'});
 try{
  const opts={url,key};
  const [picks,sources,episodes]=await Promise.all([
   readPages('signal_published_picks',{select:'*',order:'date.desc.nullslast,id.asc'},opts),
   readPages('sources',{select:'id,name,sport,url,status,note,enabled',order:'name.asc'},opts),
   readPages('episodes',{select:'id,guid,source_id,title,episode_date,published_at,url',published:'eq.true',order:'episode_date.desc.nullslast,id.asc'},opts)
  ]);
  if(!picks.length||!sources.length)throw Error('Unexpected empty database');
  res.setHeader('Cache-Control','public, s-maxage=15, stale-while-revalidate=15');
  return res.status(200).json(buildIntelligence(picks,sources,episodes));
 }catch{res.setHeader('Cache-Control','no-store');return res.status(503).json({error:'Database unavailable'})}
}
