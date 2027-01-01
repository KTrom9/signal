// Signal account API. Supabase Auth PKCE; user tokens are only in secure HttpOnly cookies.
import {randomBytes,createHash} from 'node:crypto';
const ORIGIN='https://signal.pourcue.com', CALLBACK=ORIGIN+'/api/account?action=callback';
const names={verifier:'__Secure-signal-pkce',access:'__Secure-signal-access',refresh:'__Secure-signal-refresh'};
const cookie=(n,v,age)=>n+'='+encodeURIComponent(v)+'; Path=/api/account; Max-Age='+age+'; HttpOnly; Secure; SameSite=Lax';
export function cookies(raw=''){const out={};for(const item of raw.split(';')){const i=item.indexOf('=');if(i>0){try{out[item.slice(0,i).trim()]=decodeURIComponent(item.slice(i+1).trim())}catch{}}}return out}
export function cleanPrefs(p){if(!p||p.version!==1||!Array.isArray(p.followed)||p.followed.length>100||!Array.isArray(p.disabled??[])||(p.disabled??[]).length>100)throw Error('Invalid preferences');const list=a=>[...new Set(a.map(x=>{if(typeof x!=='string'||!/^((feed|person):)[a-zA-Z0-9 ._-]{1,150}$/.test(x))throw Error('Invalid source');return x}))];return {version:1,followed:list(p.followed),disabled:list(p.disabled??[])}}
export function pkce(verifier){return createHash('sha256').update(verifier).digest('base64url')}
// Project-scoped publishable key is intentionally public, never a service credential.
const PUBLIC_URL='https://fczibzjmsmiwiuiifigb.supabase.co', PUBLIC_KEY="sb_publishable_1WTC0cYy6KUv37RNf1bAnQ_1W7vOfiC";
export function config(){const raw=process.env.SIGNAL_SUPABASE_URL?.trim().replace(/\/$/,'');const supplied=process.env.SIGNAL_SUPABASE_PUBLISHABLE_KEY?.trim();if(raw&&raw!==PUBLIC_URL)console.warn('signal_account_url_configuration_mismatch');if(supplied&&supplied!==PUBLIC_KEY)console.warn('signal_account_using_verified_public_key');return {url:PUBLIC_URL,key:PUBLIC_KEY}}
export function cleanSaved(body){if(!body||typeof body.id!=='string'||!body.id.length||body.id.length>200||/[\x00-\x1f\x7f]/.test(body.id)||typeof body.saved!=='boolean')throw Error('Invalid selection');return {id:body.id,saved:body.saved}}
export function accountRole(user){return user?.app_metadata?.signal_role==='admin'?'admin':'user'}
export function accountProfile(user){
 const metadata=user?.user_metadata||{},identities=Array.isArray(user?.identities)?user.identities:[];
 const avatar=[metadata.avatar_url,metadata.picture].find(value=>{if(typeof value!=='string')return false;try{const url=new URL(value);return url.protocol==='https:'&&!url.username&&!url.password}catch{return false}});
 const provider=identities.find(identity=>identity?.provider)?.provider||user?.app_metadata?.provider||'email';
 return {name:String(metadata.full_name||metadata.name||user?.email||'Signal member').slice(0,150),email:String(user?.email||metadata.email||'').slice(0,254),avatarUrl:avatar||'',provider:String(provider).slice(0,40),role:accountRole(user)};
}

