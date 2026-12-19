// Full-height modal drawer with PourCue-style finger tracking and accessible controls.
(function(root){
 const EDGE=28,TRIGGER=56,BIAS=1.15,DRAWER_WIDTH=300;
 const excluded=el=>!!el?.closest?.('button,a,input,select,textarea,summary,[contenteditable],svg,[role="slider"],.filters,.signal-chart-scrubber,.signal-select-list,.signal-select,.signal-header-panel,dialog');
 const eligible=(start,{open=false,width=0,mobile=true}={})=>!!start&&mobile&&!start.excluded&&Number.isFinite(width)&&width<=1023&&(open||(start.x>=0&&start.x<=EDGE));
 function swipeIntent(start,end,opts={}){
  if(!end||!eligible(start,opts))return null;
  const dx=end.x-start.x,dy=end.y-start.y;
  if(Math.abs(dx)<TRIGGER||Math.abs(dx)<Math.abs(dy)*BIAS)return null;
  return opts.open?(dx<0?'close':null):(dx>0?'open':null);
 }
 function mount({dialog,button,onBeforeOpen=()=>{},doc=root.document}){
  const win=doc.defaultView||root,closeButton=dialog.querySelector('[data-menu-close]');
  let touch=null,previousOverflow='',current=false;
  const update=()=>{button.setAttribute('aria-expanded',String(current));button.setAttribute('aria-label',current?'Close menu':'Open menu')};
  const show=()=>{
   if(dialog.open)return;
   onBeforeOpen();const active=doc.querySelector('main > section[id]:not(.hidden)')?.id||doc.querySelector('[data-tab][aria-current="page"]')?.dataset.tab;
   dialog.querySelectorAll('[data-go]').forEach(el=>{if(el.dataset.go===active)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current')});
   previousOverflow=doc.body.style.overflow;dialog.showModal();doc.body.style.overflow='hidden';
  };
  const clearDrag=()=>{dialog.removeAttribute('data-dragging');dialog.style.removeProperty('--signal-menu-offset');dialog.style.removeProperty('--signal-menu-shade')};
  const open=()=>{if(current)return;touch=null;show();current=true;clearDrag();update();closeButton?.focus({preventScroll:true})};
  const close=()=>{touch=null;if(!current&&!dialog.open)return;current=false;clearDrag();if(dialog.open)dialog.close();dialog.removeAttribute('data-settled');doc.body.style.overflow=previousOverflow;update();button.focus({preventScroll:true})};
  const finish=(commit=false)=>{
   if(!touch?.dragging){touch=null;return}
   const wasOpen=touch.open;touch=null;
   if(commit? !wasOpen : wasOpen){
    current=true;dialog.setAttribute('data-settled','');clearDrag();update();closeButton?.focus({preventScroll:true});
   }else close();
  };
  button.addEventListener('click',()=>current?close():open());
  closeButton?.addEventListener('click',close);
  dialog.addEventListener('cancel',ev=>{ev.preventDefault();close()});
  dialog.addEventListener('click',ev=>{if(ev.target===dialog){const r=dialog.getBoundingClientRect();if(ev.clientX<r.left||ev.clientX>r.right||ev.clientY<r.top||ev.clientY>r.bottom)close()}else if(ev.target.closest?.('button[data-go],#signalMenuRefresh'))close()});
  win.addEventListener?.('popstate',close);
  const options=()=>({open:current,width:win.innerWidth,mobile:true});
  // An actual touch, not a mouse, is required. Vertical gestures remain native scrolling.
  doc.addEventListener('touchstart',ev=>{
   if(ev.touches.length!==1){finish();return}
   const t=ev.touches[0],start={x:t.clientX,y:t.clientY,identifier:t.identifier,open:current,dragging:false,excluded:current?!!ev.target.closest?.('input,select,textarea,[role="slider"],[contenteditable]'):excluded(ev.target)};
   touch=eligible(start,options())?start:null;
  },{passive:true});
  doc.addEventListener('touchmove',ev=>{
   if(!touch)return;
   if(ev.touches.length!==1){finish();return}
   const t=Array.from(ev.touches).find(x=>x.identifier===touch.identifier);if(!t)return;
   const dx=t.clientX-touch.x,dy=t.clientY-touch.y;
   if(!touch.dragging){
    if(Math.abs(dy)>8&&Math.abs(dy)*BIAS>Math.abs(dx)){touch=null;return}
    if(Math.abs(dx)<8||Math.abs(dx)<Math.abs(dy)*BIAS||(touch.open?dx>=0:dx<=0))return;
    // Don't take over a gesture the browser has already claimed for scrolling.
    if(!ev.cancelable){touch=null;return}
    touch.dragging=true;dialog.setAttribute('data-dragging','');show();
   }
   if(ev.cancelable)ev.preventDefault();
   const width=dialog.offsetWidth||Math.min(DRAWER_WIDTH,win.innerWidth*.88);
   const offset=Math.max(-width,Math.min(0,(touch.open?0:-width)+dx));
   dialog.style.setProperty('--signal-menu-offset',offset+'px');
   dialog.style.setProperty('--signal-menu-shade',String(.75*(1+offset/width)));
  },{passive:false,capture:true});
  doc.addEventListener('touchcancel',()=>finish(),{passive:true,capture:true});
  doc.addEventListener('touchend',ev=>{
   if(!touch)return;
   const t=Array.from(ev.changedTouches).find(x=>x.identifier===touch.identifier);if(!t)return;
   const intent=swipeIntent(touch,{x:t.clientX,y:t.clientY},{...options(),open:touch.open});
   if(touch.dragging){if(ev.cancelable)ev.preventDefault();finish(!!intent)}
   else{touch=null;if(intent==='open')open();if(intent==='close')close()}
  },{passive:false,capture:true});
  update();
  return {open,close,isOpen:()=>current};
 }
 root.SignalMenuTray={mount,swipeIntent};
})(globalThis);
