// Guest filters remain on this device; authenticated filters are scoped to one account.
globalThis.mountSignalAccount=function(sourceUI){
 const button=document.getElementById('signalAccountButton'),status=document.getElementById('signalAccountStatus');
 if(!button||!status)return {save:()=>{}};
 let user=null,queued=Promise.resolve(),version=0;
 const get=async(action,body)=>{const r=await fetch('/api/account?action='+action,{method:body===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});if(!r.ok)throw Error('Account request failed');return r.json()};
 async function init(){try{const s=await get('session');if(s.signedIn){user=s.userId;const prefs=s.preferences||sourceUI.getGuestPreferences();sourceUI.setAccountPreferences(prefs);button.textContent='Sign out';button.hidden=false;status.textContent=s.preferences?'Preferences synced to your account.':'Your preferences will sync when saved.';if(!s.preferences)save(prefs)}else{sourceUI.setAccountPreferences(null);button.hidden=!s.googleEnabled;button.textContent='Sign in with Google';status.textContent=s.googleEnabled?'Sign in to sync your preferences across devices.':'Preferences saved on this device. Google sign-in setup pending.'} }catch{status.textContent='Account unavailable. Device preferences still work.'}}
 function save(prefs){if(!user)return;const id=user,n=++version;queued=queued.catch(()=>{}).then(async()=>{if(user!==id||n!==version)return;try{await get('preferences',prefs);if(user===id&&n===version)status.textContent='Preferences synced to your account.'}catch{if(user===id)status.textContent='Could not sync preferences. Try again.'}})}
 button.onclick=async()=>{if(!user){location.assign('/api/account?action=login');return}button.disabled=true;try{await queued;await get('logout',{});user=null;version++;sourceUI.setAccountPreferences(null);button.textContent='Sign in with Google';status.textContent='Signed out. Device preferences restored.'}catch{status.textContent='Sign-out unavailable. Try again.'}finally{button.disabled=false}};
 init();return {save}
};
