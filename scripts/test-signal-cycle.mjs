import test from 'node:test';
import assert from 'node:assert/strict';
import handler,{workerLane,workerIdentity} from '../api/signal-cycle.js';
test('valid worker lanes only',()=>{assert.equal(workerLane('/api/signal-cycle'),'fresh');assert.equal(workerLane('/api/signal-cycle?lane=archive'),'archive');assert.equal(workerLane('/api/signal-cycle?lane=unexpected'),null)});
test('unauthenticated request cannot launch a sandbox',async()=>{let code;const res={setHeader(){},status(n){code=n;return this},json(){}};await handler({method:'GET',headers:{},url:'/api/signal-cycle'},res);assert.equal(code,401)});

test('Vercel runtime identity comes from the signed request header',()=>{assert.equal(workerIdentity({headers:{'x-vercel-oidc-token':'runtime'}},{VERCEL_OIDC_TOKEN:'build'}),'runtime');assert.equal(workerIdentity({headers:{}},{}),'')});

import {prepareWorker,shouldLaunchSandbox} from '../api/signal-cycle.js';
test('native phase gates sandbox allocation on actual audio and sufficient budget',()=>{
 assert.equal(shouldLaunchSandbox({status:'complete',audioRequired:false},200000),false);
 assert.equal(shouldLaunchSandbox({status:'busy',audioRequired:true},200000),false);
 assert.equal(shouldLaunchSandbox({status:'complete',audioRequired:true},40000),false);
 assert.equal(shouldLaunchSandbox({status:'complete',audioRequired:true},200000),true);
});
test('native phase authenticates only to fixed production route and rejects stale or failed results',async()=>{
 const env={CRON_SECRET:'test-secret',VERCEL_GIT_COMMIT_SHA:'revision'};
 const result=await prepareWorker('fresh',env,async(url,options)=>{
  assert.equal(url,'https://signal.pourcue.com/api/signal-light-worker?lane=fresh');
  assert.equal(options.headers.Authorization,'Bearer test-secret');
  assert.equal(options.redirect,'error');
  return {ok:true,json:async()=>({revision:'revision',status:'complete',audioRequired:false})};
 });
 assert.equal(result.audioRequired,false);
 await assert.rejects(prepareWorker('fresh',env,async()=>({ok:true,json:async()=>({revision:'old',status:'complete',audioRequired:true})})));
 await assert.rejects(prepareWorker('fresh',env,async()=>({ok:false})));
});
