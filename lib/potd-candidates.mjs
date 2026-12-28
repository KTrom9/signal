export const eligiblePOTDPrice=p=>Number.isFinite(p)&&(p>=100||(p>=-150&&p<=-100));
const dayOf=t=>new Date(t).toLocaleDateString(
 'en-CA',{timeZone:'America/New_York'}
);

export function marketCandidates(market,now=Date.now()){
 const groups=new Map();

 for(const q of market.quotes||[]){
  if(!q.eventId||!q.sport||!q.home||!q.away)continue;
  if(q.stale||q.frozen||!eligiblePOTDPrice(q.price))continue;

  const start=Date.parse(q.start);
  if(!Number.isFinite(start)||start<=now)continue;
  if(dayOf(start)!==dayOf(now))continue;

  const type={
   h2h:'moneyline',
   spreads:'spread',
   totals:'total'
  }[q.market];

  if(!type)continue;
  if(type!=='moneyline'&&!Number.isFinite(q.line))continue;

  const total=type==='total';
  const direction=total?String(q.team).toLowerCase():null;

  if(total&&!['over','under'].includes(direction))continue;
  if(!total&&![q.home,q.away].includes(q.team))continue;

  const team=total?q.home:q.team;
  const opponent=team===q.home?q.away:q.home;

  const key=JSON.stringify([
   q.sport,q.eventId,type,
   total?direction:team,
   type==='moneyline'?null:q.line
  ]);

  const previous=groups.get(key);
  if(previous&&previous.row.quotedPrice>=q.price)continue;

  const selection=total
   ? `${direction==='over'?'Over':'Under'} ${q.line}`
   : type==='moneyline'
    ? `${team} ML`
    : `${team} ${q.line>0?'+':''}${q.line}`;

  groups.set(key,{
   key,
   row:{
    id:'signal-potd:'+key,
    eventId:q.eventId,
    sport:q.sport,
    team,
    opponent,
    selection,
    market:type,
    direction,
    line:type==='moneyline'?null:q.line,
    quotedPrice:q.price,
    startTime:q.start,
    gameDate:dayOf(start),
    source:'Signal',
    independentPOTD:true
   },
   items:[],
   people:new Set(),
   opponents:0
  });
 }

 return [...groups.values()];
}

