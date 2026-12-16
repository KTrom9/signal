import {readPages} from './intelligence.js';
const fields='league_group,provider_team_id,canonical_name,aliases,short_label,display_color,logo_url,asset_policy';
export default async function handler(req,res){
 res.setHeader('X-Content-Type-Options','nosniff');
 if(req.method!=='GET'){res.setHeader('Allow','GET');return res.status(405).json({error:'Read only'})}
 const url=process.env.SIGNAL_SUPABASE_URL,key=process.env.SIGNAL_SUPABASE_PUBLISHABLE_KEY;
 if(!url||!key){res.setHeader('Cache-Control','no-store');return res.status(503).json({error:'Team catalog unavailable'})}
 try{
  const teams=await readPages('team_assets',{select:fields,active:'eq.true',order:'league_group.asc,provider_team_id.asc'},{url,key});
  res.setHeader('Cache-Control','public, max-age=3600, s-maxage=21600, stale-while-revalidate=3600');
  return res.status(200).json({teams});
 }catch{res.setHeader('Cache-Control','no-store');return res.status(503).json({error:'Team catalog temporarily unavailable'})}
}
