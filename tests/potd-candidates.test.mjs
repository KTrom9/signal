import test from 'node:test';
import assert from 'node:assert/strict';
import {marketCandidates} from '../lib/potd-candidates.mjs';
import {
 calculateAvailableSignalScore,
 SIGNAL_WEIGHTS
} from '../lib/signal-score.mjs';

const now=Date.parse('2026-12-25T15:00:00Z');

const quote={
 eventId:'test-game',
 sport:'NFL',
 home:'Detroit Lions',
 away:'Minnesota Vikings',
 team:'Detroit Lions',
 market:'spreads',
 line:-3,
 price:-110,
 start:'2026-12-25T21:00:00Z'
};

test('market selection exists without any handicapper',()=>{
 const result=marketCandidates({quotes:[quote]},now);
 assert.equal(result.length,1);
 assert.equal(result[0].row.source,'Signal');
 assert.equal(result[0].items.length,0);
});

test('original weights remain unchanged',()=>{
 assert.deepEqual(SIGNAL_WEIGHTS,{
  marketMovement:25,
  lineValue:20,
  handicapperPerformance:20,
  handicapperAgreement:20,
  bettingSplits:10,
  recentPerformance:5
 });
});

test('strong market evidence can qualify independently',()=>{
 const result=calculateAvailableSignalScore({
  marketMovement:90,
  lineValue:85,
  bettingSplits:80
 });
 assert.equal(result.coverage,55);
 assert.ok(result.score>=85);
});

test('actual negative evidence lowers the score',()=>{
 const result=calculateAvailableSignalScore({
  marketMovement:90,
  lineValue:85,
  bettingSplits:80,
  handicapperAgreement:0
 });
 assert.ok(result.score<70);
});

test('started games cannot become market candidates',()=>{
 assert.equal(marketCandidates({
  quotes:[{...quote,start:'2026-12-25T14:00:00Z'}]
 },now).length,0);
});

test('duplicate sportsbook selections retain best price',()=>{
 const result=marketCandidates({
  quotes:[quote,{...quote,price:105}]
 },now);
 assert.equal(result.length,1);
 assert.equal(result[0].row.quotedPrice,105);
});

import {
 choosePOTD,
 readPOTDs
} from '../lib/potd-history.mjs';

function strongMarket(){
 return {
  quotes:[
   {...quote,bookmaker:'draftkings',price:150},
   {...quote,bookmaker:'fanduel',price:-200}
  ],
  history:[{
   ...quote,
   bookmaker:'draftkings',
   points:[
    {
     observedAt:'2026-12-25T12:00:00Z',
     line:0,
     price:-110
    },
    {
     observedAt:'2026-12-25T14:55:00Z',
     line:-3,
     price:-110
    }
   ]
  }],
  splits:[{
   sport:quote.sport,
   home:quote.home,
   away:quote.away,
   start:quote.start,
   markets:{
    spread:[{
     side:quote.team,
     point:-3,
     money:90,
     bets:40
    }]
   }
  }]
 };
}

test('Signal selects POTD with zero handicapper picks',()=>{
 const result=choosePOTD({
  pendingPicks:[],
  history:[]
 },now,strongMarket());

 assert.ok(result);
 assert.equal(result.row.source,'Signal');
 assert.equal(result.row.independentPOTD,true);
 assert.equal(result.items.length,0);
 assert.equal(result.intelligence.coverage,55);
 assert.ok(result.intelligence.score>=70);
});

test('Independent POTD is persisted in the ledger',async()=>{
 let stored=null;

 const result=await readPOTDs({
  data:{pendingPicks:[],history:[]},
  now,
  market:strongMarket(),
  path:'test-potd.json',
  get:async()=>null,
  put:async(path,body)=>{
   stored=JSON.parse(body);
  }
 });

 assert.ok(stored);
 assert.equal(stored.length,1);
 assert.equal(stored[0].row.source,'Signal');
 assert.equal(result[0].outcome,'upcoming');
});

test('Valid market quote remains a fallback without fabricated intelligence',()=>{
 const result=choosePOTD({
  pendingPicks:[],
  history:[]
 },now,{quotes:[quote]});

 assert.equal(result.row.independentPOTD,true);
 assert.equal(result.intelligence.score,null);
 assert.equal(result.intelligence.coverage,0);
});


test('Strong partial market evidence publishes without mandatory movement or coverage',()=>{
 const market=strongMarket();delete market.history;
 const result=choosePOTD({pendingPicks:[],history:[]},now,market);
 assert.ok(result);
 assert.equal(result.intelligence.coverage,30);
 assert.equal(result.intelligence.breakdown.marketMovement.available,false);
});

