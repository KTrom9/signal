import test from 'node:test';import assert from 'node:assert/strict';import {cleanPrefs,cookies,pkce,cleanSaved,accountRole,googleAvatar,config,default as handler} from '../api/account.js';
test('validate preference IDs, dedup and reject unauthorized payload fields',()=>{assert.deepEqual(cleanPrefs({version:1,followed:['feed:daily-juice','feed:daily-juice'],disabled:['person:simon-hunter'],user_id:'ignored'}),{version:1,followed:['feed:daily-juice'],disabled:['person:simon-hunter']});assert.throws(()=>cleanPrefs({version:1,followed:['<script>']}));assert.throws(()=>cleanPrefs({version:1,followed:Array(101).fill('feed:daily-juice')}))});
test('PKCE RFC 7636 challenge and cookie decoding',()=>{assert.equal(pkce('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'),'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM');assert.equal(cookies('a=x%20y; b=hello').a,'x y')});

test('saved selections accept only ID and explicit boolean, never caller-supplied owner',()=>{assert.deepEqual(cleanSaved({id:'pick-1',saved:true,user_id:'other'}),{id:'pick-1',saved:true});assert.throws(()=>cleanSaved({id:'',saved:true}));assert.throws(()=>cleanSaved({id:'pick-1',saved:'true'}));assert.throws(()=>cleanSaved({id:'x\n',saved:true}))});
test('administrator role uses protected app metadata only',()=>{assert.equal(accountRole({user_metadata:{signal_role:'admin'}}),'user');assert.equal(accountRole({app_metadata:{signal_role:'admin'}}),'admin');assert.equal(accountRole({app_metadata:{role:'service_role'}}),'user')});
test('account is scoped to the Signal project and uses a publishable key',()=>{assert.equal(config().url,'https://fczibzjmsmiwiuiifigb.supabase.co');assert.ok(config().key.startsWith('sb_publishable_'))});
function response(){return {headers:{},code:null,payload:null,setHeader(k,v){this.headers[k]=v},status(n){this.code=n;return this},json(p){this.payload=p;return this},end(){return this}}}
test('anonymous writes and cross-origin writes rejected',async()=>{for(const action of ['saved','preferences']){let res=response();await handler({method:'POST',query:{action},headers:{origin:'https://signal.pourcue.com'},body:{}},res);assert.equal(res.code,401);res=response();await handler({method:'POST',query:{action},headers:{origin:'https://example.com'},body:{}},res);assert.equal(res.code,403)}});
test('saved signal writes use verified session owner, not submitted owner',async()=>{const orig=globalThis.fetch,uid='11111111-1111-4111-8111-111111111111',calls=[];globalThis.fetch=async(url,opts)=>{calls.push({url:String(url),opts});if(String(url).includes('/auth/v1/user'))return new Response(JSON.stringify({id:uid}),{status:200});if(String(url).includes('/signal_published_picks?'))return new Response(JSON.stringify([{id:'pick-1'}]),{status:200});return new Response(null,{status:201})};try{const res=response();await handler({method:'POST',query:{action:'saved'},headers:{origin:'https://signal.pourcue.com',cookie:'__Secure-signal-access=fake'},body:{id:'pick-1',saved:true,user_id:'other'}},res);assert.equal(res.code,200);assert.deepEqual(JSON.parse(calls.at(-1).opts.body),{user_id:uid,selection_id:'pick-1'});assert.equal(calls.at(-1).opts.headers.Authorization,'Bearer fake')}finally{globalThis.fetch=orig}});

test('profile photos are limited to HTTPS Google image hosts',()=>{assert.equal(googleAvatar({avatar_url:'https://lh3.googleusercontent.com/photo'}),'https://lh3.googleusercontent.com/photo');for(const url of ['http://lh3.googleusercontent.com/x','https://googleusercontent.com.evil.test/x','https://evil.test/x','https://evil@lh3.googleusercontent.com/x','javascript:alert(1)'])assert.equal(googleAvatar({avatar_url:url}),null)});

import {readFileSync} from 'node:fs';import {runInNewContext} from 'node:vm';
test('profile tabs, account avatar and bookmark list render for a signed-in member',async()=>{
 class Node {
  constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.attrs={};this.classList={add(){},toggle(){}};this._text=''}
  set textContent(v){this._text=String(v);this.children=[]}get textContent(){return this._text+this.children.map(x=>x.textContent).join(' ')}
  append(...items){this.children.push(...items)}replaceChildren(...items){this._text='';this.children=items}
  setAttribute(k,v){this.attrs[k]=v}focus(){}
  querySelector(sel){const m=sel.match(/data-profile-view="([^"]+)"/);return m?this.find(n=>n.dataset.profileView===m[1]):null}
  find(fn){if(fn(this))return this;for(const n of this.children){const a=n.find(fn);if(a)return a}return null}
 }
 const ids=Object.fromEntries(['signalAccountButton','signalHeaderAccount','signalAccountStatus','mySignalContent','mySignalLogout','mySignalStatus'].map(x=>[x,new Node('div')]));
 const document={getElementById:id=>ids[id],createElement:tag=>new Node(tag),addEventListener(){}},prefs={version:1,followed:['person:test']};
 const sourceUI={getPreferences:()=>prefs,getGuestPreferences:()=>prefs,setAccountPreferences(){}};
 const ctx={document,window:{addEventListener(){}},location:{assign(){}},URL,fetch:async()=>new Response(JSON.stringify({signedIn:true,googleEnabled:true,userId:'owner',profile:{name:'Test Member',email:'member@example.invalid',role:'user',avatarUrl:'https://lh3.googleusercontent.com/photo'},preferences:prefs,saved:['pick-1']}),{status:200}),SignalSourcePreferences:{list:()=>[{id:'person:test',kind:'person',name:'Test personality',detail:'Test show',active:true}],enabled:(p,s)=>p.followed.includes(s.id)}};
 runInNewContext(readFileSync(new URL('../lib/account-ui.js',import.meta.url),'utf8'),ctx);
 ctx.mountSignalAccount(sourceUI,{getData:()=>({history:[{id:'pick-1',selection:'Example selection',source:'Test show',result:'Win'}]}),redraw(){},navigate(){}});
 await new Promise(resolve=>setImmediate(resolve));
 const root=ids.mySignalContent;assert.equal(ids.signalHeaderAccount.attrs['aria-label'],'My profile');assert.match(root.textContent,/Test Member/);assert.match(root.textContent,/Test personality/);assert.equal(ids.mySignalLogout.hidden,true);
 root.find(n=>n.dataset.profileView==='saved').onclick();assert.match(root.textContent,/Example selection/);assert.ok(!root.textContent.includes('Test personality'));
 root.find(n=>n.dataset.profileView==='account').onclick();assert.match(root.textContent,/Google account/);assert.equal(ids.mySignalLogout.hidden,false);
});
