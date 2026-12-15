// Staged adapter; not invoked by any public route or collector until separately approved.
export const LEAGUES=Object.freeze(['NFL','NCAAF','NBA','NCAAB','NHL','MLB']);
const markets={moneyline:'h2h',point_spread:'spreads',total_points:'totals'};
const books=new Set(['draftkings','fanduel']);
export function normalizeSharp(rows,now=Date.now()){
 if(!Array.isArray(rows))throw Error('Unrecognized SharpAPI response');
 return rows.flatMap(r=>{
  if(!r||typeof r!=='object')return [];
  const bookmaker=String(r.sportsbook||'').toLowerCase(),market=markets[r.market_type],start=r.start_time||r.event_start_time,updated=r.timestamp,price=r.odds_american,line=r.line??null;
  if(!books.has(bookmaker)||!LEAGUES.includes(String(r.league||'').toUpperCase())||!market||r.is_live!==false||!r.event_id||!r.home_team||!r.away_team||!r.selection||!Number.isFinite(price)||Math.abs(price)<100||!Number.isFinite(Date.parse(start))||Date.parse(start)<=now||!Number.isFinite(Date.parse(updated))||Date.parse(updated)>now||(market!=='h2h'&&!Number.isFinite(line)))return [];
  return [{eventId:String(r.event_id),sport:String(r.league).toUpperCase(),home:r.home_team,away:r.away_team,start,market,team:r.selection,line:market==='h2h'?null:line,price,updated,bookmaker,provider:'SharpAPI',delaySeconds:60}];
 });
}
export function sharpRequest(league,book,limit=100){
 if(!LEAGUES.includes(league)||!books.has(book)||!Number.isInteger(limit)||limit<1||limit>100)throw Error('Invalid request');
 const u=new URL('https://api.sharpapi.io/api/v1/odds');
 u.search=new URLSearchParams({league,sportsbook:book,is_live:'false',limit:String(limit)});
 return u;
}
// Polling plan only: no external requests and no storage writes.
// 30m daytime, 2h overnight; actual scheduler and quota ledger must be validated before enabling.
export function intervalMinutes(hour){if(!Number.isInteger(hour)||hour<0||hour>23)throw Error('Invalid hour');return hour<8?120:30;}
