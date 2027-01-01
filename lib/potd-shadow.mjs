import {decimalOdds,expectedValue} from './expected-value.mjs';
import {gradeIndependentPOTDs} from './potd-settlement.mjs';
import {eligiblePOTDPrice} from './potd-candidates.mjs';
import './ui-icons.js';

// Experimental model, not a calibrated win probability or a public rating.
export const SHADOW_VERSION='shadow-0.1.0';
const paths={NFL:'football/nfl',NCAAF:'football/college-football',NBA:'basketball/nba',NCAAB:'basketball/mens-college-basketball',NHL:'hockey/nhl',MLB:'baseball/mlb'};
const floors={NFL:[10,9],NCAAF:[13,12],NBA:[13,10],NCAAB:[11,9],NHL:[1.8,1.5],MLB:[2.4,2]};
const norm=x=>String(x??'').toLowerCase().trim();
const key=(sport,name)=>{const t=globalThis.SignalUIIcons?.team(sport,name);return t?.id!=null?'id:'+t.id:norm(name).replace(/[^a-z0-9]/g,'')};
const dayAt=now=>new Date(now).toLocaleDateString('en-CA',{timeZone:'America/New_York'});
const shift=(day,n)=>{const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
const clamp=(x,min,max)=>Math.max(min,Math.min(max,x));
const avg=a=>a.reduce((s,x)=>s+x,0)/a.length;
const variance=a=>a.length>1?a.reduce((s,x)=>s+(x-avg(a))**2,0)/(a.length-1):0;
const canonical=r=>({...r,market:/^(money.?line|ml|h2h)$/i.test(r.market)?'moneyline':/^(spreads?|puck line|run line)$/i.test(r.market)?'spread':/^(totals?|over under)$/i.test(r.market)?'total':null,direction:norm(r.direction),independentPOTD:true});
const type=r=>({moneyline:'h2h',spread:'spreads',total:'totals'})[r.market];

function finalGames(body,sport,now){
 if(!Array.isArray(body.events))throw Error('scoreboard unavailable');
 return body.events.flatMap(e=>{
  const c=e.competitions?.[0],s=c?.status?.type||e.status?.type;
  if(!s?.completed||s.state!=='post'||!String(s.name).startsWith('STATUS_FINAL')||!(Date.parse(e.date)<now)||dayAt(Date.parse(e.date))>=dayAt(now))return [];
  const h=c.competitors?.find(x=>x.homeAway==='home'),a=c.competitors?.find(x=>x.homeAway==='away');
  if(!h?.team?.displayName||!a?.team?.displayName||h.score==null||a.score==null||String(h.score).trim()===''||String(a.score).trim()==='')return [];
  const hs=Number(h.score),as=Number(a.score);
  if(!Number.isFinite(hs)||!Number.isFinite(as)||hs<0||as<0)return [];
  return [{id:e.id,sport,start:e.date,home:h.team.displayName,away:a.team.displayName,homeScore:hs,awayScore:as}];
 });
}
function injuryTeams(body){
 if(!Array.isArray(body.injuries))throw Error('injury report unavailable');
 return body.injuries.flatMap(t=>{
  if(!Array.isArray(t.injuries))return [];
  const name=t.displayName||t.team?.displayName;
  if(!name)return [];
  return [{name,players:t.injuries.flatMap(p=>{
   const player=p.athlete?.displayName||p.athlete?.fullName,status=typeof p.status==='string'?p.status:p.status?.name;
   return player&&status?[{player,status,date:p.date??null}]:[];
  })}];
 });
}

// At most two requests per active league, once for a new daily publication.
// No player-by-player requests, no new jobs. Range may be truncated by ESPN;
// sample sizes are explicit and missing reports remain unknown.
export async function loadShadowContext(candidates,now,fetcher=fetch){
 const leagues=[...new Set(candidates.map(g=>g.row.sport))].filter(s=>paths[s]);
 const day=dayAt(now);
 const pairs=await Promise.all(leagues.map(async sport=>{
  const root='https://site.api.espn.com/apis/site/v2/sports/'+paths[sport];
  const score=new URL(root+'/scoreboard');
  score.searchParams.set('dates',shift(day,-14).replaceAll('-','')+'-'+shift(day,-1).replaceAll('-',''));
  score.searchParams.set('limit','500');
  if(sport==='NCAAB')score.searchParams.set('groups','50');
  if(sport==='NCAAF')score.searchParams.set('groups','80');
  const request=async (url,parse)=>{
   try{
    const r=await fetcher(url,{headers:{Accept:'application/json'},signal:AbortSignal.timeout(5000),redirect:'error'});
    if(!r.ok)throw Error('HTTP '+r.status);
    const body=await r.json();
    return {status:'available',value:parse(body),observedAt:new Date().toISOString()};
   }catch(e){return {status:'unavailable',reason:String(e.message).slice(0,100)}}
  };
  const [scores,injuries]=await Promise.all([
   request(score,b=>({games:finalGames(b,sport,now),possiblyTruncated:b.events.length>=500})),
   request(new URL(root+'/injuries'),injuryTeams)
  ]);
  return [sport,{scores,injuries}];
 }));
 return Object.fromEntries(pairs);
}
function form(sport,name,context,now){
 const team=key(sport,name),rows=context?.scores?.value?.games||[];
 const found=new Map();
 for(const g of rows){
  if(!(Date.parse(g.start)<now)||dayAt(Date.parse(g.start))>=dayAt(now))continue;
  const h=key(sport,g.home)===team,a=key(sport,g.away)===team;
  if(h===a)continue;
  found.set(g.id||g.start+'|'+g.home+'|'+g.away,{start:g.start,for:h?g.homeScore:g.awayScore,against:h?g.awayScore:g.homeScore});
 }
 return [...found.values()].sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)).slice(0,8);
}
function report(sport,name,context){
 const reports=context?.injuries;
 const found=reports?.value?.filter(t=>key(sport,t.name)===key(sport,name))||[];
 // Empty/omitted teams are not evidence that the entire roster is healthy.
 if(found.length!==1)return {status:'unknown',players:[]};
 return {status:'reported',players:found[0].players,observedAt:reports.observedAt};
}
// Normal CDF approximation, using a distribution rather than a mean-only call.
function cdf(z){
 const x=Math.abs(z),t=1/(1+.2316419*x);
 const v=1-Math.exp(-x*x/2)/Math.sqrt(2*Math.PI)*t*(.31938153+t*(-.356563782+t*(1.781477937+t*(-1.821255978+t*1.330274429))));
 return z<0?1-v:v;
}
export function projectMatchup(raw,context,now){
 const r=canonical(raw),ctx=context[r.sport],a=form(r.sport,r.team,ctx,now),b=form(r.sport,r.opponent,ctx,now);
 const injuries={team:report(r.sport,r.team,ctx),opponent:report(r.sport,r.opponent,ctx)};
 const sample={team:a.length,opponent:b.length};
 const situation={injuries,restDays:{team:a.length?Math.floor((Date.parse(r.startTime)-Date.parse(a[0].start))/86400000):null,opponent:b.length?Math.floor((Date.parse(r.startTime)-Date.parse(b[0].start))/86400000):null},injuryImpact:'unquantified',paceAdjusted:false,opponentAdjusted:false};
 if(!r.market||!floors[r.sport]||Math.min(a.length,b.length)<3)return {sample,situation,projection:null,reason:'insufficient completed games'};
 const pointsA=(avg(a.map(g=>g.for))+avg(b.map(g=>g.against)))/2,pointsB=(avg(b.map(g=>g.for))+avg(a.map(g=>g.against)))/2;
 const total=r.market==='total',margin=r.market==='moneyline'?0:-r.line;
 const threshold=total?r.line:margin;
 if(!Number.isFinite(threshold))return {sample,situation,projection:null,reason:'missing line'};
 const mean=total?pointsA+pointsB:pointsA-pointsB;
 const val=g=>total?g.for+g.against:g.for-g.against;
 const sd=Math.max(floors[r.sport][total?0:1],Math.sqrt((variance(a.map(val))+variance(b.map(val)))/2));
 const integer=Number.isInteger(threshold),lo=cdf((threshold-(integer?.5:0)-mean)/sd),hi=cdf((threshold+(integer?.5:0)-mean)/sd);
 let win=total&&r.direction==='under'?lo:1-hi;
 let push=integer?hi-lo:0;
 // OT winners on full-game two-outcome moneylines: distribute the modeled tie.
 if(r.market==='moneyline'&&!['NFL','NCAAF'].includes(r.sport)){win+=push/2;push=0;}
 const p=clamp(win/(1-push),0,1);
 return {sample,situation,projection:{method:'recent-score-normal-v1',teamPoints:pointsA,opponentPoints:pointsB,mean,sd,conditionalProbability:p,pushProbability:push}};
}

