const feeds=[
 {source:'The Daily Juice',url:'https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/58472ddd-be56-4002-8937-b2d70144b8d5/cddd4ab4-85f4-4769-9ca3-b2d70144b8ef/podcast.rss'},
 {source:'Sharp or Square',url:'https://omny.fm/shows/sharp-or-square/playlists/podcast.rss'},
 {source:'Kickoff with Boomer and Valenti',url:'https://rss.amperwave.net/v2/feed/audacynetwork/kickoff-with-boomer-and-valenti'},
 {source:'Sports Gambling Podcast',url:'https://feeds.simplecast.com/MqvHchJZ'},
 {source:'Big Bets On Campus',url:'https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/61403825-97cd-4547-b4f2-b3ec011d3f83/b96a4573-5dc1-4181-add2-b3ec011d3f8a/podcast.rss'}
];
function clean(s){return String(s||'').replace(/^<!\[CDATA\[|\]\]>$/g,'').replace(/&amp;/g,'&').replace(/&quot;/g,'"').replace(/&apos;|&#39;/g,"'").replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/<[^>]*>/g,'').trim().slice(0,600)}
function tag(xml,name){return clean(xml.match(new RegExp('<'+name+'(?:\\s[^>]*)?>([\\s\\S]*?)<\\/'+name+'>','i'))?.[1])}
export function latestItem(xml){const items=[...xml.matchAll(/<item(?:\s[^>]*)?>([\s\S]*?)<\/item>/gi)].map(m=>{const title=tag(m[1],'title'),p=Date.parse(tag(m[1],'pubDate'));return {title,publishedAt:Number.isFinite(p)?new Date(p).toISOString():null}}).filter(x=>x.title&&x.publishedAt);return items.sort((a,b)=>Date.parse(b.publishedAt)-Date.parse(a.publishedAt))[0]||null}
// Reuse the public RSS request for the associated official podcast artwork.
// Only channel-level images are accepted, never episode-specific or executable URLs.
export function feedArtwork(xml){const channel=String(xml||"").split(/<item(?:\s|>)/i)[0],itunes=channel.match(/<itunes:image\b[^>]*\bhref\s*=\s*["']([^"']+)["']/i)?.[1],rss=channel.match(/<image(?:\s[^>]*)?>([\s\S]*?)<\/image>/i)?.[1];const raw=clean(itunes||tag(rss||"","url"));try{const u=new URL(raw);return u.protocol==="https:"&&!u.username&&!u.password?u.href:null}catch{return null}}
async function check(f){try{const r=await fetch(f.url,{signal:AbortSignal.timeout(8500),headers:{'User-Agent':'SignalFeedMonitor/1.0','Accept':'application/rss+xml, application/xml, text/xml'}});if(!r.ok)throw Error('HTTP '+r.status);const xml=await r.text();const latest=latestItem(xml);if(!latest)throw Error('No valid items');return {source:f.source,status:'ok',latest,artwork:feedArtwork(xml)}}catch{return {source:f.source,status:'unavailable',latest:null}}}
export default async function handler(req,res){if(req.method!=='GET')return res.status(405).json({error:'Read only'});res.setHeader('Cache-Control','public, max-age=60, s-maxage=900, stale-while-revalidate=60');res.setHeader('X-Content-Type-Options','nosniff');return res.status(200).json({checkedAt:new Date().toISOString(),feeds:await Promise.all(feeds.map(check))})}
