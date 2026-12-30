import test from 'node:test';
import assert from 'node:assert/strict';
import {latestItem,feedUrl} from '../api/podcast-feeds.js';
test('Uploads playlist resolves to an Atom channel feed',()=>{
 assert.equal(feedUrl('https://www.youtube.com/playlist?list=UUH4on-ShrrZdKnjZDvbvFUw'),'https://www.youtube.com/feeds/videos.xml?channel_id=UCH4on-ShrrZdKnjZDvbvFUw');
 assert.equal(latestItem('<entry><title>A &amp; B</title><published>2026-12-30T10:00:00Z</published></entry>').title,'A & B');
 assert.equal(feedUrl('https://feeds.example/rss'),'https://feeds.example/rss');
});
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
test('A shifted stream timestamp does not create a second release',()=>{
 const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');
 const code=html.slice(html.indexOf('function renderFeed()'),html.indexOf('async function loadTeamAssets()',html.indexOf('function renderFeed()')));
 const latest=latestItem('<entry><yt:videoId>abcdefghijk</yt:videoId><title>Live</title><published>2026-12-30T23:18:05Z</published></entry>');
 const root={},row={source:'Channel',indexed:2,completed:1,bets:2,failed:1,latest_release:'2026-12-30T23:00:41Z',video_ids:['abcdefghijk']};
 const render=()=>vm.runInNewContext(code+';renderFeed()',{d:{feedProgress:[row]},feedState:{feeds:[{source:row.source,status:'ok',latest}]},$:()=>root,e:x=>x});
 render();
 assert.match(root.innerHTML,/Retrieval failed/);
 assert.doesNotMatch(root.innerHTML,/New release pending/);
 row.video_ids=[];
 render();
 assert.match(root.innerHTML,/New release pending/);
});
