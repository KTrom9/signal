import test from 'node:test';import assert from 'node:assert/strict';
import {choosePOTD,readPOTDs,gradePOTDs} from '../lib/potd-history.mjs';
const now=Date.parse('2026-12-20T15:00:00Z');
const pick={id:'one',source:'The Daily Juice',sourceUrl:'https://example.com/picks',selection:'Detroit Lions +4.5',team:'Detroit Lions',opponent:'Minnesota Vikings',sport:'NFL',market:'spread',line:4.5,quotedPrice:-110,startTime:'2026-12-20T21:00:00Z',handicapper:'Matt Perrault',attributionVerified:true,selectionVerified:true};

// Synthetic evidence for lifecycle testing only.
function evidenceFor(row,clock){
 const observedAt=new Date(clock-3600000).toISOString();
 const updatedAt=new Date(clock-60000).toISOString();

 const quote={
  sport:row.sport,
  home:row.team,
  away:row.opponent,
  start:row.startTime,
  market:'spreads',
  team:row.team,
  line:row.line,
  price:150,
  bookmaker:'draftkings'
 };

 return {
  quotes:[quote],
  history:[{
   ...quote,
   points:[
    {observedAt,line:row.line+3,price:-110},
    {observedAt:updatedAt,line:row.line,price:-110}
   ]
  }],
  splits:[{
   sport:row.sport,
   home:row.team,
   away:row.opponent,
   start:row.startTime,
   markets:{
    spread:[{
     side:row.team,
     point:row.line,
     money:90,
     bets:40
    }]
   }
  }]
 };
}

function supportedData(row){
 const pendingPicks=Array.from({length:3},(_,i)=>({
  ...row,
  gameDate:row.startTime.slice(0,10),
  date:row.startTime.slice(0,10),
  id:i===0?row.id:row.id+'-'+i,
  source:i===0?row.source:'Test source '+i,
  handicapper:i===0?row.handicapper:'Test person '+i
 }));


 const history=pendingPicks.flatMap((person,i)=>
  Array.from({length:20},(_,j)=>{
   const date=new Date(
    Date.parse(row.startTime)-(j+1)*86400000
   ).toISOString().slice(0,10);

   return {
    ...person,
    id:'historical-'+i+'-'+j,
    selection:'Detroit Lions +4.5',
    date,
    gameDate:date,
    settledDate:date,
    startTime:date+'T18:00:00Z',
    result:j<15?'Win':'Loss',
    quotedPrice:-110,
    scoreUrl:'https://example.com/results/'+i+'/'+j,
    attributionVerified:true,
    selectionVerified:true
   };
  })
 );

 return {
  dataSource:'supabase',
  sources:pendingPicks.map(r=>({
   name:r.source,
   sport:r.sport,
   url:r.sourceUrl
  })),
  pendingPicks,
  history
 };

}

test('POTD designation freezes original pick, survives start, settlement and day rollover, then archives once a new pick enters',async()=>{
 let entries=null,writes=0;const path='signal/potd/preview.json';
 const get=async p=>{assert.equal(p,path);return entries?{statusCode:200,blob:{etag:'v'+writes},stream:new Response(JSON.stringify(entries)).body}:null};
 const put=async(p,body,opts)=>{assert.equal(p,path);if(entries)assert.equal(opts.ifMatch,'v'+writes);entries=JSON.parse(body);writes++};
 const read=(data,clock)=>readPOTDs({
  data,now:clock,get,put,path,
  market:data.pendingPicks?.length?
   evidenceFor(data.pendingPicks[0],clock):{}
 });
 const initial=supportedData(pick);
 assert.equal(choosePOTD(initial,now,evidenceFor(pick,now)).row.id,'one');
 let out=await read(initial,now);assert.equal(out[0].outcome,'upcoming');assert.equal(writes,1);
 out=await read({pendingPicks:[{...pick,id:'other',selection:'different'}]},now+1000);assert.equal(out[0].row.id,'one');assert.equal(writes,1);
 out=await read(initial,Date.parse('2026-12-20T22:00:00Z'));assert.equal(out[0].outcome,'awaiting');
 const settled={...pick,result:'Win'};
 out=await read({pendingPicks:[],history:[settled]},Date.parse('2026-12-21T15:00:00Z'));assert.equal(out[0].outcome,'win');assert.equal(out[0].row.quotedPrice,150);assert.equal(out[0].row.originalQuotedPrice,-110);assert.equal(out[0].items[0].row.quotedPrice,-110);assert.equal(writes,1);
 const next={...pick,id:'two',startTime:'2026-12-21T21:00:00Z'};
 out=await read({...supportedData(next),history:[...supportedData(next).history,settled]},Date.parse('2026-12-21T16:00:00Z'));assert.equal(out.length,2);assert.equal(out[1].row.id,'two');assert.equal(writes,2);assert.equal(globalThis.SignalDNA.potdRecord(out),'1–0–0 · 100.0% wins');
 assert.match(globalThis.SignalDNA.potdArchive(out),/POTD history/);
});
test('no backfilled or invented designation for already-started picks',()=>{
 assert.equal(choosePOTD({pendingPicks:[pick]},Date.parse('2026-12-20T22:00:00Z')),null);
 assert.equal(choosePOTD({history:[{...pick,result:'Win'}]},now),null);
});

