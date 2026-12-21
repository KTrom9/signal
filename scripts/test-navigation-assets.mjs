import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import '../lib/menu-tray.js';
import '../lib/ui-icons.js';
import teamAssets from '../api/team-assets.js';
test('database personality artwork overrides local portraits and falls back to show covers',()=>{
 const ui=globalThis.SignalUIIcons;
 ui.setIdentityArtwork([{identity_kind:'person',identity_name:'Drew Dinsick',image_kind:'portrait',image_url:'https://example.org/drew.jpg'},{identity_kind:'show',identity_name:'Deep Dive',image_kind:'cover',image_url:'https://example.org/show.jpg'},{identity_kind:'person',identity_name:'Andy Molitor',image_kind:'portrait',image_url:'javascript:alert(1)'}]);
 assert.match(ui.avatar('Drew Dinsick','DD','source-avatar','Deep Dive'),/src="https:\/\/example.org\/drew.jpg".*data-fallback-src="https:\/\/example.org\/show.jpg"/);
 assert.match(ui.avatar('Andy Molitor','AM','source-avatar','Deep Dive'),/src="https:\/\/example.org\/show.jpg"/);
 assert.doesNotMatch(ui.avatar('Andy Molitor','AM','source-avatar','Deep Dive'),/javascript:/);
 ui.setIdentityArtwork([]);
});
test('touch tray accepts deliberate edge-open and left-close gestures, not vertical scroll or controls',()=>{
 const swipe=globalThis.SignalMenuTray.swipeIntent,opts={width:390,mobile:true};
 const start={x:18,y:300,time:100,excluded:false};
 assert.equal(swipe(start,{x:115,y:305,time:350},opts),'open');
 assert.equal(swipe({...start,x:200},{x:100,y:302,time:360},{...opts,open:true}),'close');
 assert.equal(swipe(start,{x:110,y:450,time:350},opts),null);
 assert.equal(swipe({...start,excluded:true},{x:115,y:305,time:350},opts),null);
 assert.equal(swipe({...start,x:100},{x:200,y:305,time:350},opts),null);
 assert.equal(swipe(start,{x:115,y:305,time:350},{...opts,mobile:false}),null);
 const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');assert.match(html,/<\/header><dialog class="signal-menu-tray" id="signalMenu"/);assert.doesNotMatch(html,/class="signal-header-panel" id="signalMenu"/);
});
test('drawer switches modal state, locks scrolling, restores focus and closes via Escape',()=>{
 class Item{
  constructor(){this.listeners={};this.attrs={};this.focused=0;this.dataset={};this.style={setProperty:(k,v)=>{this.style[k]=v},removeProperty:k=>{delete this.style[k]}}}
  addEventListener(k,v){this.listeners[k]=v}setAttribute(k,v){this.attrs[k]=v}removeAttribute(k){delete this.attrs[k]}focus(){this.focused++}
 }
 const button=new Item(),close=new Item(),item=new Item(),dialog=new Item(),doc=new Item();item.dataset.go='today';dialog.open=false;dialog.querySelector=()=>close;dialog.querySelectorAll=()=>[item];dialog.showModal=()=>{dialog.open=true};dialog.close=()=>{dialog.open=false};doc.body={style:{overflow:''}};doc.querySelector=()=>({dataset:{tab:'today'}});doc.defaultView={innerWidth:390,matchMedia:()=>({matches:true})};
 const tray=globalThis.SignalMenuTray.mount({dialog,button,doc});
 button.listeners.click();assert.equal(tray.isOpen(),true);assert.equal(dialog.open,true);assert.equal(button.attrs['aria-expanded'],'true');assert.equal(item.attrs['aria-current'],'page');assert.equal(doc.body.style.overflow,'hidden');
 let prevented=false;dialog.listeners.cancel({preventDefault(){prevented=true}});assert.ok(prevented);assert.equal(dialog.open,false);assert.equal(button.attrs['aria-expanded'],'false');assert.equal(doc.body.style.overflow,'');assert.ok(button.focused);
});
test('drawer previews a finger-tracked swipe, cancels incomplete drags and closes with an inward swipe',()=>{
 class Item{
  constructor(){this.listeners={};this.attrs={};this.dataset={};this.style={setProperty:(k,v)=>{this.style[k]=v},removeProperty:k=>{delete this.style[k]}}}
  addEventListener(k,v){this.listeners[k]=v}setAttribute(k,v){this.attrs[k]=v}removeAttribute(k){delete this.attrs[k]}focus(){}closest(){return null}
 }
 const button=new Item(),close=new Item(),dialog=new Item(),doc=new Item(),win=new Item();
 dialog.open=false;dialog.offsetWidth=300;dialog.querySelector=()=>close;dialog.querySelectorAll=()=>[];dialog.showModal=()=>{dialog.open=true};dialog.close=()=>{dialog.open=false};
 doc.body={style:{overflow:'auto'}};doc.querySelector=()=>null;win.innerWidth=390;doc.defaultView=win;
 const tray=globalThis.SignalMenuTray.mount({dialog,button,doc});
 const touch=(x,y=100)=>({clientX:x,clientY:y,identifier:1});
 const start=(x,y)=>doc.listeners.touchstart({touches:[touch(x,y)],target:doc});
 const move=(x,y)=>{let prevented=false;doc.listeners.touchmove({touches:[touch(x,y)],cancelable:true,preventDefault(){prevented=true}});return prevented};
 const end=(x,y)=>doc.listeners.touchend({changedTouches:[touch(x,y)],cancelable:true,preventDefault(){}});
 start(12);assert.ok(move(35));assert.equal(dialog.open,true);assert.equal(tray.isOpen(),false);assert.equal(dialog.style['--signal-menu-offset'],'-277px');assert.ok(Number(dialog.style['--signal-menu-shade'])>0);
 end(35);assert.equal(dialog.open,false);assert.equal(doc.body.style.overflow,'auto');
 start(12);assert.ok(move(102));assert.equal(dialog.style['--signal-menu-offset'],'-210px');end(102);assert.equal(tray.isOpen(),true);assert.equal(button.attrs['aria-expanded'],'true');assert.equal(dialog.style['--signal-menu-offset'],undefined);
 start(200);assert.ok(move(170));assert.equal(dialog.style['--signal-menu-offset'],'-30px');doc.listeners.touchcancel();assert.equal(tray.isOpen(),true);
 start(200);assert.ok(move(100));end(100);assert.equal(dialog.open,false);assert.equal(doc.body.style.overflow,'auto');
 start(12);assert.equal(move(15,150),false);assert.equal(dialog.open,false);
 button.listeners.click();win.listeners.popstate();assert.equal(tray.isOpen(),false);
 const css=readFileSync(new URL('../lib/signal-reference.css',import.meta.url),'utf8');assert.match(css,/width:min\(300px,88vw\)/);assert.match(css,/data-dragging/);
});
test('team asset registry uses reusable league-scoped records and rejects unsafe or ambiguous data',()=>{
 const ui=globalThis.SignalUIIcons,rows=ui.getBundledTeamAssets(),n=rows.length;
 assert.equal(new Set(rows.map(r=>r.league_group+':'+r.provider_team_id)).size,n);
 assert.ok(n>=190);const bills=rows.find(r=>r.league_group==='nfl'&&r.provider_team_id==='buf');
 assert.equal(ui.setTeamAssets([{...bills,logo_url:'javascript:alert(1)'}]),false);
 assert.equal(ui.setTeamAssets([{...bills,logo_url:'https://a.espncdn.com/i/teamlogos/nfl/500/chi.png'}]),false);
 assert.equal(ui.setTeamAssets([{...bills,asset_policy:'approved_storage',logo_url:'https://fczibzjmsmiwiuiifigb.supabase.co/storage/v1/object/public/team-logos/nfl/buf.png'}]),true);
 assert.match(ui.teamBadge('NFL','Bills'),/storage\/v1\/object\/public\/team-logos\/nfl\/buf.png/);
 assert.equal(ui.team('NHL','BUF').name,'Buffalo Sabres');
 assert.equal(ui.team('NCAAB','North Texas Mean Green').id,'249');
 assert.equal(ui.team('NCAAF','Arizona State Sun Devils').id,'9');
 assert.equal(ui.team('NCAAF','Miami (OH) RedHawks').id,'193');
 assert.equal(ui.team('NCAAF','Western Michigan Broncos').id,'2711');
 assert.equal(ui.setTeamAssets([{...bills,aliases:[...bills.aliases,'Bears']}]),true);
 assert.equal(ui.team('NFL','Bears'),null);
 ui.setTeamAssets(rows);assert.equal(ui.team('NFL','Bears').name,'Chicago Bears');
});
test('team metadata endpoint reads using the publishable key, selects only public fields and caches',async()=>{
 const names=['SIGNAL_SUPABASE_URL','SIGNAL_SUPABASE_PUBLISHABLE_KEY'],original=Object.fromEntries(names.map(n=>[n,process.env[n]])),origFetch=globalThis.fetch;const calls=[];
 const response=()=>({headers:{},setHeader(k,v){this.headers[k]=v},status(n){this.code=n;return this},json(x){this.body=x;return this}});
 try{process.env[names[0]]='https://catalog.example';process.env[names[1]]='sb_publishable_test';globalThis.fetch=async (url,options)=>{calls.push([url,options]);return {ok:true,json:async()=>[{canonical_name:'Example'}]}};
 let res=response();await teamAssets({method:'GET'},res);assert.equal(res.code,200);assert.equal(calls[0][0].pathname,'/rest/v1/team_assets');assert.equal(calls[0][0].searchParams.get('active'),'eq.true');assert.equal(calls[0][1].headers.apikey,'sb_publishable_test');assert.match(res.headers['Cache-Control'],/s-maxage=21600/);assert.deepEqual(res.body,{teams:[{canonical_name:'Example'}]});
 res=response();await teamAssets({method:'POST'},res);assert.equal(res.code,405);assert.equal(calls.length,1);
 globalThis.fetch=async()=>({ok:false});res=response();await teamAssets({method:'GET'},res);assert.equal(res.code,503);assert.equal(res.headers['Cache-Control'],'no-store');
 }finally{globalThis.fetch=origFetch;for(const n of names){if(original[n]===undefined)delete process.env[n];else process.env[n]=original[n]}}
});
