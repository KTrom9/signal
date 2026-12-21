// PropLine's free DraftKings splits, collected with the existing odds snapshot.
const sports={NFL:'football_nfl',NBA:'basketball_nba',NCAAF:'football_ncaaf',NCAAB:'basketball_ncaab',NHL:'hockey_nhl',MLB:'baseball_mlb'};
const markets=['moneyline','spread','total'];
export async function collectMarketSplits({key,leagues,previous=[],now=Date.now(),fetcher=fetch}){
 const upcoming=previous.filter(g=>Date.parse(g.start)>now);
 if(!key)return upcoming;
 const results=await Promise.all(leagues.filter(s=>sports[s]).flatMap(sport=>markets.map(async market=>{
  try{
   const u=new URL('https://api.prop-line.com/v1/sports/'+sports[sport]+'/splits');u.searchParams.set('market',market);
   const r=await fetcher(u,{headers:{'X-API-Key':key,Accept:'application/json'},signal:AbortSignal.timeout(5000)});
   if(!r.ok)throw Error('HTTP '+r.status);
   const body=await r.json();
   if(!Array.isArray(body.games))throw Error('No splits games');
   return {sport,market,games:body.games.flatMap(g=>{
    const start=g.commence_time,home=g.home_team,away=g.away_team;
    const selections=g.markets?.[market]??g.markets?.[market==='moneyline'?'h2h':market==='spread'?'spreads':'totals'];
    if(!home||!away||!(Date.parse(start)>now)||!Array.isArray(selections))return [];
    return [{sport,home,away,start,markets:{[market]:selections.map(s=>({side:s.side,bets:s.bets_pct,money:s.handle_pct,point:s.point,updated:body.source_updated_at||new Date(now).toISOString()}))}}];
   })};
  }catch(e){console.warn('Signal PropLine splits unavailable',sport,market,String(e.message).slice(0,80));return {sport,market,games:null};}
 })));
 // Replace successful sport/market snapshots; preserve previously received data on fetch failure.
 const byGame=new Map(),id=g=>JSON.stringify([g.sport,g.home,g.away,g.start]);
 for(const g of upcoming){
  const old=Object.fromEntries(Object.entries(g.markets).filter(([m])=>!results.some(r=>r.sport===g.sport&&r.market===m&&r.games!==null)));
  if(Object.keys(old).length)byGame.set(id(g),{...g,markets:old});
 }
 for(const r of results)for(const g of r.games||[]){
  const old=byGame.get(id(g));byGame.set(id(g),{...g,markets:{...old?.markets,...g.markets}});
 }
 return [...byGame.values()];
}