async function request(cfg,path,{token,method='GET',body,headers={}}={}){const h={apikey:cfg.key,Accept:'application/json',...headers};if(token)h.Authorization='Bearer '+token;else if(cfg.key.startsWith('eyJ'))h.Authorization='Bearer '+cfg.key;if(body!==undefined)h['Content-Type']='application/json';return fetch(cfg.url+path,{method,headers:h,body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(8000),redirect:'error'})}
function writeSession(res,session){if(typeof session.access_token!=='string'||typeof session.refresh_token!=='string')throw Error('Invalid session');res.setHeader('Set-Cookie',[cookie(names.access,session.access_token,86400),cookie(names.refresh,session.refresh_token,2592000),cookie(names.verifier,'',0)])}
function clearSession(res){res.setHeader('Set-Cookie',Object.values(names).map(n=>cookie(n,'',0)))}
const redirect=(res,path)=>{res.setHeader('Location',path);return res.status(303).end()};
async function googleEnabled(cfg){const r=await request(cfg,'/auth/v1/settings');if(!r.ok){console.warn('signal_account_provider_settings_failed',{status:r.status});throw Error('Auth unavailable')}return (await r.json()).external?.google===true}
async function auth(cfg,c,res){let token=c[names.access];const refresh=c[names.refresh];let u=token?await request(cfg,'/auth/v1/user',{token}):null;if((!u||u.status===401||u.status===403)&&refresh){const rr=await request(cfg,'/auth/v1/token?grant_type=refresh_token',{method:'POST',body:{refresh_token:refresh}});if(rr.ok){const s=await rr.json();writeSession(res,s);token=s.access_token;u=await request(cfg,'/auth/v1/user',{token})}else if(rr.status===400||rr.status===401){clearSession(res);return null}else throw Error('Auth unavailable')}if(!u)return null;if(u.status===401||u.status===403){clearSession(res);return null}if(!u.ok)throw Error('Auth unavailable');const user=await u.json();if(typeof user.id!=='string'||!/^([0-9a-f-]{36})$/i.test(user.id))throw Error('Invalid user');return {user,token}}
export default async function handler(req,res){
 res.setHeader('Cache-Control','private, no-store, max-age=0');res.setHeader('Vary','Cookie');res.setHeader('Referrer-Policy','no-referrer');
 const action=typeof req.query?.action==='string'?req.query.action:'session';const c=cookies(req.headers.cookie);try{
 const cfg=config();
 if(action==='login'&&req.method==='GET'){if(!await googleEnabled(cfg))return redirect(res,'/?account=unavailable#sources');const verifier=randomBytes(48).toString('base64url');res.setHeader('Set-Cookie',cookie(names.verifier,verifier,600));const u=new URL(cfg.url+'/auth/v1/authorize');for(const [k,v] of Object.entries({provider:'google',redirect_to:CALLBACK,code_challenge:pkce(verifier),code_challenge_method:'s256'}))u.searchParams.set(k,v);return redirect(res,u.toString())}
 if(action==='callback'&&req.method==='GET'){const code=req.query?.code,verifier=c[names.verifier];if(typeof code!=='string'||!verifier||code.length>512)return redirect(res,'/?account=failed#sources');const rr=await request(cfg,'/auth/v1/token?grant_type=pkce',{method:'POST',body:{auth_code:code,code_verifier:verifier}});if(!rr.ok)return redirect(res,'/?account=failed#sources');writeSession(res,await rr.json());return redirect(res,'/#sources')}
 if(req.method==='POST'&&req.headers.origin!==ORIGIN)return res.status(403).json({error:'Origin rejected'});
 if(action==='logout'&&req.method==='POST'){const s=await auth(cfg,c,res);if(s){const rr=await request(cfg,'/auth/v1/logout?scope=local',{token:s.token,method:'POST'});if(!rr.ok&&rr.status!==401)throw Error('Sign-out unavailable')}clearSession(res);return res.status(200).json({signedIn:false})}
 if(action==='potd-link'&&req.method==='POST'){
  const s=await auth(cfg,c,res);if(!s||accountRole(s.user)!=='admin')return res.status(403).json({error:'Administrator test only'});
  const b=req.body;let q;
  if(b?.eventId!==undefined){
   const {marketTileQuote}=await import('../lib/potd-link.mjs');
   const {readMarketSlipQuotes}=await import('./odds.js');
   q=marketTileQuote(await readMarketSlipQuotes(),b);
   if(!q)return res.status(409).json({error:'Exact market selection unavailable. Refresh odds and try again.'});
  }else{
  if(!b||typeof b.id!=='string'||!b.id.length||b.id.length>200||!['draftkings','fanduel'].includes(b.book)||!(b.line===null||Number.isFinite(b.line)))return res.status(400).json({error:'Invalid selection'});
  const {marketFor}=await import('../lib/market-intelligence.js');
  const rr=await request(cfg,'/rest/v1/signal_published_picks?'+new URLSearchParams({select:'*',id:'eq.'+b.id,result:'eq.pending',limit:'1'}),{token:s.token});
  if(!rr.ok)return res.status(503).json({error:'Published selection unavailable'});
  const [p]=await rr.json(),market=p&&marketFor(p),start=p?.startTime,direction=String(p?.direction||'').toLowerCase();
  if(!p||p.result!=='pending'||!market||!p.team||!p.opponent||!(Date.parse(start)>Date.now())||(market==='h2h'?b.line!==null:!Number.isFinite(p.line)||p.line!==b.line)||(market==='totals'&&!['over','under'].includes(direction)))return res.status(409).json({error:'Exact published selection unavailable'});
  q={sport:p.sport,home:p.team,away:p.opponent,start,bookmaker:b.book,market,team:market==='totals'?direction:p.team,line:b.line};
  }
  try{const {resolvePOTDLink}=await import('../lib/potd-link.mjs');return res.status(200).json(await resolvePOTDLink(q))}
  catch(error){const allowed=['PropLine is not configured','PropLine request limit reached','PropLine unavailable','No exact sportsbook selection found','Verified bet-slip link unavailable','No current exact-line quote'];return res.status(422).json({error:allowed.includes(error.message)?error.message:'Bet-slip lookup unavailable'})}
 }

 if(action==='source-onboarding'){
  const session=await auth(cfg,c,res);
  if(!session||accountRole(session.user)!=='admin')
   return res.status(403).json({
    error:'Administrator access required'
   });

  const path='/rest/v1/signal_source_onboarding';

  if(req.method==='GET'){
   const rr=await request(cfg,
    path+'?select=*&order=created_at.desc&limit=100',
    {token:session.token});
   if(!rr.ok)
    return res.status(503).json({
     error:'Onboarding storage unavailable'
    });
   return res.status(200).json((await rr.json()).filter(job=>job.status!=='complete'||job.counts?.attention));
  }

  if(req.method==='POST'){
   const b=req.body||{};

   if(b.retry_id){
    if(typeof b.retry_id!=='string' ||
       !/^[0-9a-f-]{36}$/i.test(b.retry_id))
     return res.status(400).json({
      error:'Invalid onboarding ID'
     });

    const rr=await request(cfg,
     '/rest/v1/rpc/signal_onboarding_retry',{
      token:session.token,
      method:'POST',
      body:{p_id:b.retry_id}
     });

    if(!rr.ok)
     return res.status(503).json({
      error:'Unable to retry onboarding'
     });

    const retried=await rr.json();
    return res.status(retried?200:409).json({
     retried
    });
   }

   let source=typeof b.source==='string'
    ?b.source.trim():'';
   const days=b.history_days??7;

   if(!source||source.length>500||
      days!==7)
    return res.status(400).json({
     error:'Valid source and seven-day import required'
    });

   if(source.includes('://')){
    try{
     const u=new URL(source);
     if(u.protocol!=='https:'||
        !['youtube.com','www.youtube.com',
          'm.youtube.com','feeds.simplecast.com','www.podserve.fm','feeds.megaphone.fm','rss.art19.com','feeds.buzzsprout.com','feeds.libsyn.com','anchor.fm','www.omnycontent.com'].includes(u.hostname)||
        u.username||u.password||u.port)
      throw Error('Invalid source');
     if(['youtube.com','www.youtube.com','m.youtube.com'].includes(u.hostname)&&u.pathname==='/playlist'){
      const id=u.searchParams.get('list');
      if(!id||!/^[A-Za-z0-9_-]{10,100}$/.test(id))throw Error('Invalid show');
      source='https://www.youtube.com/playlist?list='+id;
     }
    }catch{
     return res.status(400).json({
      error:'Enter a supported YouTube or RSS URL'
     });
    }
   }

   const rr=await request(cfg,path,{
    token:session.token,
    method:'POST',
    body:{
     source,
     history_days:days,
     discover_rss:true,
     grade_history:true
    },
    headers:{Prefer:'return=representation'}
   });

   if(rr.status===409)
    return res.status(409).json({
     error:'Source already submitted'
    });

   if(!rr.ok)
    return res.status(503).json({
     error:'Unable to queue onboarding'
    });

   return res.status(201).json(await rr.json());
  }

  return res.status(405).json({
   error:'Method not allowed'
  });
 }
 if(action==='potd-shadow'&&req.method==='GET'){
  const s=await auth(cfg,c,res);
  if(!s||accountRole(s.user)!=='admin')return res.status(403).json({error:'Administrator access required'});
  const [{get},{readShadowLedger,summarizeShadow,shadowComparison}]=await Promise.all([import('@vercel/blob'),import('../lib/potd-shadow.mjs')]);
  const entries=await readShadowLedger(get);
  return res.status(200).json({entries:summarizeShadow(entries),comparison:shadowComparison(entries)});
 }
 if(action==='market-history'&&req.method==='GET'){const s=await auth(cfg,c,res);if(!s||accountRole(s.user)!=='admin')return res.status(403).json({error:'Administrator access required'});const {readInternalMarketHistory}=await import('./odds.js');return res.status(200).json(await readInternalMarketHistory())}
 if(action==='session'&&req.method==='GET'){const s=await auth(cfg,c,res);const enabled=await googleEnabled(cfg);if(!s)return res.status(200).json({signedIn:false,googleEnabled:enabled});const rr=await request(cfg,'/rest/v1/user_profiles?select=preferences&user_id=eq.'+encodeURIComponent(s.user.id),{token:s.token});if(!rr.ok){console.warn('signal_account_profile_read_failed',{status:rr.status});throw Error('Profile unavailable')}const rows=await rr.json();if(!rows.length){const created=await request(cfg,'/rest/v1/user_profiles?on_conflict=user_id',{token:s.token,method:'POST',body:{user_id:s.user.id},headers:{Prefer:'resolution=ignore-duplicates,return=minimal'}});if(!created.ok){console.warn('signal_account_profile_create_failed',{status:created.status});throw Error('Profile unavailable')}}let preferences=null;try{if(rows[0]?.preferences?.sourcePreferences)preferences=cleanPrefs(rows[0].preferences.sourcePreferences)}catch{}const saved=await request(cfg,'/rest/v1/saved_selections?select=selection_id&user_id=eq.'+encodeURIComponent(s.user.id),{token:s.token});if(!saved.ok)throw Error('Profile unavailable');return res.status(200).json({signedIn:true,googleEnabled:enabled,userId:s.user.id,preferences,profile:accountProfile(s.user),saved:(await saved.json()).map(x=>x.selection_id)})}
 if(action==='saved'&&req.method==='POST'){const s=await auth(cfg,c,res);if(!s)return res.status(401).json({error:'Sign in required'});let p;try{p=cleanSaved(req.body)}catch{return res.status(400).json({error:'Invalid selection'})}
 const q=new URLSearchParams({user_id:'eq.'+s.user.id,selection_id:'eq.'+p.id});
 if(p.saved){const check=await request(cfg,'/rest/v1/signal_published_picks?'+new URLSearchParams({select:'id',id:'eq.'+p.id,limit:'1'}),{token:s.token});if(!check.ok)throw Error('Save failed');if(!(await check.json()).length)return res.status(404).json({error:'Selection unavailable'});const rr=await request(cfg,'/rest/v1/saved_selections?on_conflict=user_id,selection_id',{token:s.token,method:'POST',body:{user_id:s.user.id,selection_id:p.id},headers:{Prefer:'resolution=ignore-duplicates,return=minimal'}});if(!rr.ok)throw Error('Save failed')}
 else{const rr=await request(cfg,'/rest/v1/saved_selections?'+q,{token:s.token,method:'DELETE'});if(!rr.ok)throw Error('Save failed')}
 return res.status(200).json({id:p.id,saved:p.saved})}
 if(action==='preferences'&&req.method==='POST'){const s=await auth(cfg,c,res);if(!s)return res.status(401).json({error:'Sign in required'});let p;try{p=cleanPrefs(req.body)}catch{return res.status(400).json({error:'Invalid preferences'})}
 const endpoint='/rest/v1/user_profiles?select=preferences&user_id=eq.'+encodeURIComponent(s.user.id);const rr=await request(cfg,endpoint,{token:s.token});if(!rr.ok)throw Error('Profile unavailable');const existing=await rr.json();
 const payload={user_id:s.user.id,preferences:{...(existing[0]?.preferences??{}),sourcePreferences:p}};
 const save=await request(cfg,'/rest/v1/user_profiles?on_conflict=user_id',{token:s.token,method:'POST',body:payload,headers:{Prefer:'resolution=merge-duplicates,return=minimal'}});if(!save.ok)throw Error('Save failed');return res.status(200).json({saved:true})}
 return res.status(405).json({error:'Unsupported action'})
 }catch(error){const stage=['Account unavailable','Auth unavailable','Profile unavailable','Save failed','Sign-out unavailable','Invalid user','Invalid session'].includes(error?.message)?error.message:'Unexpected account error';console.warn('signal_account_request_failed',{action:['login','callback','session','preferences','logout','saved'].includes(action)?action:'unknown',stage});return action==='callback'?redirect(res,'/?account=failed#sources'):res.status(503).json({error:'Account temporarily unavailable'})}
}
