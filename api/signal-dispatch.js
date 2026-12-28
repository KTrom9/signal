import {timingSafeEqual} from 'node:crypto';
import {allowedSlot} from '../lib/market-intelligence.js';
const equal=(a,b)=>{const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y)};
export function dueTasks(now){
 const d=new Date(now),tasks=['fresh'];
 if(d.getUTCMinutes()<15)tasks.push('archive');
 if(allowedSlot(now))tasks.push('market');
 tasks.push('cleanup');
 return tasks;
}
async function invoke(task,req,now){
 const mod=task==='market'||task==='cleanup'?await import('./collect-odds.js'):await import('./signal-cycle.js');
 if(task==='cleanup')return {status:200,deleted:await mod.cleanupMarketSnapshots(now)};
 let code=200,payload;
 const response={setHeader(){},status(n){code=n;return this},json(value){payload=value;return value}};
 const sub={method:'GET',headers:req.headers,url:task==='market'?'/api/collect-odds':'/api/signal-cycle?lane='+task,signalScheduledAt:now};
 await mod.default(sub,response);
 return {status:code,...(payload?.status?{result:payload.status}:{}),...(['fresh','archive'].includes(task)?Object.fromEntries(['reason','sandboxLaunches','sandboxAvoided','nativeDurationMs','durationMs'].filter(k=>payload?.[k]!==undefined).map(k=>[k,payload[k]])):{})};
}
export async function dispatchDue(now,req,runner=invoke,evaluate=null){
 const tasks=dueTasks(now);
 const running=tasks.map(task=>Promise.resolve().then(()=>runner(task,req,now)));
 const hour=Number(new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hour:'2-digit',hourCycle:'h23'}).format(now));
 // At the morning publication slot, use the refreshed market if one is due.
 // Neither fresh nor archive/audio work can delay this independent evaluation.
 const marketIndex=hour===10?tasks.indexOf('market'):-1;
 const ready=marketIndex>=0?running[marketIndex].catch(()=>null):Promise.resolve();
 const potd=evaluate?ready.then(()=>evaluate()).catch(()=>({status:503,result:'retry'})):null;
 const settled=await Promise.allSettled(running);
 const results=Object.fromEntries(tasks.map((task,i)=>[task,settled[i].status==='fulfilled'?settled[i].value:{status:503,result:'retry'}]));
 if(potd)results.potd=await potd;
 return results;
}
export async function evaluateScheduledPOTD(){
 const {default:handler}=await import('./intelligence.js');
 let status=200,payload;
 const response={
  setHeader(){},
  status(n){status=n;return this},
  json(value){payload=value;return value}
 };
 await handler({method:'GET'},response,{publishPOTD:true});

 if(status!==200||!Array.isArray(payload?.potdHistory))
  return {status:503,result:'retry'};

 const current=payload.potdHistory.at(-1);
 const today=new Date().toLocaleDateString('en-CA',{
  timeZone:'America/New_York'
 });
 return {
  status:200,
  result:current?.day===today
   ?'published'
   :'not_published',
  day:current?.day??null,
  selection:current?.row?.selection??null
 };
}

export default async function handler(req,res){
 res.setHeader('Cache-Control','no-store');
 if(req.method!=='GET')return res.status(405).json({error:'Method not allowed'});
 if(!process.env.CRON_SECRET||!equal(String(req.headers.authorization||''),'Bearer '+process.env.CRON_SECRET))return res.status(401).json({error:'Unauthorized'});
 if(process.env.VERCEL_ENV!=='production')return res.status(409).json({status:'preview_disabled'});
 const started=Date.now();
 const results=await dispatchDue(started,req,invoke,evaluateScheduledPOTD);
 console.info('Signal scheduled dispatch',JSON.stringify(results));
 return res.status(Object.values(results).some(r=>r.status>=500)?503:200).json({status:'complete',tasks:results});
}

