import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import '../lib/sdna-ui.js';
const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');

const lifecycle=[
 'signalIsSettled',
 'signalIsPending',
 'signalLifecycle',
 'signalCanBet',
 'signalGameDate'
].map(name=>{
 const start=html.indexOf('function '+name+'(');
 assert.ok(start>=0,'Missing function '+name);
 const rest=html.slice(start);
 const end=rest.indexOf('\n}');
 assert.ok(end>=0,'Missing function end '+name);
 return rest.slice(0,end+2);
}).join('\n');

const sportsbook=html.slice(html.indexOf('function sportsbookRows('),html.indexOf('function podResults('));
const compact=html.slice(html.indexOf('function compactPick('),html.indexOf('function podcards('));
test('home renders both sportsbook controls outside collapsed details, only for upcoming picks',()=>{
 const start=new Date(Date.now()+3600000).toISOString(),c={id:'home',sport:'NFL',team:'Buffalo Bills',opponent:'Chicago Bears',market:'spread',selection:'Bills -3',line:-3,startTime:start};
 const rows=[{bookmaker:'draftkings',price:-110,line:-3,start,stale:true},{bookmaker:'fanduel',price:-115,line:-3,start}];
 const render=new Function('accountUI','d','currentBookQuotes','e','reportedOdds','saveSignalButton','pickCard',lifecycle+sportsbook+compact+';return compactPick;')({adminId:()=>true},{dataSource:'supabase'},()=>rows,String,()=>null,()=>'',(_ep,_c,_a,show)=>{assert.equal(show,false);return '<div>Details</div>'});
 const card=render({source:'Show'},c,new Map()),visible=card.slice(card.indexOf('</details>'));
 assert.match(visible,/data-slip-scope/);
 assert.match(visible,/data-book="draftkings"/);assert.match(visible,/data-book="fanduel"/);
 assert.match(visible,/Check odds/);assert.match(visible,/-115/);
 assert.doesNotMatch(render({source:'Show'},{...c,startTime:new Date(Date.now()-3600000).toISOString()},new Map()),/data-potd-slip/);
 assert.ok(html.includes('getQuotes:currentBookQuotes,pilot:'));
});
