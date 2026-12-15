import {get} from '@vercel/blob';
export default async function handler(req,res){
 res.setHeader('X-Content-Type-Options','nosniff');
 res.setHeader('Cache-Control','public, max-age=30, s-maxage=60');
 if(req.method!=='GET'&&req.method!=='HEAD'){res.setHeader('Allow','GET, HEAD');return res.status(405).json({error:'Read-only market snapshot'});}
 try {
  const result=await get('odds/latest.json',{access:'private'});
  if(!result)return res.status(200).json({status:'pending',fetchedAt:null,quotes:[],provider:'The Odds API / Pinnacle'});
  if(result.statusCode!==200)throw new Error('Storage read failed');
  const o=await new Response(result.stream).json();
  if(!Array.isArray(o.quotes)||!Number.isFinite(Date.parse(o.fetchedAt)))throw new Error('Invalid snapshot');
  return res.status(200).json({status:'available',fetchedAt:o.fetchedAt,quotes:o.quotes,provider:'The Odds API / Pinnacle'});
 } catch {res.setHeader('Cache-Control','no-store');return res.status(503).json({error:'Market snapshot temporarily unavailable'});}
}