function sideQuotes(raw,market,now,{exact=true,book=null}={}){
 const r=canonical(raw),m=type(r),start=Date.parse(r.startTime),team=key(r.sport,r.team),opp=key(r.sport,r.opponent);
 if(!m||!Number.isFinite(start))return [];
 return (market.quotes||[]).filter(q=>{
  const seen=Date.parse(q.observedAt);
  if(q.sport!==r.sport||q.market!==m||q.stale||q.frozen||!['draftkings','fanduel'].includes(q.bookmaker)||!Number.isFinite(seen)||seen>now||seen>=start||seen<now-3600000||decimalOdds(q.price)===null||book&&q.bookmaker!==book)return false;
  if(Math.abs(Date.parse(q.start)-start)>900000||!Number.isFinite(Date.parse(q.start)))return false;
  if(![key(r.sport,q.home),key(r.sport,q.away)].includes(team)||![key(r.sport,q.home),key(r.sport,q.away)].includes(opp)||team===opp)return false;
  if(m==='totals'?norm(q.team)!==r.direction:key(r.sport,q.team)!==team)return false;
  if(m!=='h2h'&&!Number.isFinite(q.line))return false;
  return !exact||(m==='h2h'?q.line===null:q.line===r.line);
 });
}
const priceSnapshot=q=>({book:q.bookmaker,price:q.price,line:q.line,observedAt:q.observedAt});
const offered=(row,market,now,book=null)=>sideQuotes(row,market,now).filter(q=>q.price===row.quotedPrice&&eligiblePOTDPrice(q.price)).sort((a,b)=>Number(b.bookmaker===book)-Number(a.bookmaker===book)||String(a.bookmaker).localeCompare(String(b.bookmaker)))[0];

