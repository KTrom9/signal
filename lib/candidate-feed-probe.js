import './research-registry.js';
const clean=s=>String(s||'').replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g,'$1').replace(/<[^>]*>/g,' ').replace(/&amp;/g,'&').replace(/&quot;/g,'"').replace(/&#39;|&apos;/g,"'").replace(/\s+/g,' ').trim();
const tag=(xml,name)=>clean(xml.match(new RegExp('<'+name+'(?:\\s[^>]*)?>([\\s\\S]*?)<\\/'+name+'>','i'))?.[1]);
export function inspect(xml){
 const rows=[...xml.matchAll(/<item(?:\s[^>]*)?>([\s\S]*?)<\/item>/gi)].map(m=>{const x=m[1],t=Date.parse(tag(x,'pubDate')),d=tag(x,'description')||tag(x,'content:encoded');return {title:tag(x,'title'),publishedAt:Number.isFinite(t)?new Date(t).toISOString():null,descriptionChars:d.length,transcriptLinks:[...x.matchAll(/<(?:podcast:)?transcript\b[^>]*\burl=["']https:\/\/[^"']+["'][^>]*>/gi)].length,hasPickLanguage:/\b(my|our) (?:official |best |top )?(?:picks?|bets?|wagers?)\b/i.test(d),hasLineLike:/\b(?:over|under)\s+\d+(?:\.\d+)?|\s[+-]\d+(?:\.\d+)?\b/i.test(d),hasRecapLanguage:/\b(?:record|last week|losing|down|losses)\b/i.test(d)} }).filter(x=>x.title&&x.publishedAt).sort((a,b)=>Date.parse(b.publishedAt)-Date.parse(a.publishedAt));
 return {episodeCount:rows.length,sample:rows.slice(0,5),transcriptEpisodes:rows.filter(x=>x.transcriptLinks>0).length,descriptionCandidates:rows.filter(x=>x.hasPickLanguage&&x.hasLineLike).length};
}
export async function probe(s,fetcher=fetch){try{
 const r=await fetcher(s.feedUrl,{redirect:'error',signal:AbortSignal.timeout(8000),headers:{'Accept':'application/rss+xml, application/xml, text/xml','User-Agent':'SignalCandidateValidation/1.0'}});
 if(!r.ok)return {personId:s.id,status:'http_'+r.status};
 const reader=r.body?.getReader();if(!reader)return {personId:s.id,status:'empty'};
 let size=0,parts=[];while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>4*1024*1024){await reader.cancel();return {personId:s.id,status:'size_limit'}}parts.push(value)}
 const xml=Buffer.concat(parts.map(x=>Buffer.from(x))).toString('utf8');const detail=inspect(xml);return {personId:s.id,status:detail.episodeCount?'reachable':'no_valid_episodes',...detail};
 }catch{return {personId:s.id,status:'unavailable_or_redirect'}}}
export const feeds=globalThis.SignalResearchRegistry.filter(s=>['person:eric-wright','person:matt-watson'].includes(s.id)&&s.feedUrl);
