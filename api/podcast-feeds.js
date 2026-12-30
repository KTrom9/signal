const feeds=[
 {source:'The Daily Juice',url:'https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/58472ddd-be56-4002-8937-b2d70144b8d5/cddd4ab4-85f4-4769-9ca3-b2d70144b8ef/podcast.rss'},
 {source:'Sharp or Square',url:'https://omny.fm/shows/sharp-or-square/playlists/podcast.rss'},
 {source:'Kickoff with Boomer and Valenti',url:'https://rss.amperwave.net/v2/feed/audacynetwork/kickoff-with-boomer-and-valenti'},
 {source:'Sports Gambling Podcast',url:'https://feeds.simplecast.com/MqvHchJZ'},
 {source:'Big Bets On Campus',url:'https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/61403825-97cd-4547-b4f2-b3ec011d3f83/b96a4573-5dc1-4181-add2-b3ec011d3f8a/podcast.rss'}
];
export async function activeFeeds(fetcher=fetch,env=process.env){
 const url=env.SIGNAL_SUPABASE_URL,key=env.SIGNAL_SUPABASE_PUBLISHABLE_KEY;
 if(!url&&!key)return feeds;
 if(!url||!key)throw Error('Feed registry configuration is incomplete');
 const endpoint=new URL('/rest/v1/signal_retrieval_sources',url);
 endpoint.search=new URLSearchParams({select:'display_name,feed_url',platform:'eq.Podcast',enabled:'eq.true',order:'display_name.asc',limit:'100'}).toString();
 const headers={apikey:key,Accept:'application/json'};if(key.startsWith('eyJ'))headers.Authorization='Bearer '+key;
 const response=await fetcher(endpoint,{headers,signal:AbortSignal.timeout(8000)});
 if(!response.ok)throw Error('Feed registry unavailable');
 const rows=await response.json();
 if(!Array.isArray(rows))throw Error('Invalid feed registry response');
 const active=rows.flatMap(row=>{try{const url=new URL(row.feed_url);return url.protocol==='https:'&&!url.username&&!url.password&&typeof row.display_name==='string'&&row.display_name.trim()?[{source:row.display_name.trim(),url:url.href}]:[]}catch{return []}});
 if(!active.length)throw Error('Active feed registry is empty');
 return active;
}
function clean(s){return String(s||'').replace(/^<!\[CDATA\[|\]\]>$/g,'').replace(/&amp;/g,'&').replace(/&quot;/g,'"').replace(/&apos;|&#39;/g,"'").replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/<[^>]*>/g,'').trim().slice(0,600)}
function tag(xml,name){return clean(xml.match(new RegExp('<'+name+'(?:\\s[^>]*)?>([\\s\\S]*?)<\\/'+name+'>','i'))?.[1])}
export function latestItem(xml){const items=[...xml.matchAll(/<(?:item|entry)(?:\s[^>]*)?>([\s\S]*?)<\/(?:item|entry)>/gi)].map(m=>{const title=tag(m[1],'title'),p=Date.parse(tag(m[1],'pubDate')||tag(m[1],'published'));const videoId=tag(m[1],'yt:videoId');return {title,...(/^[a-zA-Z0-9_-]{11}$/.test(videoId)?{videoId}:{}),publishedAt:Number.isFinite(p)?new Date(p).toISOString():null}}).filter(x=>x.title&&x.publishedAt);return items.sort((a,b)=>Date.parse(b.publishedAt)-Date.parse(a.publishedAt))[0]||null}
// Reuse the public RSS request for the associated official podcast artwork.
// Only channel-level images are accepted, never episode-specific or executable URLs.
export function feedArtwork(xml){const channel=String(xml||"").split(/<(?:item|entry)(?:\s|>)/i)[0],itunes=channel.match(/<itunes:image\b[^>]*\bhref\s*=\s*["']([^"']+)["']/i)?.[1],rss=channel.match(/<image(?:\s[^>]*)?>([\s\S]*?)<\/image>/i)?.[1];const raw=clean(itunes||tag(rss||"","url"));try{const u=new URL(raw);return u.protocol==="https:"&&!u.username&&!u.password?u.href:null}catch{return null}}
export function feedUrl(value){
 const url=new URL(value),list=url.searchParams.get('list');
 if(['www.youtube.com','youtube.com'].includes(url.hostname)&&url.pathname==='/playlist'&&list&&/^[A-Za-z0-9_-]+$/.test(list)){
  return 'https://www.youtube.com/feeds/videos.xml?'+(list.startsWith('UU')&&list.length===24?'channel_id=UC'+list.slice(2):'playlist_id='+list);
 }
 return value;
}
async function check(f){try{const r=await fetch(feedUrl(f.url),{signal:AbortSignal.timeout(8500),headers:{'User-Agent':'SignalFeedMonitor/1.0','Accept':'application/rss+xml, application/xml, text/xml'}});if(!r.ok)throw Error('HTTP '+r.status);const xml=await r.text();const latest=latestItem(xml);if(!latest)throw Error('No valid items');return {source:f.source,status:'ok',latest,artwork:feedArtwork(xml)}}catch{return {source:f.source,status:'unavailable',latest:null}}}
export default async function handler(req,res){
 if(req.method!=='GET')return res.status(405).json({error:'Read only'});
 res.setHeader('X-Content-Type-Options','nosniff');
 try{
  const monitored=await activeFeeds();
  res.setHeader('Cache-Control','public, max-age=60, s-maxage=900, stale-while-revalidate=60');
  return res.status(200).json({checkedAt:new Date().toISOString(),feeds:await Promise.all(monitored.map(check))});
 }catch(error){
  res.setHeader('Cache-Control','no-store');
  return res.status(503).json({error:'Feed registry unavailable'});
 }
}