export function rankShadow(candidates,market,context,now,lockAt=now){
 const ranked=candidates.flatMap(g=>{
  const row=canonical(g.row),q=offered(row,market,now,g.intelligence.publicationEV?.book);
  if(!q||!row.market||Date.parse(row.startTime)<=lockAt)return [];
  const matchup=projectMatchup(row,context,now),ev=g.intelligence.publicationEV;
  const marketP=ev&&ev.price===q.price&&ev.book===q.bookmaker&&Number.isFinite(ev.probability)?ev.probability:null;
  const projected=matchup.projection?.conditionalProbability??null;
  const n=Math.min(matchup.sample.team,matchup.sample.opponent);
  // Small samples and unknown injury impact are not reliable enough for large
  // probability shifts. Reference is a market baseline, not an actual forecast.
  const reports=Object.values(matchup.situation.injuries);
  const uncertainty=reports.some(r=>r.status==='unknown'||r.players.some(p=>!/^available$/i.test(p.status)));
  const w=projected===null?0:Math.min(.3,n*.035)*(uncertainty?.5:1);
  const adjustment=marketP!==null&&projected!==null?clamp(w*(projected-marketP),-.04,.04):0;
  const p=marketP===null?null:clamp(marketP+adjustment,0,1);
  const estimated=p===null?null:expectedValue(q.price,p);
  const edge=p===null?null:p-1/decimalOdds(q.price);
  const b=g.intelligence.breakdown||{};
  // Percentage-only splits lack verified sample size, so halve their influence.
  const splitContribution=b.bettingSplits?.available?(b.bettingSplits.points-b.bettingSplits.weight/2):0;
  const base=g.intelligence.rankingScore-splitContribution*.5;
  const ranking=50+.4*(base-50)+(edge===null?0:clamp(edge*200,-20,20));
  return [{row,quote:priceSnapshot(q),publicationEV:ev??null,baseScore:g.intelligence.score,marketCoverage:g.intelligence.coverage,marketBreakdown:g.intelligence.breakdown,sourceCount:g.intelligence.sources??0,model:{...matchup,marketProbability:marketP,blendWeight:w,adjustment,conditionalProbability:p,conditionalEV:estimated,edge,rankingScore:ranking,splitVolume:'unverified',directionConflict:projected!==null&&marketP!==null&&(projected-1/decimalOdds(q.price))*(marketP-1/decimalOdds(q.price))<0,calibrated:false}}];
 });
 // Do not let missing price-reference evidence outrank observed, negative EV.
 const verified=ranked.filter(r=>r.model.marketProbability!==null);
 return (verified.length?verified:ranked).sort((a,b)=>b.model.rankingScore-a.model.rankingScore||a.row.id.localeCompare(b.row.id));
}

