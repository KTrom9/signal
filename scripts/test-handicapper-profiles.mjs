import assert from "node:assert/strict";import "../lib/source-preferences.js";import "../lib/handicapper-profiles.js";
const S=globalThis.SignalSourcePreferences,P=globalThis.SignalProfiles;
const r={id:"a",source:"Sharp or Square",handicapper:"Simon Hunter",sourceUrl:"https://example.com/a",scoreUrl:"https://example.com/score",date:"2026-12-15",gameDate:"2026-12-16",sport:"NFL",market:"spread",team:"A",opponent:"B",line:-3,selection:"A -3",attributionVerified:true,selectionVerified:true};
const data={sources:[{name:"Sharp or Square"}],history:[r,{...r,id:"dup",sourceUrl:"https://example.com/b"},{...r,id:"opposite",handicapper:"Chad Millman",team:"B",opponent:"A",line:3},{...r,id:"unknown",handicapper:"Simon Hunter · Chad Millman"},{...r,id:"wrong",source:"Other"},{...r,id:"lean",type:"Lean",line:-4}],pendingPicks:[{...r,id:"pending",line:-4,scoreUrl:null}]};
const original=JSON.stringify(data),all=P.collect(data),own=all.filter(x=>x.id==="person:simon-hunter");assert.equal(all.length,3);assert.equal(own.length,2);assert.equal(own[0].evidence.length,2);assert.equal(S.personId(data.history[3]),null);assert.equal(S.personId(data.history[4]),null);assert.equal(P.comparisons(own,all).length,1);assert.equal(P.comparisons(own,all)[0].kind,"disagree");const m=P.stats(own,()=>"Win");assert.equal(m.n,1);assert.equal(m.pending,1);assert.equal(m.actualROI,null);assert.equal(m.reportedROI,null);assert.equal(m.clv,null);assert.equal(m.verifiedGraded,1);assert.equal(P.windowed(own,"7","2026-12-15").length,2);assert.equal(P.windowed(own,"7","2026-12-30").length,0);assert.equal(S.scope(data,{followed:["person:simon-hunter"]}).history.length,4);assert.equal(JSON.stringify(data),original);console.log("Profile checks passed");

const trendMetric=rows=>({w:rows.filter(x=>x.result==="Win").length,l:rows.filter(x=>x.result==="Loss").length,p:rows.filter(x=>x.result==="Push").length});const trendRows=[{date:"2026-12-02",result:"Win"},{date:"2026-12-05",result:"Loss"},{date:"2026-12-15",result:"Loss"},{date:"2026-12-01",result:"Win"},{date:"2026-12-16",result:"Win"},{date:"2026-12-06",result:"Pending"}];const spark=globalThis.SignalProfiles.trend14(trendRows,trendMetric,"2026-12-15");assert.equal(spark.values.length,15);assert.equal(spark.net,-1);assert.equal(spark.n,3);assert.equal(spark.direction,"down");assert.equal(globalThis.SignalProfiles.trend14([],trendMetric,"2026-12-15").n,0);console.log("14-day trend checks passed");

const cardPerson={kind:"person",feed:"Show"};const fallback=globalThis.SignalProfiles.cardTrend(cardPerson,[],trendRows,trendMetric,"2026-12-15");assert.equal(fallback.scope,"show");assert.equal(fallback.trend.net,-1);assert.equal(globalThis.SignalProfiles.cardTrend(cardPerson,trendRows,trendRows,trendMetric,"2026-12-15").scope,"individual");assert.equal(globalThis.SignalProfiles.cardTrend(cardPerson,[],[],trendMetric,"2026-12-15").scope,"none");console.log("Labeled fallback trend checks passed");

const healthDay="2026-12-16",healthTime="2026-12-16T12:00:00Z",healthPerson={name:"Matt Perrault",feed:"The Daily Juice"};
const healthRow={source:"The Daily Juice",coverage_date:healthDay,checked_at:healthTime,status:"partial",message:"Announced selections not fully verified.",selection_count:1};
assert.equal(P.podcastStatus(healthPerson,{podcastHealth:[healthRow]},healthDay,Date.parse(healthTime)).count,1);
assert.equal(P.podcastStatus(healthPerson,{podcastHealth:[healthRow]},healthDay,Date.parse(healthTime)).status,"partial");
assert.equal(P.podcastStatus(healthPerson,{podcastHealth:[healthRow]},"2026-12-17",Date.parse(healthTime)).count,null);
assert.equal(P.podcastStatus({name:"Lucy Burdge"},{},healthDay),null);

