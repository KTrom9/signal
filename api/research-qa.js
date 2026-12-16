import {get,put} from '@vercel/blob';
import {timingSafeEqual} from 'node:crypto';
import {registry,newQueue,validateQueue,applyObservation,reviewItem,qualificationStatus} from '../lib/research-engine.js';
const path='signal-research-qa/v1/queue.json',opts={access:'private',addRandomSuffix:false,contentType:'application/json',cacheControlMaxAge:60};
const equal=(a,b)=>{const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y)};
export default async function handler(req,res){
 res.setHeader('Cache-Control','no-store');res.setHeader('X-Content-Type-Options','nosniff');
 if(req.method!=='POST')return res.status(405).json({error:'POST only'});
 if(process.env.VERCEL_ENV!=='preview'||process.env.SIGNAL_RESEARCH_QA_ENABLED!=='true')return res.status(409).json({status:'paused'});
 const secret=process.env.SIGNAL_RESEARCH_SECRET;
 if(!secret||!equal(String(req.headers.authorization||''),'Bearer '+secret))return res.status(401).json({error:'Unauthorized'});
 let body=req.body;
 try{if(typeof body==='string')body=JSON.parse(body);if(!body||JSON.stringify(body).length>50000)throw Error()}catch{return res.status(400).json({error:'Invalid request'})}
 try{
  const prior=await get(path,{access:'private'});if(prior&&prior.statusCode!==200)return res.status(503).json({error:'Queue unavailable'});
  const queue=prior?await new Response(prior.stream).json():newQueue();if(!validateQueue(queue)||prior&&!prior.etag)return res.status(503).json({error:'Queue unavailable'});
  if(body.action==='status')return res.status(200).json({status:'qa_only',sources:registry.map(s=>qualificationStatus(queue,s)),count:queue.items.length});
  let out;
  try{
   if(body.action==='observe')out=applyObservation(queue,body.observation);
   else if(body.action==='review')out={queue:reviewItem(queue,body.review),status:'reviewed'};
   else return res.status(400).json({error:'Unsupported action'});
  }catch(err){return res.status(422).json({error:String(err.message).slice(0,80)})}
  if(out.queue!==queue){try{await put(path,JSON.stringify(out.queue),{...opts,allowOverwrite:!!prior,...(prior?{ifMatch:prior.etag}:{})})}catch{return res.status(409).json({status:'write_conflict_or_unavailable',retry:'Read status before retrying'})}}
  return res.status(200).json({status:out.status,accepted:out.accepted??0,duplicates:out.duplicates??0,rejected:out.rejected??0});
 }catch{return res.status(503).json({error:'Private QA storage unavailable'})}
}
