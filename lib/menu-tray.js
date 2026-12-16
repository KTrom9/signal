// Native modal navigation drawer; mobile edge gestures never replace the menu button.
(function(root){
 const excluded=el=>!!el?.closest?.('button,a,input,select,textarea,summary,[contenteditable],svg,[role="slider"],.filters,.signal-chart-scrubber,.signal-select-list,.signal-select,.signal-header-panel,dialog');
 function swipeIntent(start,end,{open=false,width=0,mobile=true}={}){
  if(!start||!end||!mobile||start.excluded||!Number.isFinite(width)||width>900)return null;
  const dx=end.x-start.x,dy=end.y-start.y,elapsed=end.time-start.time;
  if(Math.abs(dx)<52||Math.abs(dx)<Math.abs(dy)*1.6||elapsed<0||elapsed>900)return null;
  if(open)return dx<-52?'close':null;
  return start.x>=5&&start.x<=34&&dx>52?'open':null;
 }
 function mount({dialog,button,onBeforeOpen=()=>{},doc=root.document}){
  const win=doc.defaultView||root,closeButton=dialog.querySelector('[data-menu-close]');let touch=null,previousOverflow='',current=false;
  const update=()=>{button.setAttribute('aria-expanded',String(current));button.setAttribute('aria-label',current?'Close menu':'Open menu')};
  const open=()=>{if(current||dialog.open)return;onBeforeOpen();const active=doc.querySelector('[data-tab][aria-current="page"]')?.dataset.tab;
   dialog.querySelectorAll('[data-go]').forEach(el=>{if(el.dataset.go===active)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current')});
   previousOverflow=doc.body.style.overflow;dialog.showModal();current=true;doc.body.style.overflow='hidden';update();closeButton?.focus({preventScroll:true});
  };
  const close=()=>{if(!current&&!dialog.open)return;current=false;if(dialog.open)dialog.close();doc.body.style.overflow=previousOverflow;update();button.focus({preventScroll:true})};
  button.addEventListener('click',()=>current?close():open());
  closeButton?.addEventListener('click',close);
  dialog.addEventListener('cancel',ev=>{ev.preventDefault();close()});
  dialog.addEventListener('click',ev=>{if(ev.target===dialog){const r=dialog.getBoundingClientRect();if(ev.clientX<r.left||ev.clientX>r.right||ev.clientY<r.top||ev.clientY>r.bottom)close()}else if(ev.target.closest('button[data-go],#signalMenuRefresh'))close()});
  // Native mobile scrolling remains available; ignore diagonal moves and touches on other controls.
  doc.addEventListener('touchstart',ev=>{if(ev.touches.length!==1){touch=null;return}const t=ev.touches[0];touch={x:t.clientX,y:t.clientY,time:Date.now(),identifier:t.identifier,excluded:current?!!ev.target.closest?.('input,select,textarea,[role="slider"],[contenteditable]'):excluded(ev.target)}},{passive:true});
  doc.addEventListener('touchcancel',()=>{touch=null},{passive:true});
  doc.addEventListener('touchend',ev=>{if(!touch)return;const start=touch;touch=null;const t=Array.from(ev.changedTouches).find(x=>x.identifier===start.identifier);if(!t)return;const intent=swipeIntent(start,{x:t.clientX,y:t.clientY,time:Date.now()},{open:current,width:win.innerWidth,mobile:!!win.matchMedia?.('(pointer: coarse)').matches});if(intent==='open')open();if(intent==='close')close()},{passive:true});
  return {open,close,isOpen:()=>current};
 }
 root.SignalMenuTray={mount,swipeIntent};
})(globalThis);
