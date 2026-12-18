import {readActivePublishedPicks,normalizeSharp,sharpRequest,matchQuotes} from './market-intelligence.js';
import {collectProvider} from './provider-collection.js';
export function newlyPublished(picks,started,now){return picks.filter(p=>Number.isFinite(Date.parse(p.firstPublishedAt))&&Date.parse(p.firstPublishedAt)>=started&&Date.parse(p.firstPublishedAt)<=now)}
export function snapshotRows(picks,quotes,capturedAt){return picks.map(p=>{const matched=quotes.filter(q=>q.pickId===p.id);return {selection_id:p.id,captured_at:capturedAt,status:matched.length?'available':'unavailable',quotes:matched}})}
export async function capturePublicationQuotes(started,env=process.env,fetcher=fetch){
 if(env.SIGNAL_SHARP_COLLECTION_ENABLED!=='true'||!env.SHARP_API_KEY)return 0;
 const picks=newlyPublished(await readActivePublishedPicks({url:env.SIGNAL_SUPABASE_URL,key:env.SIGNAL_SUPABASE_PUBLISHABLE_KEY,fetcher}),started,Date.now());
 if(!picks.length)return 0;
 let quotes=[];
 try{
  const request=async url=>{const r=await fetcher(url,{headers:{'X-API-Key':env.SHARP_API_KEY,Accept:'application/json'},signal:AbortSignal.timeout(6000)});if(!r.ok)throw Error('Provider unavailable');return {body:await r.json(),remaining:r.headers.get('x-ratelimit-remaining')}};
  const leagues=[...new Set(picks.map(p=>p.sport))].join(',');
  const {rows}=await collectProvider({request,accountUrl:'https://api.sharpapi.io/api/v1/account',urlFor:cursor=>sharpRequest(leagues,'draftkings,fanduel',200,cursor)});
  quotes=matchQuotes(picks,normalizeSharp(rows,Date.now()));
 }catch{console.warn('Publication odds unavailable; retaining reported selections')}
 const result=await fetcher(env.SIGNAL_SUPABASE_URL+'/functions/v1/signal-worker',{method:'POST',headers:{Authorization:'Bearer '+env.VERCEL_OIDC_TOKEN,'Content-Type':'application/json'},body:JSON.stringify({path:'rpc/signal_save_publication_quotes',method:'POST',payload:{p_rows:snapshotRows(picks,quotes,new Date().toISOString())}}),signal:AbortSignal.timeout(6000)});
 if(!result.ok)throw Error('Publication snapshot persistence failed');
 return quotes.length;
}