test('Sparse capped split does not beat stronger weighted observed evidence',()=>{
 const market=strongMarket();
 const other={...quote,eventId:'other',home:'Chicago Bears',away:'Green Bay Packers',team:'Chicago Bears',bookmaker:'draftkings'};
 market.quotes.push(other);
 market.splits.push({sport:other.sport,home:other.home,away:other.away,start:other.start,markets:{spread:[{side:other.team,point:other.line,money:95,bets:20}]}});
 const result=choosePOTD({pendingPicks:[],history:[]},now,market);
 assert.equal(result.row.eventId,quote.eventId);
});

test('POTD EV is recorded at publication and never rewrites the selection or score',async()=>{
 const stamp=new Date(now-60000).toISOString();
 const rows=strongMarket().quotes.map(q=>({...q,line:-3.5,observedAt:stamp,updated:stamp}));
 // Both sides of the reference book, no vig assumed in reference.
 rows.push({...rows[1],team:quote.away,line:3.5,price:180});
 const market={...strongMarket(),quotes:rows};
 let stored;
 await readPOTDs({data:{pendingPicks:[],history:[]},now,market,path:'test',get:async()=>null,put:async(_,body)=>{stored=JSON.parse(body)}});
 const original=structuredClone(stored[0]);
 assert.ok(original.intelligence.publicationEV);
 assert.equal(original.intelligence.publicationEV.price,150);
 assert.equal(original.intelligence.publicationEV.referenceBook,'fanduel');
 const next=now+900000,updated=new Date(next-60000).toISOString();
 await readPOTDs({data:{pendingPicks:[],history:[]},now:next,market:{...market,quotes:rows.map(q=>({...q,observedAt:updated,updated,price:q.bookmaker==='draftkings'?140:q.price}))},path:'test',get:async()=>({statusCode:200,etag:'test',stream:JSON.stringify(stored)}),put:async(_,body)=>{stored=JSON.parse(body)}});
 assert.deepEqual(stored[0].row,original.row);
 assert.deepEqual(stored[0].intelligence,original.intelligence);
 assert.equal(stored[0].lastPregameEV.price,140);
});


test('Price limit applies to every primary market and keeps better prices',()=>{
 for(const market of ['spreads','h2h','totals']){
  const base={...quote,market,team:market==='totals'?'over':quote.team,line:market==='h2h'?null:quote.line};
  for(const price of [-151,-200,-500])assert.equal(marketCandidates({quotes:[{...base,price}]},now).length,0);
  for(const price of [-150,-110,100,200])assert.equal(marketCandidates({quotes:[{...base,price}]},now).length,1);
 }
});

test('Strong movement and splits remain differentiated above the former caps',()=>{
 const market=strongMarket();
 const results=[3,4,7].map(delta=>{
  const m=structuredClone(market);
  m.history[0].points[0].line=quote.line+delta;
  m.splits[0].markets.spread[0].money=40+delta*10>100?100:40+delta*10;
  return choosePOTD({pendingPicks:[],history:[]},now,m).intelligence;
 });
 assert.ok(results[0].rankingScore<results[1].rankingScore);
 assert.ok(results[1].rankingScore<results[2].rankingScore);
 assert.ok(results[0].breakdown.marketMovement.value<results[2].breakdown.marketMovement.value);
 assert.ok(results[0].breakdown.bettingSplits.value<results[2].breakdown.bettingSplits.value);
 assert.ok(results[2].score<82);
});

test('All eligible games and sides are considered, including a stronger late-listed candidate',()=>{
 const quotes=Array.from({length:40},(_,i)=>({...quote,eventId:'game-'+i,home:'Home '+i,away:'Away '+i,team:'Home '+i,price:-110,bookmaker:'draftkings'}));
 const best=quotes.at(-1);
 const market={quotes,history:[{...best,points:[{line:2,price:-110,observedAt:new Date(now-3600000).toISOString()},{line:-3,price:-110,observedAt:new Date(now-60000).toISOString()}]}]};
 const result=choosePOTD({pendingPicks:[],history:[]},now,market);
 assert.equal(result.row.eventId,'game-39');
});

test('A worse available price cannot bypass the cap through a supported or duplicate quote',()=>{
 const market=strongMarket();
 market.quotes[0].price=-151;
 assert.equal(choosePOTD({pendingPicks:[],history:[]},now,market),null);
 market.quotes.push({...quote,price:-150,bookmaker:'draftkings'});
 assert.equal(choosePOTD({pendingPicks:[],history:[]},now,market).row.quotedPrice,-150);
});
