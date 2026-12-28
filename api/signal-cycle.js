import {readFile} from 'node:fs/promises';
import {timingSafeEqual} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {capturePublicationQuotes} from '../lib/publication-quotes.js';
const files=['data.json','index.html','scripts/signal-worker.py','scripts/transcribe-podcasts.py','scripts/signal-db.py','scripts/publish-transcript.py','scripts/podcast-health.py','scripts/score-candidates.py','scripts/onboarding-runner.py','scripts/youtube-retrieval.py','scripts/onboarding-discovery.py','scripts/source-onboarding.py'];
const equal=(a,b)=>{const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y)};
export function workerLane(url){const lane=new URL(url||'/','https://signal.pourcue.com').searchParams.get('lane')||'fresh';return ['fresh','archive'].includes(lane)?lane:null}
// Vercel injects the signed identity into the runtime request; the
// environment variable is available during builds/local development.
export function workerIdentity(req,env=process.env){return req.headers['x-vercel-oidc-token']||env.VERCEL_OIDC_TOKEN||''}
// Only the existing production domain is trusted; never forward credentials to a request-supplied host.
export async function prepareWorker(lane,env=process.env,fetcher=fetch){
 const r=await fetcher('https://signal.pourcue.com/api/signal-light-worker?lane='+lane,{
  headers:{Authorization:'Bearer '+env.CRON_SECRET,...(env.VERCEL_OIDC_TOKEN?{'X-Signal-Worker-Identity':env.VERCEL_OIDC_TOKEN}:{})},redirect:'error',cache:'no-store',signal:AbortSignal.timeout(235000)
 });
 if(!r.ok)throw Error('Native worker unavailable');
 const result=await r.json();
 if(result.revision!==env.VERCEL_GIT_COMMIT_SHA||typeof result.audioRequired!=='boolean'||!['complete','busy'].includes(result.status))throw Error('Invalid native worker result');
 return result;
}
export function shouldLaunchSandbox(result,remainingMs){
 return result.status==='complete'&&result.audioRequired===true&&remainingMs>=85000;
}
export default async function handler(req,res){
 res.setHeader('Cache-Control','no-store');
 if(req.method!=='GET')return res.status(405).json({error:'Method not allowed'});
 if(!process.env.CRON_SECRET||!equal(String(req.headers.authorization||''),'Bearer '+process.env.CRON_SECRET))return res.status(401).json({error:'Unauthorized'});
 if(process.env.VERCEL_ENV!=='production')return res.status(409).json({status:'preview_disabled'});
 const lane=workerLane(req.url);
 if(!lane)return res.status(400).json({error:'Invalid lane'});
 const oidc=workerIdentity(req);
 if(!oidc||!process.env.SIGNAL_SUPABASE_URL||!process.env.VERCEL_GIT_COMMIT_SHA){console.warn('Signal worker runtime identity unavailable');return res.status(503).json({error:'Worker identity unavailable'});}
 const started=Date.now();
 let sandbox,launched=0,avoided=0,reason='native_retry',nativeDurationMs=0,sandboxStarted=0,sandboxDurationMs=0;
 try{
  const prepared=await prepareWorker(lane,{...process.env,VERCEL_OIDC_TOKEN:oidc});
  nativeDurationMs=prepared.durationMs;
  const remaining=275000-(Date.now()-started);
  if(!shouldLaunchSandbox(prepared,remaining)){
   avoided=1;
   reason=prepared.status==='busy'?'lease_busy':prepared.audioRequired?'audio_deferred_budget':'no_audio_work';
   if(prepared.publicationWork&&Date.now()-started<265000)try{await capturePublicationQuotes(started,{...process.env,VERCEL_OIDC_TOKEN:oidc})}catch{console.warn('Publication snapshot unavailable')}
   return res.status(200).json({status:'complete',lane,reason,sandboxLaunches:0,sandboxAvoided:1,nativeDurationMs,durationMs:Date.now()-started});
  }
  reason='audio_required';
  const audioBudget=Math.floor(remaining/1000)-15;
  const {Sandbox}=await import('@vercel/sandbox');
  sandboxStarted=Date.now();
  sandbox=await Sandbox.create({persistent:false,resources:{vcpus:1},timeout:remaining});
  launched=1;
  await sandbox.writeFiles(await Promise.all(files.map(async path=>({path,content:await readFile(fileURLToPath(new URL('../'+path,import.meta.url)))}))));
  const command=await sandbox.runCommand({cmd:'python3',args:['scripts/signal-worker.py',lane,'audio'],env:{SIGNAL_SUPABASE_URL:process.env.SIGNAL_SUPABASE_URL,SIGNAL_WORKER_OIDC_TOKEN:oidc,SIGNAL_SOURCE_REVISION:process.env.VERCEL_GIT_COMMIT_SHA,SIGNAL_WORKER_BUDGET_SECONDS:String(audioBudget),SIGNAL_SANDBOX_VCPUS:"1"},timeoutMs:Math.max(1000,remaining-5000)});
  if(command.exitCode!==0){console.warn('Signal worker failed',lane,command.exitCode,(await command.stderr()).slice(-1800));return res.status(503).json({status:'retry',lane});}
  const out=await command.stdout();
  console.info('Signal worker',lane,out.slice(-6000));
  if(Date.now()-started<265000)try{await capturePublicationQuotes(started,{...process.env,VERCEL_OIDC_TOKEN:oidc})}catch{console.warn('Publication snapshot unavailable')}
  return res.status(200).json({status:'complete',lane,reason,sandboxLaunches:launched,sandboxAvoided:avoided,nativeDurationMs,durationMs:Date.now()-started});
 }catch(err){console.warn('Signal worker runtime failure',lane,err?.name);return res.status(503).json({status:'retry',lane});}
 finally{
  if(sandbox)try{await sandbox.stop()}catch{console.warn('Signal sandbox will expire automatically')}
  if(sandboxStarted)sandboxDurationMs=Date.now()-sandboxStarted;
  console.info('Signal compute metrics',JSON.stringify({lane,reason,sandboxLaunches:launched,sandboxAvoided:avoided,nativeDurationMs,sandboxDurationMs,durationMs:Date.now()-started}));
 }
}
