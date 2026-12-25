const leagues={NFL:'football/nfl',NBA:'basketball/nba',NCAAF:'football/college-football',NCAAB:'basketball/mens-college-basketball',NHL:'hockey/nhl'};
const dayAt=now=>new Intl.DateTimeFormat('en-CA',{timeZone:'America/Detroit',year:'numeric',month:'2-digit',day:'2-digit'}).format(now);
const shift=(day,n)=>{const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};

export function featuredGames(sport,events,days){
 if(!Array.isArray(events))throw Error('invalid_schedule');
 return events.flatMap(event=>{
  const competition=event?.competitions?.[0],teams=competition?.competitors,start=event?.date;
  if(!Array.isArray(teams)||teams.length!==2||!Number.isFinite(Date.parse(start||''))||!days.includes(dayAt(new Date(start))))return [];
  const awayTeam=teams.find(t=>t.homeAway==='away')?.team,homeTeam=teams.find(t=>t.homeAway==='home')?.team;
  const away=awayTeam?.displayName,home=homeTeam?.displayName;
  const national=(competition.broadcasts||[]).some(b=>b.market==='national'&&(b.names||[]).some(name=>/^(ABC|CBS|NBC|FOX|ESPN|ESPN2|FS1|TNT|TBS|NBA TV|NHL Net)$/i.test(name)));
  const ranked=/^NCAA/.test(sport)&&teams.some(t=>Number.isInteger(t.curatedRank?.current)&&t.curatedRank.current>=1&&t.curatedRank.current<=25);
  if(!home||!away||(!national&&!ranked))return [];
  const color=team=>/^[0-9a-f]{6}$/i.test(team?.color||'')?'#'+team.color:null;
  const art=team=>{const logo=team?.logo||(/^NCAA/.test(sport)&&/^\d+$/.test(team?.id||'')?'https://a.espncdn.com/i/teamlogos/ncaa/500/'+team.id+'.png':null),short=team?.shortDisplayName||team?.abbreviation;return {logo:typeof logo==='string'&&/^https:\/\/a\.espncdn\.com\/i\/teamlogos\/[a-z]+\/500(?:-dark)?\/[a-z0-9-]+\.png$/i.test(logo)?logo:null,short:typeof short==='string'?short:null}};
  return [{sport,home,away,start,homeColor:color(homeTeam),awayColor:color(awayTeam),homeArt:art(homeTeam),awayArt:art(awayTeam)}];
 });
}
export default async function handler(req,res){
 if(req.method!=='GET'&&req.method!=='HEAD'){res.setHeader('Allow','GET, HEAD');return res.status(405).json({error:'Read only'});}
 const today=dayAt(new Date()),days=[today,shift(today,1),shift(today,2)];
 const requests=Object.entries(leagues).flatMap(([sport,path])=>days.map(async day=>{
  const url=new URL('https://site.api.espn.com/apis/site/v2/sports/'+path+'/scoreboard');
  url.searchParams.set('dates',day.replaceAll('-',''));url.searchParams.set('limit','500');
  if(sport==='NCAAF')url.searchParams.set('groups','80');
  if(sport==='NCAAB')url.searchParams.set('groups','50');
  const response=await fetch(url,{signal:AbortSignal.timeout(8000)});
  if(!response.ok)throw Error(sport+' schedule HTTP '+response.status);
  const data=await response.json();
  return featuredGames(sport,data.events,days);
 }));
 const results=await Promise.allSettled(requests),failed=results.filter(r=>r.status==='rejected');
 for(const result of failed)console.warn('Signal featured schedule unavailable',String(result.reason?.message||result.reason).slice(0,120));
 const games=[...new Map(results.filter(r=>r.status==='fulfilled').flatMap(r=>r.value).map(g=>[JSON.stringify([g.sport,g.home,g.away,g.start]),g])).values()];
 res.setHeader('Cache-Control',failed.length?'no-store':'public, max-age=60, s-maxage=300, stale-while-revalidate=30');
 return res.status(failed.length===results.length?503:200).json({status:failed.length?'partial':'available',games});
}

// Internal completion lookup for odds retention. Do not invent an end time.
export async function readMarketCompletions(records,now=Date.now(),fetcher=fetch,{includeScores=false}={}){
 const started=records.filter(r=>r.completedAt==null&&Date.parse(r.start)<=now&&(includeScores||Date.parse(r.start)>=now-48*3600000));
 const pairs=new Map(started.map(r=>[r.sport+'|'+dayAt(new Date(r.start)),[r.sport,dayAt(new Date(r.start))]]));
 const results=await Promise.allSettled([...pairs.values()].map(async ([sport,day])=>{
  const path=leagues[sport]||(sport==='MLB'?'baseball/mlb':null);if(!path)return [];
  const url=new URL('https://site.api.espn.com/apis/site/v2/sports/'+path+'/scoreboard');
  url.searchParams.set('dates',day.replaceAll('-',''));url.searchParams.set('limit','500');
  if(sport==='NCAAF')url.searchParams.set('groups','80');
  if(sport==='NCAAB')url.searchParams.set('groups','50');
  const response=await fetcher(url,{signal:AbortSignal.timeout(8000)});if(!response.ok)throw Error('scoreboard unavailable');
  const data=await response.json();
  return (data.events||[]).flatMap(e=>{
   const c=e.competitions?.[0],teams=c?.competitors;
   if(c?.status?.type?.completed!==true&&e.status?.type?.completed!==true)return [];
   if(!Array.isArray(teams)||teams.length!==2||!Number.isFinite(Date.parse(e.date)))return [];
   const home=teams.find(t=>t.homeAway==='home')?.team?.displayName,away=teams.find(t=>t.homeAway==='away')?.team?.displayName;
   if(!home||!away)return [];
   const game={sport,home,away,start:e.date};
   if(!includeScores)return [game];

   const status=c?.status?.type||e.status?.type;
   if(status?.state!=='post'||
      !String(status?.name||'').startsWith('STATUS_FINAL'))return [];

   const hs=teams.find(t=>t.homeAway==='home')?.score;
   const as=teams.find(t=>t.homeAway==='away')?.score;

   if(hs==null||as==null||
      String(hs).trim()===''||String(as).trim()==='')return [];

   const homeScore=Number(hs),awayScore=Number(as);
   if(!Number.isFinite(homeScore)||!Number.isFinite(awayScore))return [];

   return [{
    ...game,homeScore,awayScore,
    espnEventId:e.id,
    scoreUrl:'https://www.espn.com/'+path.split('/')[0]+
     '/game/_/gameId/'+e.id
   }];
  });
 }));
 return results.filter(r=>r.status==='fulfilled').flatMap(r=>r.value);
}
