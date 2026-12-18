import test from 'node:test';
import assert from 'node:assert/strict';
import handler,{workerLane,workerIdentity} from '../api/signal-cycle.js';
test('valid worker lanes only',()=>{assert.equal(workerLane('/api/signal-cycle'),'fresh');assert.equal(workerLane('/api/signal-cycle?lane=archive'),'archive');assert.equal(workerLane('/api/signal-cycle?lane=unexpected'),null)});
test('unauthenticated request cannot launch a sandbox',async()=>{let code;const res={setHeader(){},status(n){code=n;return this},json(){}};await handler({method:'GET',headers:{},url:'/api/signal-cycle'},res);assert.equal(code,401)});

test('Vercel runtime identity comes from the signed request header',()=>{assert.equal(workerIdentity({headers:{'x-vercel-oidc-token':'runtime'}},{VERCEL_OIDC_TOKEN:'build'}),'runtime');assert.equal(workerIdentity({headers:{}},{}),'')});
