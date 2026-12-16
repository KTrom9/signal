"""Public written card qualification; reuse the existing parser, scoreboard and grading.
No login, paid APIs, raw HTML retention, or production writes."""
import datetime as dt
import hashlib
import html
import json
import pathlib
import re
import urllib.parse
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor

class Article(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks=[];self.links=[];self.meta={};self.current=None;self.ignored=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style"):self.ignored+=1;return
        if self.ignored:return
        if tag=="meta":
            key=a.get("property") or a.get("name")
            if key and a.get("content"):self.meta[key]=a["content"]
        if tag=="a" and a.get("href"):self.links.append(a["href"])
        if tag in ("h1","h2","h3","h4","li"):
            if self.current:self.flush()
            self.current=[tag,[]]
    def handle_endtag(self,tag):
        if tag in ("script","style"):
            self.ignored=max(0,self.ignored-1);return
        if not self.ignored and self.current and self.current[0]==tag:self.flush()
    def handle_data(self,data):
        if self.current and not self.ignored:self.current[1].append(data)
    def flush(self):
        tag,parts=self.current
        self.blocks.append((tag," ".join("".join(parts).split())))
        self.current=None

def parse(raw):
    a=Article();a.feed(raw.decode("utf-8",errors="replace"))
    if a.current:a.flush()
    return a

def date_from_url(url):
    m=re.search(r"/(\d{4})/(\d{2})/(\d{2})/",urllib.parse.urlsplit(url).path)
    if not m:return None
    try:return dt.date(*map(int,m.groups()))
    except ValueError:return None

def allowed_article(url,base,probe,origins,now):
    url=urllib.parse.urljoin(base,url)
    p=urllib.parse.urlsplit(url)
    url=urllib.parse.urlunsplit((p.scheme,p.netloc,p.path,"",""))
    day=date_from_url(url)
    if not probe.allowed(url,origins) or not day:return None
    if not now.astimezone(probe.ZONE).date()-dt.timedelta(days=59)<=day<=now.astimezone(probe.ZONE).date():return None
    if not re.search(r"(?:picks?|prediction|best-bets)",p.path,re.I):return None
    return url

def card_rows(article,show,extractor):
    cfg=show["writtenCards"]
    names={name.casefold():name for name in cfg["identityProfiles"]}
    headings={h.casefold() for h in cfg["headings"]}
    active=False;out=[]
    for tag,text in article.blocks:
        if tag.startswith("h"):
            active=text.casefold() in headings
            continue
        if not active or tag!="li":continue
        prefix,sep,body=text.partition(":")
        name=re.sub(r"\s*\(@[A-Za-z0-9_]+\)\s*$","",prefix).strip().casefold()
        if not sep or name not in names or not body.strip():continue
        owner=names[name]
        # A named card can be a prediction rather than a personally placed wager.
        if extractor.research_intent(body) not in ("recommendation","reported_personal_wager"):continue
        for c in extractor.declarations({"complete":True,"segments":[{"start":0,"text":"Give me "+body.strip()}]}):
            c.update(verifiedSpeaker=owner,speakerLabel=None,selectionIntent="published_named_prediction",attributionReason="publisher_named_card",
                     attributionEvidence={"person":owner,"method":"publisher_named_card","profileUrl":cfg["identityProfiles"][owner]},
                     quotation=text[:240],context=text)
            out.append(c)
    return out

def run(shows,now,probe,extractor,verify_records,bounded_candidate,output):
    grader=probe.module("score-candidates.py","grader")
    work=[];summaries=[]
    for show in shows:
        cfg=show.get("writtenCards")
        if not cfg:continue
        origins=tuple(cfg["origins"]);seen=set();pages={};errors=[];discovered=set()
        # Existing RSS discovery provides episode landing pages; public article
        # links on those pages lead to individual named matchup cards.
        original_limit=probe.LIMIT
        try:
            probe.LIMIT=min(48*1024*1024,int(cfg.get("feedMaxBytes",original_limit)))
            _,rows=probe.parse_feed(probe.fetch(show["observedFeedUrl"],tuple(cfg["feedOrigins"])),now)
        except Exception as exc:
            rows=[];errors.append("feed: "+type(exc).__name__+": "+str(exc)[:120])
        finally:
            probe.LIMIT=original_limit
        seeds=list(cfg["discoverySeeds"])+[r["link"] for r in rows if probe.allowed(r["link"],origins)]
        def fetch_page(url):
            try:return url,parse(probe.fetch(url,origins)),None
            except Exception as exc:return url,None,type(exc).__name__+": "+str(exc)[:120]
        queue=list(dict.fromkeys(seeds));cap=int(cfg["maxArticles"])
        for depth in range(3):
            queue=[u for u in queue if u not in seen][:max(0,cap-len(seen))]
            if not queue:break
            seen.update(queue);next_urls=set()
            with ThreadPoolExecutor(max_workers=4) as pool:
                for url,article,error in pool.map(fetch_page,queue):
                    if error:errors.append(url+": "+error);continue
                    pages[url]=article
                    for link in article.links:
                        u=allowed_article(link,url,probe,origins,now)
                        if u:discovered.add(u);next_urls.add(u)
            queue=sorted(next_urls-seen,reverse=True)
        profiles={}
        for name,url in cfg["identityProfiles"].items():
            try:
                a=parse(probe.fetch(url,origins));profiles[name]=any(tag=="h1" and name.casefold() in text.casefold() for tag,text in a.blocks)
            except Exception:profiles[name]=False
        for url,article in pages.items():
            leads=card_rows(article,show,extractor)
            if not leads:continue
            title=next((t for tag,t in article.blocks if tag=="h1"),"")
            # Only a timezone-aware publisher timestamp can establish pregame publication.
            raw=article.meta.get("article:published_time") or article.meta.get("og:published_time")
            try:
                pub=extractor.iso(raw)
                if pub.tzinfo is None or pub>now:raise ValueError("untrusted time")
                if pub.astimezone(probe.ZONE).date()<now.astimezone(probe.ZONE).date()-dt.timedelta(days=59):raise ValueError("outside window")
                timestamp=pub.isoformat()
            except (ValueError,TypeError,AttributeError):timestamp=None
            row={"id":hashlib.sha256(url.encode()).hexdigest()[:24],"link":url,"published":timestamp,"title":title}
            evidence=[]
            for c in leads:
                e=bounded_candidate(c,show,row,None);e["publicationFormat"]="written_named_card";e["identityProfileMatched"]=profiles.get(c["verifiedSpeaker"],False)
                e["attributionStatus"]="publisher_card_and_profile" if e["identityProfileMatched"] else "named_card_profile_unconfirmed"
                if not timestamp:e.update(matchStatus="unresolved",matchReason="missing_exact_publisher_timestamp")
                evidence.append(e)
            record={"sourceId":show["id"],"publicationUrl":url,"publishedAt":timestamp,"title":title,"candidates":evidence}
            work.append((record,leads,row))
        summaries.append({"sourceId":show["id"],"rssEpisodes":len(rows),"pagesAttempted":len(seen),"pagesFetched":len(pages),"articleLinksDiscovered":len(discovered),"linksNotAttempted":len(discovered-seen),"pendingArticleUrls":sorted(discovered-seen),"profileMatches":profiles,"errors":errors})
    eligible=[x for x in work if x[2]["published"]]
    eligible.sort(key=lambda x:x[2]["published"],reverse=True)
    requests=verify_records(eligible,extractor,grader,now,max_requests=120)
    candidates=[c for r,_,_ in work for c in r["candidates"]]
    # Count duplicate evidence by person AND event, not by podcast. Never
    # collapse different people who chose the same team or opposing sides.
    groups={}
    for c in candidates:
        if c.get("matchStatus")!="independently_matched" or not c.get("identityProfileMatched"):continue
        sides=sorted([c["team"],c["opponent"]]) if c["market"]=="totals" else [c["team"]]
        key=(c["verifiedSpeaker"],c["sport"],c["eventId"],c["market"],tuple(sides),c.get("direction"),c.get("line"))
        groups.setdefault(key,[]).append(c)
    total={"namedCards":len(work),"namedDeclarations":len(candidates),"profileCorroborated":sum(c["identityProfileMatched"] for c in candidates),
           "eventMatched":sum(c.get("matchStatus")=="independently_matched" for c in candidates),"provisionallyGraded":sum("provisionalGrade" in c for c in candidates),
           "uniqueMatchedPersonSelections":len(groups),"repeatEvidence":sum(len(g)-1 for g in groups.values()),"scoreboardRequests":requests,"publishedSelections":0}
    pathlib.Path(output).write_text(json.dumps({"asOf":now.isoformat(),"mode":"qualification_only","sources":summaries,"totals":total,"publications":[r for r,_,_ in work]},indent=2)+"\n")
    print("WRITTEN_CARD_TOTAL "+json.dumps(total),flush=True)
    for s in summaries:print("WRITTEN_CARD_SOURCE "+json.dumps({**{k:v for k,v in s.items() if k!="pendingArticleUrls"},"errors":s["errors"][:5],"errorCount":len(s["errors"])}),flush=True)

def test(extractor):
    show={"writtenCards":{"headings":["Our Picks"],"identityProfiles":{"Example Analyst":"https://example.org/person","Second Analyst":"https://example.org/second"}}}
    a=parse(b"<h1>NBA Best Bets</h1><h2>Our Picks</h2><ul><li><a>Example Analyst (@handle)</a>: Lakers -3</li><li>Second Analyst: Lakers -3</li><li>Unknown Guest: Bulls +3</li><li>Example Analyst: maybe Bulls +3</li></ul><h2>Recap</h2><li>Example Analyst: Celtics -3</li>")
    rows=card_rows(a,show,extractor)
    assert len(rows)==2 and {r["verifiedSpeaker"] for r in rows}=={"Example Analyst","Second Analyst"}
    assert all(r["selectionIntent"]=="published_named_prediction" for r in rows)
    print("Named card ownership fixtures passed")
