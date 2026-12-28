import {calculateAvailableSignalScore,signalRating} from './signal-score.mjs';
import './ui-icons.js';

const norm=v=>String(v??'').toLowerCase().trim();
const clamp=v=>Math.max(0,Math.min(100,v));
// Smooth bounded response retains differentiation above the old caps.
const evidenceScore=change=>50+50*change/(50+Math.abs(change));
const mean=a=>a.length?a.reduce((s,v)=>s+v,0)/a.length:undefined;
const validPrice=v=>Number.isFinite(v)&&Math.abs(v)>=100;

const probability=p=>p>0?
  100/(p+100):Math.abs(p)/(Math.abs(p)+100);

function teamKey(sport,name){
  const t=globalThis.SignalUIIcons?.team(sport,name);
  return t?.id!=null?'id:'+t.id:
    norm(name).replace(/[^a-z0-9]/g,'');
}

function marketKey(r){
  const m=norm(r.market);
  if(/first|half|quarter|period|prop|prediction/.test(m))
    return null;
  if(/money.?line|^ml$|^h2h$/.test(m))return 'h2h';
  if(/spread|puck.line|run.line/.test(m))return 'spreads';
  if(/total|over.under/.test(m))return 'totals';
  return null;
}

function sameGame(r,q){
  const sport=String(r.sport).toUpperCase();
  if(sport!==String(q.sport).toUpperCase())return false;

  const delta=Math.abs(Date.parse(r.startTime)-Date.parse(q.start));
  if(!Number.isFinite(delta)||delta>15*60000)return false;

  const a=[teamKey(sport,r.team),
           teamKey(sport,r.opponent)].sort();
  const b=[teamKey(sport,q.home),
           teamKey(sport,q.away)].sort();

  return a.every(Boolean)&&b.every(Boolean)&&
    a[0]===b[0]&&a[1]===b[1];
}

function sameSide(r,q,m){
  if(!sameGame(r,q)||q.market!==m)return false;
  if(m==='totals')return norm(q.team)===norm(r.direction);
  return teamKey(r.sport,q.team)===teamKey(r.sport,r.team);
}

function movement(r,m,records,now){
  const scores=[];

  for(const q of records){
    if(!sameSide(r,q,m))continue;

    const points=(q.points||[]).filter(p=>
      validPrice(p.price)&&Date.parse(p.observedAt)<=now
    ).sort((a,b)=>Date.parse(a.observedAt)-Date.parse(b.observedAt));

    if(points.length<2)continue;

    const first=points[0],last=points.at(-1);
    let change=0;

    if(m==='h2h'||first.line===last.line){
      change=(probability(last.price)-
              probability(first.price))*500;
    }else if(Number.isFinite(first.line)&&
             Number.isFinite(last.line)){
      change=m==='spreads'?
        (first.line-last.line)*20:
        (norm(r.direction)==='over'?
          last.line-first.line:
          first.line-last.line)*20;
    }else continue;

    scores.push(evidenceScore(change));
  }

  return mean(scores);
}

function historicalPerformance(rows){
  let profit=0,n=0;

  for(const x of rows){
    const r=x.row;
    const p=r.quotedPrice??r.reportedOdds;
    if(!validPrice(p))continue;

    const result=norm(r.result);
    if(!['win','loss'].includes(result))continue;

    n++;
    profit+=result==='loss'?-1:
      p>0?p/100:100/Math.abs(p);
  }

  if(!n)return undefined;

  // Shrink small samples toward neutral.
  return clamp(50+200*profit/(n+20));
}

export function scorePOTD(g,data,market,now=Date.now()){
  const r=g.row,m=marketKey(r);
  if(!m)return null;

  const today=new Date(now).toLocaleDateString('en-CA',{
    timeZone:'America/New_York'
  });

  const history=(globalThis.SignalProfiles?.collect(data)||[])
    .filter(x=>x.settled&&x.quality==='verified'&&
      /^https:\/\//i.test(x.row.scoreUrl||'')&&
      g.people.has(x.id)&&
      /^\d{4}-\d{2}-\d{2}$/.test(
        x.row.settledDate||x.row.gameDate||x.row.date||''
      )&&
      (x.row.settledDate||x.row.gameDate||x.row.date)<today
    );

  const recent=history.filter(x=>{
    const date=x.row.settledDate||x.row.gameDate||x.row.date;
    const age=now-Date.parse(date+'T00:00:00Z');
    return age>=0&&age<=30*86400000;
  });

  const quotes=(market.quotes||[]).filter(q=>
    sameSide(r,q,m)&&validPrice(q.price)&&
    !q.stale&&!q.frozen&&Date.parse(q.start)>now&&
    (m==='h2h'||q.line===r.line)
  );

  const best=quotes.sort((a,b)=>b.price-a.price)[0];
  const original=r.quotedPrice??r.reportedOdds;

  const bookPrices=new Map();

  for(const q of quotes){
    if(!q.bookmaker)continue;
    const previous=bookPrices.get(q.bookmaker);
    if(previous===undefined||q.price>previous)
      bookPrices.set(q.bookmaker,q.price);
  }

  const reference=mean(
    [...bookPrices.values()].map(probability)
  );

  const lineValue=r.independentPOTD
    ?best&&bookPrices.size>=2
      ?clamp(50+500*(reference-probability(best.price)))
      :undefined
    :best&&validPrice(original)
      ?clamp(50+500*(probability(original)-probability(best.price)))
      :undefined;

  const splits=[];

  for(const game of market.splits||[]){
    if(!sameGame(r,game))continue;

    const key={h2h:'moneyline',spreads:'spread',
               totals:'total'}[m];

    for(const side of game.markets?.[key]||[]){
      const name=norm(side.side);
      const selected=m==='totals'?
        name===norm(r.direction):
        teamKey(r.sport,
          name==='home'?game.home:
          name==='away'?game.away:side.side
        )===teamKey(r.sport,r.team);

      if(!selected)continue;
      if(m!=='h2h'&&side.point!==r.line)continue;
      if(!Number.isFinite(side.money)||
         !Number.isFinite(side.bets)||
         side.money<0||side.money>100||
         side.bets<0||side.bets>100)continue;

      splits.push(evidenceScore(2*(side.money-side.bets)));
    }
  }

  const n=g.items.length;
  const agreement=n>0
    ?clamp(100*Math.min(n/3,1)*n/(n+(g.opponents||0)))
    :g.opponents>0?0:undefined;

  const intelligence=calculateAvailableSignalScore({
    marketMovement:movement(r,m,market.history||[],now),
    lineValue,
    handicapperPerformance:historicalPerformance(history),
    handicapperAgreement:agreement,
    bettingSplits:mean(splits),
    recentPerformance:historicalPerformance(recent)
  });

  // Missing evidence stays neutral; it cannot inflate the public rating.
  // Use unrounded points for ranking and retain the original factor weights.
  const rankingScore=Object.values(intelligence.breakdown)
    .reduce((sum,f)=>sum+(f.available?f.value*f.weight/100:f.weight/2),0);
  const score=intelligence.coverage?Math.round(rankingScore):null;
  return {...intelligence,version:'1.1.0',score,
    rating:score===null?null:signalRating(score),
    rankingScore,
    sources:n,
    opposingSources:g.opponents||0,
    bestPrice:best?.price??null
  };
}

