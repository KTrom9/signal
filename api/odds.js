import {timingSafeEqual} from 'node:crypto';
let cached=null,pending=null;
const ttl=15*60*1000;
function equal(a,b){const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y);}
export function normalize(events){return events.flatMap(g=>(g.bookmakers||[]).filter(b=>b.key==='pinnacle').flatMap(b=>(b.markets||[]).flatMap(m=>(m.outcomes||[]).filter(o=>Number.isFinite(o.price)&&Math.abs(o.price)>=100).map(o=>({eventId:g.id,home:g.home_team,away:g.away_team,start:g.commence_time,market:m.key,team:o.name,line:o.point??null,price:o.price,updated:m.last_update||b.last_update})))));}
async function pull(){
 if(cached&&Date.now()-Date.parse(cached.fetchedAt)<ttl)return cached;
 if(pending)return pending;
 pending=(async()=>{
 const u=new URL('https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds');
 u.search=new URLSearchParams({apiKey:process.env.ODDS_API_KEY,bookmakers:'pinnacle',markets:'spreads',oddsFormat:'american'});
 const r=await fetch(u,{signal:AbortSignal.timeout(12000)});
 if(!r.ok)throw new Error('Odds provider HTTP '+r.status);
 const raw=r.headers.get('x-requests-remaining');
 cached={fetchedAt:new Date().toISOString(),quotes:normalize(await r.json()),provider:'The Odds API / Pinnacle',remaining:raw===null?null:Number(raw)};
 return cached;
 })().finally(()=>pending=null);
 return pending;
}
export default async function handler(req,res){
 res.setHeader('Cache-Control','private, no-store');
 res.setHeader('X-Content-Type-Options','nosniff');
 if(req.method!=='POST')return res.status(405).json({error:'Use the refresh button'});
 if(!process.env.ODDS_API_KEY||!process.env.SIGNAL_REFRESH_TOKEN)return res.status(503).json({error:'Configure ODDS_API_KEY and SIGNAL_REFRESH_TOKEN in Vercel'});
 if(!equal(String(req.headers.authorization||''),'Bearer '+process.env.SIGNAL_REFRESH_TOKEN))return res.status(401).json({error:'Incorrect refresh password'});
 try{return res.status(200).json(await pull());}catch{return res.status(503).json({error:'Odds provider unavailable or quota exhausted'});}
}
