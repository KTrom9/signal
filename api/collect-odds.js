import {put,get} from '@vercel/blob';
import {timingSafeEqual} from 'node:crypto';
export function normalize(events){return events.flatMap(g=>(g.bookmakers||[]).filter(b=>b.key==='pinnacle').flatMap(b=>(b.markets||[]).flatMap(m=>(m.outcomes||[]).filter(o=>Number.isFinite(o.price)&&Math.abs(o.price)>=100).map(o=>({eventId:g.id,home:g.home_team,away:g.away_team,start:g.commence_time,market:m.key,team:o.name,line:o.point??null,price:o.price,updated:m.last_update||b.last_update})))));}
const opts={access:'private',addRandomSuffix:false,contentType:'application/json'};
function equal(a,b){const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y);}
export default async function handler(req,res){
 res.setHeader('Cache-Control','no-store');
 if(req.method!=='GET')return res.status(405).json({error:'Method not allowed'});
 if(!process.env.CRON_SECRET||!equal(String(req.headers.authorization||''),'Bearer '+process.env.CRON_SECRET))return res.status(401).json({error:'Unauthorized'});
 if(process.env.SIGNAL_COLLECTION_ENABLED!=='true')return res.status(409).json({status:'paused',reason:'Podcast backfill in progress'});
 if(process.env.VERCEL_ENV!=='production'||!process.env.ODDS_API_KEY)return res.status(503).json({error:'Collector not configured'});
 const day=new Date().toISOString().slice(0,10);
 const lock='odds/attempts/'+day+'.json';
 try{
  // A unique daily write is the quota reservation. Fail closed on conflicts and storage errors.
  await put(lock,JSON.stringify({day,startedAt:new Date().toISOString()}),{...opts,allowOverwrite:false});
 }catch{return res.status(409).json({status:'skipped',reason:'Daily reservation already exists or storage unavailable'});}
 try{
  const u=new URL('https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds');
  u.search=new URLSearchParams({apiKey:process.env.ODDS_API_KEY,bookmakers:'pinnacle',markets:'spreads',oddsFormat:'american'});
  const r=await fetch(u,{signal:AbortSignal.timeout(12000)});
  if(!r.ok)return res.status(502).json({error:'Odds provider request failed',providerStatus:r.status});
  const quotes=normalize(await r.json());
  const remaining=r.headers.get('x-requests-remaining');
  const snapshot={fetchedAt:new Date().toISOString(),quotes,provider:'The Odds API / Pinnacle',remaining:remaining===null?null:Number(remaining)};
  const data=JSON.stringify(snapshot);
  await put('odds/history/'+day+'.json',data,{...opts,allowOverwrite:false});
  await put('odds/latest.json',data,{...opts,allowOverwrite:true,cacheControlMaxAge:60});
  return res.status(200).json({status:'saved',count:quotes.length,fetchedAt:snapshot.fetchedAt});
 }catch{return res.status(503).json({error:'Collection failed; previous snapshot retained'});}
}