const rankedData={dataSource:"supabase",sources:[{name:"Sharp or Square"},{name:"The Daily Juice"}],history:[
 {...r,id:"rank-win",date:"2026-12-17",gameDate:"2026-12-16",settledDate:"2026-12-17",result:"Win"},
 {...r,id:"rank-loss",source:"Sharp or Square",handicapper:"Chad Millman",date:"2026-12-17",gameDate:"2026-12-16",settledDate:"2026-12-17",team:"C",opponent:"D",result:"Loss"},
 {...r,id:"rank-push",source:"The Daily Juice",handicapper:"Matt Perrault",date:"2026-12-17",gameDate:"2026-12-16",settledDate:"2026-12-17",team:"E",opponent:"F",result:"Push"},
 {...r,id:"rank-unverified",date:"2026-12-17",settledDate:"2026-12-17",team:"G",opponent:"H",attributionVerified:false,selectionVerified:false,result:"Win"},
 {...r,id:"rank-pending",date:"2026-12-17",settledDate:"2026-12-17",team:"I",opponent:"J",result:"Pending"},
 {...r,id:"rank-old",date:"2026-11-17",settledDate:"2026-11-17",team:"K",opponent:"L",result:"Win"}
]};
const recentLeaders=P.leaderboard(rankedData,x=>x.result,"30","2026-12-17");
assert.deepEqual(recentLeaders.map(x=>x.name),["Simon Hunter","Matt Perrault","Chad Millman"]);
assert.deepEqual(recentLeaders.map(x=>x.entries),[1,1,1]);
assert.deepEqual(recentLeaders[1].trend.points.map(p=>p.net),[0,0]);
assert.deepEqual(recentLeaders[2].trend.points.map(p=>p.net),[0,-1]);
assert.deepEqual(P.leaderboard(rankedData,x=>x.result,"7","2026-12-17").map(x=>x.name),recentLeaders.map(x=>x.name));
assert.ok(P.leaderboard(rankedData,x=>x.result,"all","2026-12-17").find(x=>x.name==="Simon Hunter").entries>1);
console.log("Verified graded leaderboard checks passed");

const curveData={...rankedData,history:[
 {...r,id:"curve-later",settledDate:"2026-12-17",team:"A1",opponent:"B1",result:"Loss"},
 {...r,id:"curve-first",settledDate:"2026-12-11",team:"A2",opponent:"B2",result:"Win"},
 {...r,id:"curve-same-day",settledDate:"2026-12-11",team:"A3",opponent:"B3",result:"Push"},
 {...r,id:"curve-old",settledDate:"2026-12-10",team:"A4",opponent:"B4",result:"Win"},
 {...r,id:"curve-future",settledDate:"2026-12-18",team:"A5",opponent:"B5",result:"Win"},
 {...r,id:"curve-provisional",settledDate:"2026-12-12",team:"A6",opponent:"B6",attributionVerified:false,result:"Win"},
 {...r,id:"curve-no-score",settledDate:"2026-12-13",team:"A7",opponent:"B7",scoreUrl:null,result:"Win"},
 {...r,id:"curve-invalid-date",settledDate:"2026-02-30",team:"A8",opponent:"B8",result:"Win"}
],pendingPicks:[{...r,id:"curve-pending",settledDate:"2026-12-14",team:"A9",opponent:"B9",result:"Win"}]};
const curve=P.leaderboard(curveData,x=>x.result,"7","2026-12-17")[0];
assert.equal(curve.entries,3);assert.equal(curve.trend.from,"2026-12-11");assert.equal(curve.trend.to,"2026-12-17");
assert.deepEqual(curve.trend.points.map(p=>p.date),["2026-12-11","2026-12-11","2026-12-17"]);
assert.equal(curve.trend.points[0].net,0);assert.equal(curve.trend.points[1].net,100/110);assert.equal(curve.trend.points.at(-1).net,curve.net);
const allCurve=P.leaderboard(curveData,x=>x.result,"all","2026-12-17")[0];
assert.equal(allCurve.entries,4);assert.equal(allCurve.trend.from,"2026-12-10");
const extended=P.leaderboard(curveData,x=>x.result,"30","2026-12-20")[0];
assert.equal(extended.trend.points.at(-1).date,"2026-12-20");assert.equal(extended.trend.points.at(-1).net,extended.net);
assert.deepEqual(P.leaderboard(curveData,x=>x.result,"all","2026-02-30"),[]);
console.log("Verified cumulative simulated unit trend checks passed");

const showData={history:[
 {...r,id:"show-win",source:"Shared Show",settledDate:"2026-12-17",result:"Win"},
 {...r,id:"show-win",source:"Shared Show",settledDate:"2026-12-17",result:"Win"},
 {...r,id:"show-loss",source:"Shared Show",settledDate:"2026-12-16",result:"Loss"},
 {...r,id:"other-win",source:"Other Show",settledDate:"2026-12-17",result:"Win"},
 {...r,id:"old-win",source:"Other Show",settledDate:"2026-11-01",result:"Win"},
 {...r,id:"no-score",source:"Shared Show",settledDate:"2026-12-17",scoreUrl:null,result:"Win"},
 {...r,id:"pending",source:"Shared Show",settledDate:"2026-12-17",result:"Pending"}
]};
const shows=P.showLeaderboard(showData,x=>x.result,"30","2026-12-17");
assert.deepEqual(shows.map(x=>x.name),["Other Show","Shared Show"]);
assert.deepEqual(shows.map(x=>x.entries),[1,2]);
assert.equal(shows[1].net,100/110-1);
assert.equal(shows[1].trend.points.at(-1).net,shows[1].net);
assert.equal(P.showLeaderboard(showData,x=>x.result,"all","2026-12-17")[0].entries,2);
assert.deepEqual(P.showLeaderboard(showData,x=>x.result,"all","2026-02-30"),[]);
console.log("Show-level fallback leaderboard checks passed");

// Source cards warn only on actual retrieval/processing failures.
for(const status of ["pending","partial","published","awaiting_release","episode_missing"])assert.equal(P.isPodcastFailure({status}),false);
for(const status of ["pipeline_error","feed_unavailable"])assert.equal(P.isPodcastFailure({status}),true);
assert.equal(P.isPodcastFailure(null),false);
