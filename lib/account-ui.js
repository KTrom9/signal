// Account UI: authenticated preferences and bookmarks are server-owned; guest filters remain local.
globalThis.mountSignalAccount=function(sourceUI,{getData,redraw,navigate}){
 const $=id=>document.getElementById(id),button=$('signalAccountButton'),header=$('signalHeaderAccount'),status=$('signalAccountStatus'),root=$('mySignalContent'),logoutButton=$('mySignalLogout');
 let user=null,profile=null,saved=new Set(),enabled=false,loaded=false,queued=Promise.resolve(),version=0,busy=new Set();
 const get=async(action,body)=>{const r=await fetch('/api/account?action='+action,{method:body===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});if(!r.ok){const detail=action==='source-onboarding'?await r.json().catch(()=>({})):{};throw Error(detail.error||'Account request failed')}return r.json()};
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
 const action=(text,fn,cls='btn')=>{const b=el('button',text,cls);b.type='button';b.onclick=fn;return b};
 const say=text=>{status.textContent=text;$('mySignalStatus').textContent=text};
 const login=()=>location.assign('/api/account?action=login');
 const providerName=provider=>provider==='google'?'Google':provider&&provider!=='email'?provider.charAt(0).toUpperCase()+provider.slice(1):'Email';
 const safeAvatar=value=>{if(typeof value!=='string')return '';try{const url=new URL(value);return url.protocol==='https:'&&!url.username&&!url.password?url.href:''}catch{return ''}};
 const initials=name=>String(name||'SignalCue member').trim().split(/\s+/).slice(0,2).map(part=>part[0]||'').join('').toUpperCase()||'S';
 const avatar=(person,cls='signal-profile-avatar')=>{
  const wrap=el('span',undefined,cls),fallback=el('span',initials(person?.name),'signal-profile-initials');
  fallback.setAttribute('aria-hidden','true');wrap.append(fallback);wrap.setAttribute('role','img');wrap.setAttribute('aria-label',person?.name?person.name+' profile photo':'Signal profile');
  const src=safeAvatar(person?.avatarUrl);if(src){const img=el('img');img.src=src;img.alt='';img.referrerPolicy='no-referrer';img.decoding='async';img.onerror=()=>{img.hidden=true};wrap.append(img)}return wrap
 };
 const googleIcon=()=>{
  const icon=el('span',undefined,'signal-provider-icon');icon.setAttribute('aria-hidden','true');
  icon.innerHTML='<svg viewBox="0 0 18 18" width="16" height="16"><path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.26-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.91c1.7-1.57 2.69-3.88 2.69-6.62z"/><path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.91-2.26c-.8.54-1.84.86-3.05.86-2.35 0-4.34-1.58-5.06-3.71H.96v2.33A9 9 0 0 0 9 18z"/><path fill="#FBBC05" d="M3.94 10.71A5.4 5.4 0 0 1 3.66 9c0-.59.1-1.16.28-1.71V4.96H.96A9 9 0 0 0 0 9c0 1.45.35 2.82.96 4.04l2.98-2.33z"/><path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.34l2.58-2.58A8.65 8.65 0 0 0 9 0 9 9 0 0 0 .96 4.96l2.98 2.33C4.66 5.16 6.65 3.58 9 3.58z"/></svg>';
  return icon
 };
 function followingCount(){
  const prefs=sourceUI.getPreferences?.()||{followed:[]},people=globalThis.SignalSourcePreferences?.list?.(getData())||[];
  return people.filter(person=>person.kind==='person'&&globalThis.SignalSourcePreferences?.enabled?.(prefs,person)).length
 }
 let headerIdentity=null;

 function renderAdmin(){
  const adminRoot=$('signalAdminContent');
  const adminMenu=$('signalAdminMenu');
  if(!adminRoot||!adminMenu)return;

  const allowed=!!user&&profile?.role==='admin';
  adminMenu.hidden=!allowed;

  if(!allowed){
   adminRoot.replaceChildren();
   if(globalThis.location?.hash==='#admin'){
    if(loaded)navigate('today');
    else adminRoot.append(el('p','Checking account…'));
   }
   return;
  }

  if(adminRoot.childElementCount)return;

  if(profile?.role==='admin'){
   const panel=el('section',undefined,
    'signal-profile-card');
   const head=el('div',undefined,
    'signal-profile-section-title');

   head.append(el('h3','Intelligence Sources'));
   panel.append(head);

   const source=el('input');
   source.type='text';
   source.placeholder='Paste YouTube or RSS link';
   source.maxLength=500;
   source.setAttribute('aria-label','Intelligence source');
   source.style.width='100%';
   source.style.boxSizing='border-box';
   source.style.padding='12px';
   source.style.marginBottom='12px';

   const message=el('p','');
   const jobs=el('div');
   const pastJobs=el('details',undefined,'signal-profile-card');
   const historySummary=el('summary','Onboarding history (0)');
   historySummary.style.cursor='pointer';
   const historyJobs=el('div');
   pastJobs.append(historySummary,historyJobs);

   const stages=[
    ['official_channel','Source identified'],
    ['discovery_configured','Discovery configured'],
    ['history_discovered','Historical episodes discovered'],
    ['episodes_processed','Episodes processed'],
    ['bets_extracted','Genuine bets extracted'],
    ['duplicates_eliminated','Duplicates eliminated'],
    ['historical_graded','Historical bets graded'],
    ['upcoming_published','Upcoming bets published'],
    ['recents_published','Settled bets in Recents'],
    ['profiles_populated','Handicapper profiles populated'],
    ['storage_cleaned','Temporary files removed'],
    ['monitoring_enabled','15-minute monitoring enabled']
   ];

   let refreshingJobs=false,activeJobs=false;
   async function refreshJobs(){
    if(refreshingJobs)return;
    refreshingJobs=true;
    try{
     const data=await get('source-onboarding');
     activeJobs=data.some(job=>job.status==='queued'||job.status==='running');
     jobs.replaceChildren();
     historyJobs.replaceChildren();
     let historyCount=0;

     for(const job of data){
      const archived=job.status==='complete'||job.status==='paused';
      const card=el('section',undefined,
       'signal-profile-card');

      const counts=job.counts||{};
      if(counts.attention)card.append(el('p',counts.attention));
      const discovered=Number(counts.episodes_discovered)||0;
      const processed=Number(counts.episodes_processed)||0;
      const audioReady=Number(counts.audio_available)||0;
      const partialSeconds=Number(counts.partial_audio_seconds)||0;
      const name=job.resolved_source?.feeds?.[0]?.display_name||job.resolved_source?.name||job.source;
      const jobLabel=job.status==='complete'?'Complete':job.status==='paused'?'Paused':counts.attention?'Review needed':job.status;

      card.append(
       el('h3',name),
       el('p',jobLabel+' · '+processed+' of '+discovered+' discovered episodes processed')
      );

      const links=[['Submitted source',job.source],...(job.resolved_source?.feeds||[]).flatMap(f=>[[f.config?.retrieval_type==='youtube_playlist'?'YouTube playlist':'RSS feed',f.feed_url],['YouTube',f.config?.youtube_url],...(f.config?.rss_fallback_urls||[]).map(url=>['Publisher audio feed',url])])];
      const seen=new Set();
      for(const [label,url] of links){
       try{
        const parsed=new URL(url);
        if(parsed.protocol!=='https:'||seen.has(parsed.href))continue;
        seen.add(parsed.href);
        const link=el('a',label);
        link.href=parsed.href;link.target='_blank';link.rel='noopener noreferrer';
        link.style.display='block';card.append(link);
       }catch{}
      }
      const progress=el('progress');
      progress.max=Math.max(1,discovered);
      progress.value=Math.min(processed,discovered);
      progress.style.width='100%';
      progress.setAttribute('aria-label','Discovered episodes processed');
      card.append(progress);
      card.append(
       el('p','Discovered: '+discovered+' · Processed: '+processed),
       el('p','Bets published: '+(counts.bets_published||0)+' · Handicappers: '+(counts.handicappers||0))
      );
      if(counts.audio_available!==undefined)
       card.append(el('p','Audio available: '+audioReady+' / '+discovered));
      if(partialSeconds>0)
       card.append(el('p','Audio in progress: '+Math.floor(partialSeconds/60)+'m '+(partialSeconds%60)+'s'+(counts.partial_audio_title?' · '+counts.partial_audio_title:'')));
      if(job.updated_at){
       const observed=new Date(job.updated_at);
       if(Number.isFinite(observed.getTime()))card.append(el('small','Last worker update: '+observed.toLocaleString()));
      }

      for(const [key,label] of stages){
       const stage=job.stages?.[key]||{};
       const status=stage.status||'pending';
       const mark={
        complete:'✓',
        failed:'!',
        running:'↻',
        skipped:'–',
        pending:'○'
       }[status]||'○';

       const row=el('div',mark+' '+label);
       row.style.padding='6px 0';
       row.style.fontSize='13px';
       if(status==='complete')
        row.style.color='#76c997';
       if(status==='failed')
        row.style.color='#e87878';
       card.append(row);

       if(stage.error)
        card.append(el('small',stage.error));
      }

      if(job.last_error)
       card.append(el('p',job.last_error));

      if(job.status==='needs_retry'){
       const retry=action('Retry',async()=>{
        retry.disabled=true;
        try{
         await get('source-onboarding',{
          retry_id:job.id
         });
         await refreshJobs();
        }catch{
         message.textContent='Unable to retry source.';
        }finally{
         retry.disabled=false;
        }
       },'btn signal-profile-link');
       card.append(retry);
      }

      if(archived){historyJobs.append(card);historyCount++;}
      else jobs.append(card);
     }
     historySummary.textContent='Onboarding history ('+historyCount+')';
     pastJobs.hidden=historyCount===0;
    }catch{
     message.textContent='Unable to load onboarding status.';
    }finally{
     refreshingJobs=false;
    }
   }

   const start=action('Start Onboarding',async()=>{
    if(!source.value.trim()){
     message.textContent='Enter a source first.';
     return;
    }

    start.disabled=true;
    message.textContent='Submitting source…';

    try{
     await get('source-onboarding',{
      source:source.value.trim(),
      history_days:7,
      discover_rss:true,
      grade_history:true
     });
     source.value='';
     message.textContent='Source queued.';
     await refreshJobs();
    }catch(error){
     message.textContent=error.message||'Unable to queue source.';
    }finally{
     start.disabled=false;
    }
   },'btn signal-profile-link');

   panel.append(
    source,
    el('p','✓ Seven-day historical import'),
    el('p','✓ Continuous discovery'),
    el('p','✓ Automatic storage cleanup'),
    start,
    action('Refresh status',refreshJobs,
     'btn signal-profile-link'),
    message,
    jobs,
    pastJobs
   );

   adminRoot.append(panel);
   refreshJobs();
   const poll=setInterval(()=>{
    if(!panel.isConnected){clearInterval(poll);return;}
    if(activeJobs&&location.hash==='#admin'&&!document.hidden)refreshJobs();
   },60000);
  }


 }

 function render(){
  renderAdmin();
  header.disabled=!loaded;header.setAttribute('aria-label','Open account menu');
  const identityKey=JSON.stringify([user,profile?.name,safeAvatar(profile?.avatarUrl)]);
  if(headerIdentity!==identityKey){headerIdentity=identityKey;header.replaceChildren();if(user)header.append(avatar(profile,'signal-header-avatar'));else header.textContent='Account';}
  button.replaceChildren();if(!user)button.append(googleIcon());button.append(el('span',user?'My SignalCue profile':'Sign in with Google'));button.hidden=!user&&!enabled;logoutButton.hidden=!user;
  root.replaceChildren();
  if(!user){
   const guest=el('div',undefined,'signal-account-guest'),mark=el('img',undefined,'signal-account-mark');mark.src='/icons/brand/premium-horizontal.webp';mark.alt='SignalCue';mark.width=346;mark.height=85;
   guest.append(mark,el('span','Your account','signal-profile-kicker'),el('h2','Make SignalCue yours'),el('p',enabled?'Sign in with Google to sync followed personalities and saved Signals across devices.':'Google sign-in is temporarily unavailable. Your on-device preferences still work.'));
   if(enabled){const connect=action('',login,'btn signal-google-button');connect.append(googleIcon(),el('span','Continue with Google'));guest.append(connect)}root.append(guest);return
  }
  const hero=el('section',undefined,'signal-account-hero'),identity=el('div',undefined,'signal-account-identity'),provider=el('span',undefined,'signal-account-provider');
  if(profile?.provider==='google')provider.append(googleIcon());provider.append(document.createTextNode?document.createTextNode(providerName(profile?.provider)):el('span',providerName(profile?.provider)));
  identity.append(el('span','Your profile','signal-profile-kicker'),el('h2',profile?.name||'SignalCue member'),el('small',profile?.email||'SignalCue account'),provider);hero.append(avatar(profile),identity);
  const stats=el('div',undefined,'signal-profile-stats');
  for(const [label,value] of [['Following personalities',String(followingCount())],['Saved Signals',String(saved.size)]]){const stat=el('div');stat.append(el('strong',value),el('small',label));stats.append(stat)}
  const account=el('section',undefined,'signal-profile-card'),heading=el('div',undefined,'signal-profile-section-title');heading.append(el('h3','Account information'));
  const rows=el('dl',undefined,'signal-profile-details'),role=profile?.role==='admin'?'Administrator':'Member';
  for(const [label,value] of [['Connected account',providerName(profile?.provider)],['Account access',role],['Sync','Enabled across your signed-in devices']]){const group=el('div');group.append(el('dt',label),el('dd',value));rows.append(group)}
  account.append(heading,rows);
  const settings=el('section',undefined,'signal-profile-card signal-profile-settings'),settingsHead=el('div',undefined,'signal-profile-section-title');settingsHead.append(el('h3','Following'),el('p','Manage the personalities that shape your personal Signal views.'));
  settingsHead.append(action('Manage following',()=>navigate('sources'),'btn signal-profile-link'));settings.append(settingsHead);
  const footer=el('footer',undefined,'signal-profile-footer'),brand=el('img',undefined,'signal-profile-brand');brand.src='/icons/brand/flat-horizontal.webp';brand.alt='SignalCue Sports Intelligence';brand.width=312;brand.height=72;
  footer.append(brand,el('small','Version 0.2.0'));

  root.append(hero,stats,account,settings);

  root.append(footer)

 }
 async function init(){try{const s=await get('session');enabled=s.googleEnabled===true;if(s.signedIn){user=s.userId;profile=s.profile;saved=new Set(s.saved||[]);const prefs=s.preferences||sourceUI.getGuestPreferences();sourceUI.setAccountPreferences(prefs);say('Preferences synchronized to your account.');if(!s.preferences)save(prefs)}else{sourceUI.setAccountPreferences(null);say(enabled?'Sign in to sync your preferences across devices.':'Google sign-in setup pending.')} }catch{say('Account temporarily unavailable. Device preferences still work.')}finally{loaded=true;render();redraw()}}
 function save(prefs){if(!user)return;const id=user,n=++version;queued=queued.catch(()=>{}).then(async()=>{if(user!==id||n!==version)return;try{await get('preferences',prefs);if(user===id&&n===version)say('Preferences synced to your account.')}catch{if(user===id)say('Could not sync preferences. Try again.')}});render()}
 async function toggle(id){if(!user){if(enabled)login();else say('Sign in is temporarily unavailable.');return}if(busy.has(id))return;busy.add(id);const owner=user,want=!saved.has(id);try{const r=await get('saved',{id,saved:want});if(user!==owner)return;if(r.saved)saved.add(id);else saved.delete(id);say(r.saved?'Signal saved.':'Signal removed.')}catch{say('Could not update saved signal. Please try again.')}finally{busy.delete(id);render();redraw()}}
 async function logout(){if(!user){if(enabled)login();return}button.disabled=true;logoutButton.disabled=true;try{await queued;await get('logout',{});user=null;profile=null;saved.clear();version++;sourceUI.setAccountPreferences(null);say('Signed out. Device preferences restored.')}catch{say('Sign-out unavailable. Try again.')}finally{button.disabled=false;logoutButton.disabled=false;render();redraw()}}
 button.onclick=()=>{if(user){$('signalAccountMenu').hidden=true;header.setAttribute('aria-expanded','false');navigate('mysignal')}else login()};logoutButton.onclick=logout;
 document.addEventListener('click',ev=>{const b=ev.target.closest('[data-save-signal]');if(b)toggle(b.dataset.saveSignal)});
 window.addEventListener('focus',()=>{if(user&&!busy.size)queued.then(async()=>{const owner=user,n=version;try{const s=await get('session');if(user!==owner||version!==n)return;if(s.signedIn&&s.userId===owner){profile=s.profile;saved=new Set(s.saved||[]);if(s.preferences)sourceUI.setAccountPreferences(s.preferences)}else{user=null;profile=null;saved.clear();sourceUI.setAccountPreferences(null)}render();redraw()}catch{}})});
 init();return {save,render,isSaved:id=>saved.has(id),canSave:()=>!!user||enabled,adminId:()=>profile?.role==='admin'?user:null,marketHistory:()=>get('market-history')};
};