test('POTD publishes a verified candidate even with low score and partial evidence',()=>{
 const data=supportedData(pick);
 data.pendingPicks=data.pendingPicks.slice(0,1);
 data.history=[];
 const result=choosePOTD(data,now,{});
 assert.equal(result.row.id,pick.id);
 assert.ok(result.intelligence.score<70);
 assert.ok(result.intelligence.coverage<55);
});

test('POTD cannot publish before 10 AM Eastern',()=>{
 const clock=Date.parse('2026-12-20T14:59:00Z');
 assert.equal(
  choosePOTD(supportedData(pick),clock,evidenceFor(pick,clock)),
  null
 );
});

test('POTD stores the actual calculated intelligence',()=>{
 const result=choosePOTD(
  supportedData(pick),now,evidenceFor(pick,now)
 );
 assert.ok(result);
 assert.ok(result.intelligence.score>=70);
 assert.ok(result.intelligence.score<=100);
 assert.ok(result.intelligence.breakdown);
 assert.equal(result.row.id,pick.id);
});


test('POTD ledger retries transient read ETag mismatch',async()=>{
 let reads=0;

 const out=await readPOTDs({
  data:{history:[]},
  now,
  path:'test.json',
  publish:false,
  get:async(path,options)=>{
   assert.equal(options.useCache,false);
   if(++reads===1)
    throw Error('Precondition failed: ETag mismatch.');

   return {
    statusCode:200,
    blob:{etag:'v2'},
    stream:new Response('[]').body
   };
  },
  put:async()=>assert.fail('Read must not write')
 });

 assert.equal(reads,2);
 assert.deepEqual(out,[]);
});

test('POTD retries write conflict and preserves existing history',async()=>{
 const previous={
  day:'2026-12-19',
  row:{...pick,id:'previous'},
  items:[]
 };

 let entries=[previous];
 let writes=0;
 let version=1;

 const out=await readPOTDs({
  data:supportedData(pick),
  market:evidenceFor(pick,now),
  now,
  path:'test.json',
  get:async()=>({
   statusCode:200,
   blob:{etag:'v'+version},
   stream:new Response(JSON.stringify(entries)).body
  }),
  put:async(path,body,options)=>{
   assert.equal(options.ifMatch,'v'+version);

   if(++writes===1){
    version++;
    throw Error('Precondition failed: ETag mismatch.');
   }

   entries=JSON.parse(body);
  }
 });

 assert.equal(writes,2);
 assert.equal(out.length,2);
 assert.equal(out[0].row.id,'previous');
 assert.equal(out[1].row.id,'one');
});


test('POTD uses authoritative head ETag for conditional writes',async()=>{
 const previous={
  day:'2026-12-19',
  row:{...pick,id:'previous'},
  items:[]
 };

 let saved;
 let metadataReads=0;

 const out=await readPOTDs({
  data:supportedData(pick),
  market:evidenceFor(pick,now),
  now,
  path:'test.json',

  head:async()=>{
   metadataReads++;
   return {etag:'authoritative-version'};
  },

  get:async()=>({
   statusCode:200,
   blob:{etag:'download-version'},
   stream:new Response(JSON.stringify([previous])).body
  }),

  put:async(path,body,options)=>{
   assert.equal(options.ifMatch,'authoritative-version');
   assert.equal(options.allowOverwrite,true);
   saved=JSON.parse(body);
  }
 });

 assert.equal(metadataReads,2);
 assert.equal(saved.length,2);
 assert.equal(out[0].row.id,'previous');
 assert.equal(out[1].row.id,'one');
});


test('POTD market analysis occurs only at or after 10 and is skipped when today is archived',async()=>{
 let reads=0,entries=null,writes=0;
 const initial=supportedData(pick);
 const market=async clock=>{reads++;return evidenceFor(pick,clock)};
 const get=async()=>entries?{statusCode:200,blob:{etag:'v'+writes},stream:new Response(JSON.stringify(entries)).body}:null;
 const put=async(path,body)=>{entries=JSON.parse(body);writes++};
 const read=clock=>readPOTDs({data:initial,now:clock,market,get,put,path:'test'});
 await read(now-60000);assert.equal(reads,0);assert.equal(writes,0);
 await read(now);assert.equal(reads,1);assert.equal(writes,1);
 await read(now+900000);assert.equal(reads,1);assert.equal(writes,1);
});


test('POTD rejects an expensive current price even for a strong supported pick',()=>{
 const data=supportedData(pick),market=evidenceFor(pick,now);
 market.quotes[0].price=-200;
 assert.equal(choosePOTD(data,now,market),null);
});