export const shadowPath=(env=process.env.VERCEL_ENV)=>'signal/potd-shadow/'+(env==='production'?'production':'preview')+'.json';
export async function readShadowLedger(get,path=shadowPath()){
 const result=await get(path,{access:'private',useCache:false});
 if(!result)return [];
 if(result.statusCode!==200)throw Error('shadow ledger unavailable');
 const entries=await new Response(result.stream).json();
 if(!Array.isArray(entries))throw Error('invalid shadow ledger');
 return entries;
}
function observedPrice(entry,market,now){
 if(!entry.quote||Date.parse(entry.row.startTime)<=now||entry.settlement)return entry;
 const q=sideQuotes(entry.row,market,now,{exact:false,book:entry.quote.book}).sort((a,b)=>Date.parse(b.observedAt)-Date.parse(a.observedAt))[0];
 if(!q||Date.parse(q.observedAt)<=Date.parse(entry.lastPregameQuote?.observedAt||entry.quote.observedAt))return entry;
 return {...entry,lastPregameQuote:priceSnapshot(q)};
}
function resultView(entry){
 if(!entry)return null;
 const result=String(entry.settlement?.result||'').toLowerCase(),d=decimalOdds(entry.row.quotedPrice);
 const units=result==='win'&&d!==null?d-1:result==='loss'?-1:['push','void','cancelled','canceled'].includes(result)?0:null;
 const close=entry.lastPregameQuote;
 const clv=close&&close.line===entry.quote?.line?decimalOdds(entry.quote.price)/decimalOdds(close.price)-1:null;
 const r=canonical(entry.row);
 const lineCLVProxy=close&&Number.isFinite(close.line)&&Number.isFinite(entry.quote?.line)?(r.market==='total'&&r.direction==='over'?close.line-entry.quote.line:entry.quote.line-close.line):null;
 return {...entry,outcome:result||'pending',units,priceCLVProxy:clv,lineCLVProxy,closingStatus:close?'last_observed_pregame_not_verified_close':'unavailable'};
}
export function summarizeShadow(entries){
 return entries.map(e=>({...e,public:resultView(e.public),shadow:resultView(e.shadow)}));
}
export function shadowComparison(entries){
 const rows=summarizeShadow(entries).filter(e=>e.public?.units!==null&&e.shadow&&e.shadow.units!==null);
 const summarize=kind=>{
  const a=rows.map(r=>r[kind]),n=a.length,units=a.reduce((s,x)=>s+x.units,0);
  const clv=a.filter(x=>x.priceCLVProxy!==null).map(x=>x.priceCLVProxy);
  return {n,wins:a.filter(x=>x.outcome==='win').length,losses:a.filter(x=>x.outcome==='loss').length,pushes:a.filter(x=>x.outcome==='push').length,units,roi:n?units/n:null,priceCLVProxySample:clv.length,meanPriceCLVProxy:clv.length?avg(clv):null};
 };
 return {pairedDays:rows.length,public:summarize('public'),shadow:summarize('shadow')};
}
export async function runShadowPOTD({publication,publicEntries,get,put,head,path=shadowPath(),market,now=Date.now(),loadContext=loadShadowContext,grade=gradeIndependentPOTDs,clock=Date.now}){
 // Never generate a shadow for an already-published historical day. The
 // publication input is handed off only after the primary ledger commits.
 let fresh=null;
 if(publication){
  const ctx=await loadContext(publication.ranked,publication.now);
  const lockedAt=clock();
  const ranked=rankShadow(publication.ranked,publication.market,ctx,publication.now,lockedAt);
  const main=publication.chosen;
  const q=offered(main.row,publication.market,publication.now,main.intelligence.publicationEV?.book);
  fresh={day:main.day,version:SHADOW_VERSION,snapshotAt:main.selectedAt,lockedAt:new Date(lockedAt).toISOString(),candidates:publication.ranked.length,ranked:ranked.length,coverage:Object.fromEntries(Object.entries(ctx).map(([s,c])=>[s,{scores:c.scores.status,scoreCount:c.scores.value?.games.length??0,possiblyTruncated:c.scores.value?.possiblyTruncated??null,injuries:c.injuries.status}])),public:{row:main.row,quote:q?priceSnapshot(q):null,publicationEV:main.intelligence.publicationEV,baseScore:main.intelligence.score,marketBreakdown:main.intelligence.breakdown},shadow:ranked[0]??null};
 }
 for(let attempt=0;attempt<3;attempt++){
  let before=null;try{before=await head(path)}catch(e){if(e?.name!=='BlobNotFoundError')throw e}
  let entries=await readShadowLedger(get,path);
  let after=null;try{after=await head(path)}catch(e){if(e?.name!=='BlobNotFoundError')throw e}
  if(before?.etag!==after?.etag||(!after&&entries.length)){continue}
  if(after&&!after.etag)throw Error('shadow ETag unavailable');
  const original=JSON.stringify(entries);
  if(fresh&&!entries.some(e=>e.day===fresh.day))entries=[...entries,fresh];
  // Public results are already graded by the existing ledger, never re-grade them.
  entries=entries.map(e=>{
   const actual=publicEntries.find(p=>p.day===e.day&&p.row.id===e.public.row.id);
   if(e.public.settlement||!actual||!['win','loss','push','void','cancelled','canceled'].includes(actual.outcome))return e;
   return {...e,public:{...e.public,settlement:actual.settlement||{result:actual.outcome}}};
  });
  const pending=entries.filter(e=>e.shadow&&!e.shadow.settlement&&Date.parse(e.shadow.row.startTime)<=now);
  if(pending.length){
   const graded=await grade(pending.map(e=>e.shadow),now);
   const byId=new Map(graded.map(g=>[g.row.id,g]));
   entries=entries.map(e=>pending.includes(e)&&byId.get(e.shadow.row.id)?.settlement?{...e,shadow:byId.get(e.shadow.row.id)}:e);
  }
  if(entries.some(e=>[e.public,e.shadow].some(p=>p?.quote&&!p.settlement&&Date.parse(p.row.startTime)>now))){
   // A snapshot read failure must not discard a newly locked shadow.
   const m=await market(now).catch(()=>null);
   if(m)entries=entries.map(e=>({...e,public:observedPrice(e.public,m,now),shadow:e.shadow?observedPrice(e.shadow,m,now):null}));
  }
  if(JSON.stringify(entries)===original)return;
  try{
   await put(path,JSON.stringify(entries),{access:'private',addRandomSuffix:false,contentType:'application/json',cacheControlMaxAge:60,...(after?{allowOverwrite:true,ifMatch:after.etag}:{allowOverwrite:false})});
   console.info('POTD shadow ledger saved',JSON.stringify(summarizeShadow(entries).slice(-1).map(e=>({day:e.day,snapshotAt:e.snapshotAt,lockedAt:e.lockedAt,ranked:e.ranked,public:{selection:e.public.row.selection,outcome:e.public.outcome,units:e.public.units},shadow:e.shadow?{selection:e.shadow.row.selection,price:e.shadow.row.quotedPrice,score:e.shadow.model.rankingScore,ev:e.shadow.model.conditionalEV,outcome:e.shadow.outcome,units:e.shadow.units}:null,coverage:e.coverage}))));
   return;
  }catch(e){if(!/etag mismatch|precondition failed|already exists/i.test(String(e?.message))&&e?.status!==412&&e?.statusCode!==412)throw e}
 }
 throw Error('shadow ledger conflict');
}
