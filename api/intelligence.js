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
export function buildIntelligence(picks,sources,episodes,today=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Detroit'}).format(new Date())){
 const history=[],pendingPicks=[],pendingVerification=[],seenPending=new Set();
 for(const row of picks){
  const p={...row,result:row.result[0].toUpperCase()+row.result.slice(1)};
  if(typeof p.quotedPriceRange==='string'){try{p.quotedPriceRange=JSON.parse(p.quotedPriceRange)}catch{p.quotedPriceRange=null}}
  if(row.result==='pending'){
   const isDiscussion=/^pick discussion$/i.test(row.market||'');
   const isSide=/^side$/i.test(row.market||'')||/—\s*side$/i.test(row.selection||'');
   const isUnmatched=!row.gameDate&&!Number.isFinite(Date.parse(row.startTime||''));
   const unsupported=/^prediction market$/i.test(row.market||'');
   const missingLine=/^(?:spreads?|totals?|team total|puck line|run line)$/i.test(row.market||'')&&(row.line==null||row.line==='');
   const missingMarket=isSide||unsupported||missingLine;
   const dupKey=[row.source||'',row.gameDate||row.date||'',String(row.market||'').toLowerCase(),String(row.selection||'').trim().toLowerCase(),row.line??'',row.handicapper||''].join('|');
   const isDuplicate=seenPending.has(dupKey);
   const item={...p,result:undefined,status:'pending'};
   if(isDuplicate)item.verificationReason='duplicate';
   else if(isDiscussion)item.verificationReason='discussion_only';
   else if(missingMarket)item.verificationReason='missing_market';
   else if(isUnmatched)item.verificationReason='unmatched_schedule';
   seenPending.add(dupKey);
   if(isDuplicate||isDiscussion||missingMarket||isUnmatched){pendingVerification.push(item);continue;}
   pendingPicks.push(item);
  }
  else history.push(p);
 }
 const sourceNames=new Map(sources.map(s=>[s.id,s.name]));
 const archive=episodes.map(e=>({guid:e.guid,source:sourceNames.get(e.source_id)||e.source_id,...(e.original_source_id?{originalSource:e.original_source_id}:{}),date:e.episode_date,title:e.title,url:e.url,publishedAt:e.published_at,calls:[]}));
 const byGuid=new Map(archive.filter(e=>e.guid).map(e=>[e.guid,e]));
 for(const p of [...history,...pendingPicks]){const ep=byGuid.get(p.episodeGuid);if(ep)ep.calls.push(p)}
 const current=[],episodeArchive=[],seen=new Set();
 for(const ep of archive){if(seen.has(ep.source))episodeArchive.push(ep);else{seen.add(ep.source);current.push(ep)}}
 const dates=picks.map(p=>p.updatedAt).filter(d=>Number.isFinite(Date.parse(d))).sort();
 return {asOf:dates.at(-1)||new Date(0).toISOString(),dataSource:'supabase',history,pendingPicks,pendingVerification,sources,episodes:current,episodeArchive};
}
export function mergeRegisteredSources(sources,registered){
 const names=new Set(sources.map(s=>s.name.toLowerCase()));
 const additions=[];
 for(const source of registered){
  if(typeof source.name!=='string')continue;
  const key=source.name.toLowerCase();if(names.has(key))continue;names.add(key);
  additions.push({id:source.id,name:source.name,sport:'Multi-sport',url:source.profile_url,status:'Registered public source',note:'',enabled:source.enabled,platform:source.platform,handle:source.handle,kind:source.id.startsWith('person:')?'person':'source'});
 }
 return [...sources,...additions];
}
import '../lib/source-preferences.js';
import '../lib/handicapper-profiles.js';
import {groupPublisherSources} from '../lib/source-groups.mjs';
export function consolidateHosts(picks,hosts,stats){
 const roster=new Map(),bySource=new Map();
 for(const {source,name} of hosts){
  if(!roster.has(source))roster.set(source,new Set());
  roster.get(source).add(name);
 }
 for(const pick of picks){
  if(!bySource.has(pick.source))bySource.set(pick.source,[]);
  bySource.get(pick.source).push(pick);
 }
 const solo=new Map();
 for(const [source,names] of roster){
  const [name]=names,rows=bySource.get(source)||[];
  if(names.size!==1||!name||!rows.length||rows.some(r=>r.handicapper&&r.handicapper!==name))continue;
  solo.set(source,name);
  for(const row of rows)if(!row.handicapper){
   row.originalHandicapper=null;
   row.attributionBasis='single-host';
   row.attributionVerified=false;
   row.handicapper=name;
  }
 }
 // Rebuild only affected identities from the same selections as the profile.
 const names=new Set(solo.values());
 const combined=stats.filter(r=>r.identity_kind==='person'?!names.has(r.name):!solo.has(r.source_id));
 const today=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Detroit'}).format(new Date());
 for(const name of names){
  const person=stats.find(r=>r.identity_kind==='person'&&r.name===name);
  const seen=new Set(),daily=new Map(),timeframes={};
  for(const row of picks){
   if(row.handicapper!==name||!['win','loss','push'].includes(row.result))continue;
   const key=globalThis.SignalProfiles.pickKey(row)||row.id;
   if(key&&seen.has(key))continue;
   if(key)seen.add(key);
   const date=row.settledDate||row.gameDate||row.date;
   if(!daily.has(date))daily.set(date,{date,w:0,l:0,p:0,n:0,net:0});
   const point=daily.get(date);
   point[row.result[0]]++;
   point.n++;
   point.net+=Number(row.simulatedUnits??(row.result==='win'?100/110:row.result==='loss'?-1:0));
  }
  for(const period of ['7','14','30','60','90','all']){
   const f=timeframes[period]={w:0,l:0,p:0,n:0,net:0};
   for(const point of daily.values()){
    const age=(Date.parse(today)-Date.parse(point.date))/86400000;
    if(period!=='all'&&!(age>=0&&age<Number(period)))continue;
    for(const k of ['w','l','p','n','net'])f[k]+=point[k];
   }
   f.rate=f.w+f.l?100*f.w/(f.w+f.l):null;
   f.roi=f.n?100*f.net/f.n:null;
  }
  const id='person:'+name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
  combined.push({...(person||{identity_kind:'person',identity_id:id,name,handicapper_id:name,source_id:null}),
   intelligence:{timeframes,daily:[...daily.values()].sort((a,b)=>String(a.date).localeCompare(String(b.date)))}});
 }
 return combined;
}
export default async function handler(req,res,{publishPOTD=false}={}){
 if(req.method!=='GET')return res.status(405).json({error:'Method not allowed'});
 const url=process.env.SIGNAL_SUPABASE_URL,key=process.env.SIGNAL_SUPABASE_PUBLISHABLE_KEY;
 if(!url||!key)return res.status(503).json({error:'Database unavailable'});
 try{
  const opts={url,key};
  const [picks,sources,episodes,registered,podcastHealth,feedProgress,affiliations,people,publicationQuotes,identityArtwork,sourceIntelligence]=await Promise.all([
   readPages('signal_published_picks',{select:'*',order:'date.desc.nullslast,id.asc'},opts),
   readPages('sources',{select:'id,name,sport,url,status,note,enabled',enabled:'eq.true',order:'name.asc'},opts),
   readPages('episodes',{select:'id,guid,source_id,title,episode_date,published_at,url',published:'eq.true',order:'episode_date.desc.nullslast,id.asc'},opts),
   readPages('signal_retrieval_sources',{select:'id,display_name,platform,handle,profile_url,enabled',enabled:'eq.true',order:'display_name.asc'},opts),
   readPages('signal_podcast_health',{select:'source,coverage_date,checked_at,feed_checked_at,status,message,episode_count,selection_count',order:'source.asc'},opts).catch(()=>[]),
   readPages('signal_feed_progress',{select:'*',order:'source.asc'},opts).catch(()=>[]),
   readPages('source_handicappers',{select:'source_id,handicapper_id',order:'source_id.asc,handicapper_id.asc'},opts).catch(()=>[]),
   readPages('handicappers',{select:'id,name',order:'id.asc'},opts).catch(()=>[]),
   readPages('signal_publication_quotes',{select:'selection_id,captured_at,status,quotes',order:'selection_id.asc'},opts).catch(()=>[]),
   readPages('signal_identity_artwork',{select:'identity_kind,identity_name,image_url,image_kind',active:'eq.true',order:'identity_kind.asc,identity_name.asc'},opts).catch(()=>[]),
   readPages('signal_source_intelligence_public',{select:'identity_id,identity_kind,handicapper_id,source_id,name,image_url,intelligence,refreshed_at',order:'name.asc'},opts).catch(()=>[])
  ]);
  const publications=new Map(publicationQuotes.map(q=>[q.selection_id,q]));
  for(const pick of picks)if(publications.has(pick.id))pick.publicationQuote=publications.get(pick.id);
  const artworkByName=new Map(identityArtwork.filter(a=>a.identity_kind==='person'&&a.image_url).map(a=>[a.identity_name, a.image_url]));
  for(const row of sourceIntelligence)row.image_url=row.image_url||artworkByName.get(row.name)||null;
  if(!picks.length||!sources.length)throw Error('Unexpected empty database');
  const sourceHosts=affiliations.map(r=>({source:r.source_id,name:people.find(p=>p.id===r.handicapper_id)?.name}));
  const combined=consolidateHosts(picks,sourceHosts,sourceIntelligence);
  const grouped=groupPublisherSources(picks,mergeRegisteredSources(sources,registered.map(s=>({...s,name:s.display_name}))),episodes,sourceHosts,combined,globalThis.SignalProfiles.pickKey);
  const data=buildIntelligence(grouped.picks,grouped.sources,grouped.episodes);
  data.sourceHosts=grouped.hosts;
  let potdHistory=null;
  try{
   const [{get,put,head},{readPOTDs}]=await Promise.all([import('@vercel/blob'),import('../lib/potd-history.mjs')]);
   const {readPOTDMarket}=await import('../lib/potd-market.mjs');
   const scheduled=publishPOTD&&process.env.VERCEL_ENV==='production';
   let snapshot,publication=null;
   const market=publishPOTD?now=>(snapshot??=readPOTDMarket(now)):{};
   potdHistory=await readPOTDs({data,get,put,head,market,publish:publishPOTD,path:'signal/potd/'+(process.env.VERCEL_ENV==='production'?'production':'preview')+'.json',onPublished:scheduled?p=>{publication=p}:null});
   if(scheduled){
    try{
     const {runShadowPOTD}=await import('../lib/potd-shadow.mjs');
     await runShadowPOTD({publication,publicEntries:potdHistory,get,put,head,market});
    }catch(error){console.warn('POTD shadow operation failed',String(error.message).slice(0,150))}
   }
  }catch(error){console.warn('POTD history unavailable',String(error.message).slice(0,120));}
  res.setHeader('Cache-Control','public, s-maxage=15, stale-while-revalidate=15');
  return res.status(200).json({...data,potdHistory,podcastHealth,feedProgress,identityArtwork,sourceIntelligence:grouped.stats,sourceHosts:grouped.hosts});
 }catch{res.setHeader('Cache-Control','no-store');return res.status(503).json({error:'Database unavailable'})}
}

