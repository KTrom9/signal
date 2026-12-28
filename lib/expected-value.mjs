// Deterministic market-implied EV. Reference excludes the offered sportsbook.
// Two-sided prices identify probabilities conditional on a decision; they do not
// identify push probability. Never label a conditional estimate unconditional.
export const EV_VERSION='1.0.0';
export const EV_MAX_AGE_MS=3600000;
const norm=x=>String(x??'').trim().toLowerCase();
const time=x=>Date.parse(x??'');
export function decimalOdds(price){
 return typeof price==='number'&&Number.isFinite(price)&&Math.abs(price)>=100
  ?1+(price>0?price/100:100/Math.abs(price)):null;
}
export function expectedValue(price,pWin,pPush=0){
 const d=decimalOdds(price);
 if(d===null||!Number.isFinite(pWin)||!Number.isFinite(pPush)||pWin<0||pPush<0||pWin+pPush>1)return null;
 return pWin*(d-1)-(1-pWin-pPush);
}
export function noVigProbability(side,opposite){
 const a=decimalOdds(side),b=decimalOdds(opposite);
 return a!==null&&b!==null?(1/a)/(1/a+1/b):null;
}
const league=new Set(['NFL','NCAAF','NBA','NCAAB','NHL','MLB']);
const books=new Set(['draftkings','fanduel']);
const eventKey=q=>JSON.stringify([q.eventId,q.sport,time(q.start),norm(q.home),norm(q.away),q.market]);
const sideKey=q=>JSON.stringify([norm(q.team),q.line]);
const quoteKey=q=>JSON.stringify([eventKey(q),q.bookmaker,sideKey(q),q.price,time(q.observedAt),time(q.updated)]);
function valid(q,now){
 if(!q||q.stale||q.frozen||!q.eventId||!league.has(q.sport)||!books.has(q.bookmaker)||decimalOdds(q.price)===null)return false;
 const start=time(q.start),seen=time(q.observedAt),updated=time(q.updated);
 if(!(start>now&&seen<=now&&seen>=now-EV_MAX_AGE_MS&&updated<=seen))return false;
 const home=norm(q.home),away=norm(q.away),side=norm(q.team);
 if(!home||!away||home===away)return false;
 if(q.market==='h2h')return q.line===null&&[home,away].includes(side);
 if(!Number.isFinite(q.line))return false;
 if(q.market==='spreads')return [home,away].includes(side);
 return q.market==='totals'&&['over','under'].includes(side);
}
function oppositeKey(q){
 const side=norm(q.team);
 return JSON.stringify([q.market==='totals'?(side==='over'?'under':'over'):(side===norm(q.home)?norm(q.away):norm(q.home)),q.market==='spreads'?-q.line:q.line]);
}
function noPush(q){
 // Full game NBA/NCAAB/NHL/MLB moneylines are two-outcome markets.
 // Football ties and integer lines require an independent push estimate.
 return q.market==='h2h'?['NBA','NCAAB','NHL','MLB'].includes(q.sport):
  Number.isInteger(q.line*2)&&!Number.isInteger(q.line);
}
export function buildEVIndex(quotes=[],now=Date.now()){
 const groups=new Map(),out=new Map(),eligible=quotes.filter(q=>valid(q,now));
 for(const q of eligible){
  const k=JSON.stringify([eventKey(q),q.bookmaker,time(q.observedAt),sideKey(q)]);
  const old=groups.get(k);
  if(old===undefined)groups.set(k,q);
  else if(old&&old.price!==q.price)groups.set(k,null); // conflicting same-snapshot quotes
 }
 for(const q of eligible){
  const seen=time(q.observedAt);
  const lookup=(book,side)=>groups.get(JSON.stringify([eventKey(q),book,seen,side]));
  if(!lookup(q.bookmaker,sideKey(q)))continue;
  const ref=[...books].find(b=>b!==q.bookmaker);
  const a=lookup(ref,sideKey(q)),b=lookup(ref,oppositeKey(q));
  if(!a||!b)continue;
  const p=noVigProbability(a.price,b.price),ev=expectedValue(q.price,p);
  if(ev===null)continue;
  const conditional=!noPush(q);
  out.set(quoteKey(q),{
   version:EV_VERSION,method:'other-book-proportional-no-vig',
   book:q.bookmaker,price:q.price,line:q.line,market:q.market,eventId:q.eventId,
   referenceBook:ref,referencePrice:a.price,referenceOppositePrice:b.price,
   probability:p,decimalOdds:decimalOdds(q.price),fairDecimalOdds:1/p,
   ev:conditional?null:ev,conditionalEV:ev,conditional,
   observedAt:q.observedAt,updated:q.updated,referenceUpdated:[a.updated,b.updated]
  });
 }
 return {get:q=>valid(q,now)?out.get(quoteKey(q))??null:null};
}
export function annotateEV(quotes,eventQuotes,now=Date.now()){
 const index=buildEVIndex(eventQuotes,now);
 return quotes.map(q=>({...q,estimatedEV:index.get(q)}));
}
