import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import '../lib/ui-icons.js';
import '../lib/source-preferences.js';
import '../lib/handicapper-profiles.js';
import '../lib/sdna-ui.js';
import '../lib/market-board.js';

test('market compact and alternate tiles keep prices and logos without inline EV',()=>{
 const now=Date.now(),start=new Date(now+3600000).toISOString(),seen=new Date(now-60000).toISOString();
 const q={sport:'NBA',eventId:'fixture',home:'Boston Celtics',away:'Los Angeles Lakers',team:'Boston Celtics',start,market:'spreads',line:-3.5,price:-110,bookmaker:'draftkings',observedAt:seen,updated:seen,estimatedEV:{price:-110,line:-3.5,observedAt:seen,ev:-.04,conditionalEV:-.04,conditional:false}};
 const payload={eventId:q.eventId,sport:q.sport,start,market:q.market,team:q.team,line:q.line,book:q.bookmaker};
 const logo=globalThis.SignalUIIcons.book(q.bookmaker);
 const opts={value:'-3.5',odds:q.price,logo,label:'DraftKings',quote:q};
 assert.match(globalThis.SignalDNA.slipTile(payload,opts),/signal-ev/);
 const tile=globalThis.SignalDNA.slipTile(payload,{...opts,showEV:false});
 assert.doesNotMatch(tile,/signal-ev/);
 assert.match(tile,/-3.5<\/b><small>-110<\/small>/);
 assert.match(tile,/signal-book-mark dk/);
 const src=readFileSync(new URL('../lib/market-board.js',import.meta.url),'utf8');
 assert.match(src,/showEV:false/);
 assert.doesNotMatch(src,/\.evMarkup/);
});
test('POTD uses the same centered crop as other sportsbook badges and source headline uses lifetime stats',()=>{
 const css=readFileSync(new URL('../lib/signal-redesign.css',import.meta.url),'utf8');
 assert.match(css,/\.potd-compact-books \.signal-book-mark img\{[^}]*object-fit:cover;object-position:center/);
 const src=readFileSync(new URL('../lib/sources-ui.js',import.meta.url),'utf8');
 assert.match(src,/stats\(data,s\.id,"all"\)/);
});
