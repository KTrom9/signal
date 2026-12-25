import {readMarketCompletions} from '../api/market-games.js';
import './ui-icons.js';

function teamKey(sport,name){
 const t=globalThis.SignalUIIcons?.team(sport,name);
 return t?.id!=null
  ?'id:'+t.id
  :String(name??'').toLowerCase().replace(/[^a-z0-9]/g,'');
}

export function settleIndependentPOTD(row,games){
 if(!row.independentPOTD)return null;

 const team=teamKey(row.sport,row.team);
 const opponent=teamKey(row.sport,row.opponent);

 if(!team||!opponent||team===opponent)return null;

 const matches=games.filter(g=>{
  if(g.sport!==row.sport)return false;

  const delta=Math.abs(
   Date.parse(g.start)-Date.parse(row.startTime)
  );

  if(!Number.isFinite(delta)||delta>900000)return false;

  const home=teamKey(g.sport,g.home);
  const away=teamKey(g.sport,g.away);

  return (home===team&&away===opponent)
   ||(away===team&&home===opponent);
 });

 if(matches.length!==1)return null;

 const g=matches[0];

 if(!Number.isFinite(g.homeScore)||
    !Number.isFinite(g.awayScore)||
    g.homeScore<0||g.awayScore<0)return null;

 const home=teamKey(g.sport,g.home)===team;
 const score=home?g.homeScore:g.awayScore;
 const opponentScore=home?g.awayScore:g.homeScore;

 let margin;

 switch(row.market){
  case 'moneyline':
   if(score===opponentScore)return null;
   margin=score-opponentScore;
   break;

  case 'spread':
   if(!Number.isFinite(row.line))return null;
   margin=score+row.line-opponentScore;
   break;

  case 'total':
   if(!Number.isFinite(row.line)||
      !['over','under'].includes(row.direction))return null;
   margin=(score+opponentScore-row.line)
    *(row.direction==='over'?1:-1);
   break;

  default:return null;
 }

 return {
  result:margin>0?'win':margin<0?'loss':'push',
  score,
  opponentScore,
  scoreUrl:g.scoreUrl,
  espnEventId:g.espnEventId
 };
}

export async function gradeIndependentPOTDs(
 entries,now=Date.now(),fetcher=fetch
){
 const pending=entries.filter(e=>
  e.row?.independentPOTD&&!e.settlement
  &&Date.parse(e.row.startTime)<=now
 );

 if(!pending.length)return entries;

 const records=pending.map(e=>({
  sport:e.row.sport,
  start:e.row.startTime
 }));

 const games=await readMarketCompletions(
  records,now,fetcher,{includeScores:true}
 );

 return entries.map(e=>{
  if(!pending.includes(e))return e;
  const settlement=settleIndependentPOTD(e.row,games);
  return settlement?{...e,settlement}:e;
 });
}
