import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import '../lib/menu-tray.js';
import '../lib/ui-icons.js';
import teamAssets from '../api/team-assets.js';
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
  constructor(){this.listeners={};this.attrs={};this.focused=0;this.dataset={}}
  addEventListener(k,v){this.listeners[k]=v}setAttribute(k,v){this.attrs[k]=v}removeAttribute(k){delete this.attrs[k]}focus(){this.focused++}
 }
 const button=new Item(),close=new Item(),item=new Item(),dialog=new Item(),doc=new Item();item.dataset.go='today';dialog.open=false;dialog.querySelector=()=>close;dialog.querySelectorAll=()=>[item];dialog.showModal=()=>{dialog.open=true};dialog.close=()=>{dialog.open=false};doc.body={style:{overflow:''}};doc.querySelector=()=>({dataset:{tab:'today'}});doc.defaultView={innerWidth:390,matchMedia:()=>({matches:true})};
 const tray=globalThis.SignalMenuTray.mount({dialog,button,doc});
 button.listeners.click();assert.equal(tray.isOpen(),true);assert.equal(dialog.open,true);assert.equal(button.attrs['aria-expanded'],'true');assert.equal(item.attrs['aria-current'],'page');assert.equal(doc.body.style.overflow,'hidden');
 let prevented=false;dialog.listeners.cancel({preventDefault(){prevented=true}});assert.ok(prevented);assert.equal(dialog.open,false);assert.equal(button.attrs['aria-expanded'],'false');assert.equal(doc.body.style.overflow,'');assert.ok(button.focused);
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
