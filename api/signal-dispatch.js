import {timingSafeEqual} from 'node:crypto';
import {allowedSlot} from '../lib/market-intelligence.js';
const equal=(a,b)=>{const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y)};
export function dueTasks(now){
 const d=new Date(now),tasks=['fresh'];
 if(d.getUTCMinutes()<15)tasks.push('archive');
 if(allowedSlot(now))tasks.push('market');
 if(d.getUTCHours()===6&&d.getUTCMinutes()<15)tasks.push('cleanup');
 return tasks;
}
async function invoke(task,req,now){
 const mod=task==='market'||task==='cleanup'?await import('./collect-odds.js'):await import('./signal-cycle.js');
 if(task==='cleanup')return {status:200,deleted:await mod.cleanupMarketSnapshots(now)};
 let code=200,payload;
 const response={setHeader(){},status(n){code=n;return this},json(value){payload=value;return value}};
 const sub={method:'GET',headers:req.headers,url:task==='market'?'/api/collect-odds':'/api/signal-cycle?lane='+task,signalScheduledAt:now};
 await mod.default(sub,response);
 return {status:code,...(payload?.status?{result:payload.status}:{})};
}
export async function dispatchDue(now,req,runner=invoke){
 const tasks=dueTasks(now);
 const settled=await Promise.allSettled(tasks.map(task=>Promise.resolve().then(()=>runner(task,req,now))));
 return Object.fromEntries(tasks.map((task,i)=>[task,settled[i].status==='fulfilled'?settled[i].value:{status:503,result:'retry'}]));
}
export default async function handler(req,res){
 res.setHeader('Cache-Control','no-store');
 if(req.method!=='GET')return res.status(405).json({error:'Method not allowed'});
 if(!process.env.CRON_SECRET||!equal(String(req.headers.authorization||''),'Bearer '+process.env.CRON_SECRET))return res.status(401).json({error:'Unauthorized'});
 if(process.env.VERCEL_ENV!=='production')return res.status(409).json({status:'preview_disabled'});
 const results=await dispatchDue(Date.now(),req);
 console.info('Signal scheduled dispatch',JSON.stringify(results));
 return res.status(Object.values(results).some(r=>r.status>=500)?503:200).json({status:'complete',tasks:results});
}
