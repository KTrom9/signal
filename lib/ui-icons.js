// Decorative, local SVG fallbacks. No external images or team identity implied.
(function(root){
 const art={
 NFL:'<ellipse cx="12" cy="12" rx="10" ry="6" transform="rotate(-42 12 12)"/><path d="m8 16 8-8m-7 3 4 4m-1-7 4 4m-9 2 4 4"/>',
 NBA:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3v18M5.5 5.5c8 3 10 10 13 13M18.5 5.5c-8 3-10 10-13 13"/>',
 NHL:'<ellipse cx="12" cy="16" rx="9" ry="3"/><path d="M3 16v3c0 4 18 4 18 0v-3M15 4l-7 8h6"/>',
 MLB:'<circle cx="12" cy="12" r="9"/><path d="M6 5c6 4 6 10 0 14M18 5c-6 4-6 10 0 14M6 9l3-1m-2 5 3 1m5-6 3 1m-4 5 3-1"/>'
 };
 const sport=key=>{const k=String(key||'').toUpperCase(),p=art[k==='NCAAF'?'NFL':k==='NCAAB'?'NBA':k];return p?'<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" class="signal-sport-icon" aria-hidden="true">'+p+'</svg>':''};
 root.SignalUIIcons={sport};
})(globalThis);
