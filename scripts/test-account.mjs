import test from 'node:test';import assert from 'node:assert/strict';import {cleanPrefs,cookies,pkce,cleanSaved,accountRole,accountProfile,config,default as handler} from '../api/account.js';
test('validate preference IDs, dedup and reject unauthorized payload fields',()=>{assert.deepEqual(cleanPrefs({version:1,followed:['feed:daily-juice','feed:daily-juice'],disabled:['person:simon-hunter'],user_id:'ignored'}),{version:1,followed:['feed:daily-juice'],disabled:['person:simon-hunter']});assert.throws(()=>cleanPrefs({version:1,followed:['<script>']}));assert.throws(()=>cleanPrefs({version:1,followed:Array(101).fill('feed:daily-juice')}))});
test('PKCE RFC 7636 challenge and cookie decoding',()=>{assert.equal(pkce('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'),'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM');assert.equal(cookies('a=x%20y; b=hello').a,'x y')});

test('saved selections accept only ID and explicit boolean, never caller-supplied owner',()=>{assert.deepEqual(cleanSaved({id:'pick-1',saved:true,user_id:'other'}),{id:'pick-1',saved:true});assert.throws(()=>cleanSaved({id:'',saved:true}));assert.throws(()=>cleanSaved({id:'pick-1',saved:'true'}));assert.throws(()=>cleanSaved({id:'x\n',saved:true}))});
test('administrator role uses protected app metadata only',()=>{assert.equal(accountRole({user_metadata:{signal_role:'admin'}}),'user');assert.equal(accountRole({app_metadata:{signal_role:'admin'}}),'admin');assert.equal(accountRole({app_metadata:{role:'service_role'}}),'user')});
test('Google profile metadata supplies a canonical safe account identity',()=>{
 const user={email:'person@example.com',user_metadata:{full_name:'Person Name',avatar_url:'https://lh3.googleusercontent.com/a/profile',picture:'https://example.com/ignored.png'},app_metadata:{provider:'google',signal_role:'admin'},identities:[{provider:'google'}]};
 assert.deepEqual(accountProfile(user),{name:'Person Name',email:'person@example.com',avatarUrl:'https://lh3.googleusercontent.com/a/profile',provider:'google',role:'admin'});
 assert.deepEqual(accountProfile({email:'fallback@example.com',user_metadata:{name:'Fallback',avatar_url:'javascript:alert(1)',picture:'https://example.com/picture.png'},identities:[]}),{name:'Fallback',email:'fallback@example.com',avatarUrl:'https://example.com/picture.png',provider:'email',role:'user'});
});
test('account is scoped to the Signal project and uses a publishable key',()=>{assert.equal(config().url,'https://fczibzjmsmiwiuiifigb.supabase.co');assert.ok(config().key.startsWith('sb_publishable_'))});
function response(){return {headers:{},code:null,payload:null,setHeader(k,v){this.headers[k]=v},status(n){this.code=n;return this},json(p){this.payload=p;return this},end(){return this}}}
test('anonymous writes and cross-origin writes rejected',async()=>{for(const action of ['saved','preferences']){let res=response();await handler({method:'POST',query:{action},headers:{origin:'https://signal.pourcue.com'},body:{}},res);assert.equal(res.code,401);res=response();await handler({method:'POST',query:{action},headers:{origin:'https://example.com'},body:{}},res);assert.equal(res.code,403)}});
test('saved signal writes use verified session owner, not submitted owner',async()=>{const orig=globalThis.fetch,uid='11111111-1111-4111-8111-111111111111',calls=[];globalThis.fetch=async(url,opts)=>{calls.push({url:String(url),opts});if(String(url).includes('/auth/v1/user'))return new Response(JSON.stringify({id:uid}),{status:200});if(String(url).includes('/signal_published_picks?'))return new Response(JSON.stringify([{id:'pick-1'}]),{status:200});return new Response(null,{status:201})};try{const res=response();await handler({method:'POST',query:{action:'saved'},headers:{origin:'https://signal.pourcue.com',cookie:'__Secure-signal-access=fake'},body:{id:'pick-1',saved:true,user_id:'other'}},res);assert.equal(res.code,200);assert.deepEqual(JSON.parse(calls.at(-1).opts.body),{user_id:uid,selection_id:'pick-1'});assert.equal(calls.at(-1).opts.headers.Authorization,'Bearer fake')}finally{globalThis.fetch=orig}});

test('market history rejects anonymous and non-admin requests before reading history',async()=>{
 const original=globalThis.fetch;
 try{
  let res=response();await handler({method:'GET',query:{action:'market-history'},headers:{}},res);assert.equal(res.code,403);
  globalThis.fetch=async()=>new Response(JSON.stringify({id:'11111111-1111-4111-8111-111111111111',user_metadata:{signal_role:'admin'}}),{status:200});
  res=response();await handler({method:'GET',query:{action:'market-history'},headers:{cookie:'__Secure-signal-access=fake'}},res);assert.equal(res.code,403);assert.match(res.headers['Cache-Control'],/private, no-store/);
 }finally{globalThis.fetch=original}
});


test('shared link endpoint rejects anonymous and non-admin requests before provider usage',async()=>{
 const original=globalThis.fetch;
 try{
  const req={method:'POST',query:{action:'potd-link'},headers:{origin:'https://signal.pourcue.com'},body:{eventId:'e1'}};
  let res=response();await handler(req,res);assert.equal(res.code,403);
  let calls=0;globalThis.fetch=async(url)=>{calls++;assert.match(String(url),/auth\/v1\/user/);return new Response(JSON.stringify({id:'11111111-1111-4111-8111-111111111111',user_metadata:{signal_role:'admin'}}),{status:200})};
  res=response();await handler({...req,headers:{...req.headers,cookie:'__Secure-signal-access=fake'}},res);assert.equal(res.code,403);assert.equal(calls,1);
 }finally{globalThis.fetch=original}
});
