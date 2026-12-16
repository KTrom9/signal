// Account UI: authenticated preferences and bookmarks are server-owned; guest filters remain local.
globalThis.mountSignalAccount=function(sourceUI,{getData,redraw,navigate}){
 const $=id=>document.getElementById(id),button=$('signalAccountButton'),header=$('signalHeaderAccount'),status=$('signalAccountStatus'),root=$('mySignalContent');
 let user=null,profile=null,saved=new Set(),enabled=false,loaded=false,queued=Promise.resolve(),version=0,busy=new Set();
 const get=async(action,body)=>{const r=await fetch('/api/account?action='+action,{method:body===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});if(!r.ok)throw Error('Account request failed');return r.json()};
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
 const action=(text,fn)=>{const b=el('button',text,'btn');b.type='button';b.onclick=fn;return b};
 const say=text=>{status.textContent=text;$('mySignalStatus').textContent=text};
 const login=()=>location.assign('/api/account?action=login');
 function render(){
  header.textContent=user?'My Signal':'Sign in';header.disabled=!loaded||(!user&&!enabled);button.textContent=user?'Sign out':'Continue with Google';button.hidden=!user&&!enabled;$('mySignalLogout').hidden=!user;
  root.replaceChildren();if(!user){root.append(el('h2','Make Signal yours'),el('p','Sign in to synchronize your follows and saved signals across devices.','muted'));if(enabled)root.append(action('Continue with Google',login));return}
  root.append(el('h2',profile?.name||'Signal member'),el('small',profile?.email||''),el('p','Account · '+(profile?.role==='admin'?'Administrator':'Member'),'muted'));
  const data=getData(),model=globalThis.SignalSourcePreferences,prefs=sourceUI.getPreferences(),all=model.list(data),followed=all.filter(s=>model.enabled(prefs,s));
  root.append(el('h2','Following · '+followed.length),action('Manage sources',()=>navigate('sources')));
  for(const s of all.filter(x=>x.kind!=='person'||model.enabled(prefs,x))){const row=el('div',undefined,'split row');row.append(el('span',s.name),action(model.enabled(prefs,s)?'Following':'Follow',()=>{const p=model.setEnabled(sourceUI.getPreferences(),s,!model.enabled(sourceUI.getPreferences(),s));sourceUI.setAccountPreferences(p);save(p);render()}));root.append(row)}
  root.append(el('h2','Saved signals · '+saved.size));const byId=new Map([...(data.pendingPicks||[]),...(data.history||[])].map(x=>[x.id,x]));
  if(!saved.size)root.append(el('p','Save a signal from Today or Results to find it here.','muted'));
  for(const id of saved){const x=byId.get(id),row=el('div',undefined,'split row'),details=el('div');details.append(el('b',x?.selection||'Saved signal'),el('p',x?[x.source,x.handicapper,x.sport,x.result||'Pending'].filter(Boolean).join(' · '):'Not in the current published snapshot.','muted'));row.append(details,action('Remove',()=>toggle(id)));root.append(row)}
 }
 async function init(){try{const s=await get('session');enabled=s.googleEnabled===true;if(s.signedIn){user=s.userId;profile=s.profile;saved=new Set(s.saved||[]);const prefs=s.preferences||sourceUI.getGuestPreferences();sourceUI.setAccountPreferences(prefs);say('Preferences synchronized to your account.');if(!s.preferences)save(prefs)}else{sourceUI.setAccountPreferences(null);say(enabled?'Sign in to sync your preferences across devices.':'Google sign-in setup pending.')} }catch{say('Account temporarily unavailable. Device preferences still work.')}finally{loaded=true;render();redraw()}}
 function save(prefs){if(!user)return;const id=user,n=++version;queued=queued.catch(()=>{}).then(async()=>{if(user!==id||n!==version)return;try{await get('preferences',prefs);if(user===id&&n===version)say('Preferences synced to your account.')}catch{if(user===id)say('Could not sync preferences. Try again.')}});render()}
 async function toggle(id){if(!user){if(enabled)login();else say('Sign in is temporarily unavailable.');return}if(busy.has(id))return;busy.add(id);const owner=user,want=!saved.has(id);try{const r=await get('saved',{id,saved:want});if(user!==owner)return;if(r.saved)saved.add(id);else saved.delete(id);say(r.saved?'Signal saved.':'Signal removed.')}catch{say('Could not update saved signal. Please try again.')}finally{busy.delete(id);render();redraw()}}
 async function logout(){if(!user){if(enabled)login();return}button.disabled=true;try{await queued;await get('logout',{});user=null;profile=null;saved.clear();version++;sourceUI.setAccountPreferences(null);say('Signed out. Device preferences restored.')}catch{say('Sign-out unavailable. Try again.')}finally{button.disabled=false;render();redraw()}}
 button.onclick=logout;header.onclick=()=>user?navigate('mysignal'):login();$('mySignalLogout').onclick=logout;
 document.addEventListener('click',ev=>{const b=ev.target.closest('[data-save-signal]');if(b)toggle(b.dataset.saveSignal)});
 window.addEventListener('focus',()=>{if(user&&!busy.size)queued.then(async()=>{const owner=user,n=version;try{const s=await get('session');if(user!==owner||version!==n)return;if(s.signedIn&&s.userId===owner){profile=s.profile;saved=new Set(s.saved||[]);if(s.preferences)sourceUI.setAccountPreferences(s.preferences)}else{user=null;profile=null;saved.clear();sourceUI.setAccountPreferences(null)}render();redraw()}catch{}})});
 init();return {save,render,isSaved:id=>saved.has(id),canSave:()=>!!user||enabled};
};
