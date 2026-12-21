if(process.env.VERCEL_ENV==='preview' && process.env.VERCEL_GIT_COMMIT_REF==='qa/odds-coverage-dec21'){
 const get=async path=>{const r=await fetch('https://api.sharpapi.io/api/v1/'+path,{headers:{'X-API-Key':process.env.SHARP_API_KEY},signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error('HTTP '+r.status);return (await r.json()).data};
 try {
 const account=await get('account');
 if(account.tier==='free' && account.rate_limit.requests_per_minute>=10){
 const catalog=await get('markets?league=nfl,ncaaf');
 const ids=catalog.filter(m=>/^(player_.*(rush.*yd|rush.*yard|intercept|pass.*int)|.*half.*moneyline|.*moneyline.*half|.*teaser.*)$/.test(m.id)).map(m=>m.id);
 console.info("Coverage catalog",ids.join(','));
 const markets=ids.filter(x=>!/(quarter|longest|first_|second_|combo|attempt|plus|receiv|2nd|and_|total_pass|_alt|rush_pass|pass_rush)/.test(x));
 if(markets.length){
 const rows=await get('odds?event_id=nfl_chiefs_patriots_2026-12-21_b3,ncaaf_arizonastatesundevils_washingtonhuskies_2026-12-22_b3&sportsbook=draftkings,fanduel&is_live=false&limit=200&market='+markets.join(','));
 console.info("Coverage counts",rows.length,[...new Set(rows.map(r=>r.market_type))].join(','));
 for(const r of rows.filter(r=>/mahomes|stevenson/i.test(r.player_name)||r.market_type.includes('half')).slice(0,30))console.info("Coverage row",JSON.stringify([r.market_type,r.sportsbook,r.player_name,r.selection_type,r.selection,r.line,r.is_main_line,r.odds_american]));
 }
 }
 }catch(e){console.info('Coverage unavailable',e.name,/^HTTP \d+$/.test(e.message)?e.message:'')} 
}