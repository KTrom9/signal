import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {Script} from 'node:vm';
const html=readFileSync('index.html','utf8'),data=JSON.parse(readFileSync('data.json','utf8'));
const a=html.indexOf('const SEED=')+11,b=html.indexOf('; let d=SEED',a);
assert(a>=11&&b>a,'Embedded snapshot absent');
assert.deepEqual(JSON.parse(html.slice(a,b)),data,'Published snapshots diverge');
for(const m of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)){
 if(!m[1].includes('src=')&&(!m[1].includes('type=')||m[1].includes('javascript')))new Script(m[2]);
}
assert.equal(new Set((data.pendingPicks||[]).map(p=>p.id)).size,(data.pendingPicks||[]).length,'Duplicate pending ID');
console.log('Signal release validation: HTML script syntax, synchronized seed and pending IDs passed');
// Bootstrap only the explicitly authorized production commit; never run collection in previews or future builds.
if(process.env.VERCEL_ENV==='production'&&process.env.SIGNAL_SHARP_BOOTSTRAP_SHA&&process.env.VERCEL_GIT_COMMIT_SHA===process.env.SIGNAL_SHARP_BOOTSTRAP_SHA){
 try{
  const {default:collect}=await import('../api/collect-odds.js');
  let code=0;
  const response={setHeader(){},status(n){code=n;return this},json(b){console.log('Signal initial SharpAPI check',JSON.stringify({httpStatus:code,status:b.status||'error',count:b.count??null,tier:b.tier??null,partial:b.partial??null}));return b}};
  await collect({method:'GET',headers:{authorization:'Bearer '+(process.env.CRON_SECRET||'')}},response);
 }catch{console.warn('Initial SharpAPI check unavailable; scheduled collector remains bounded.')}
}
