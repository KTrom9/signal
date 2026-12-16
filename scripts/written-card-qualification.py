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
        self.blocks=[];self.links=[];self.meta={};self.current=None;self.ignored=0;self.byline_links=[];self.after_title=False;self.before_body=True;self.anchor=None;self.structured=[];self.ld=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style"):
            if tag=="script" and a.get("type","").lower()=="application/ld+json":self.ld=[]
            self.ignored+=1;return
        if self.ignored:return
        if tag=="meta":
            key=a.get("property") or a.get("name")
            if key and a.get("content"):self.meta[key]=a["content"]
        if tag=="a" and a.get("href"):
            self.links.append(a["href"])
            if self.after_title and self.before_body:self.anchor=[a["href"],[]]
        if tag=="h1":self.after_title=True
        if tag in ("h2","h3","h4","p") and self.after_title:self.before_body=False
        if tag in ("h1","h2","h3","h4","li","p"):
            if self.current:self.flush()
            self.current=[tag,[]]
    def handle_endtag(self,tag):
        if tag in ("script","style"):
            if tag=="script" and self.ld is not None:
                try:self.structured.append(json.loads("".join(self.ld)))
                except (ValueError,TypeError):pass
                self.ld=None
            self.ignored=max(0,self.ignored-1);return
        if tag=="a" and self.anchor:
            self.byline_links.append((self.anchor[0]," ".join("".join(self.anchor[1]).split())));self.anchor=None
        if not self.ignored and self.current and self.current[0]==tag:self.flush()
    def handle_data(self,data):
        if self.ld is not None:self.ld.append(data)
        if self.anchor and not self.ignored:self.anchor[1].append(data)
        if self.current and not self.ignored:self.current[1].append(data)
    def flush(self):
        tag,parts=self.current
        self.blocks.append((tag," ".join("".join(parts).split())))
        self.current=None

def parse(raw):
    a=Article();a.feed(raw.decode("utf-8",errors="replace"))
    if a.current:a.flush()
    return a

def structured_nodes(article):
    def walk(v):
        if isinstance(v,list):
            for x in v:yield from walk(x)
        elif isinstance(v,dict):
            yield v
            for key in ("@graph","mainEntity","itemListElement","item"):
                if key in v:yield from walk(v[key])
    for v in article.structured:yield from walk(v)

def structured_article(article):
    rows=[v for v in structured_nodes(article) if v.get("@type") in ("Article","NewsArticle","BlogPosting") and isinstance(v.get("headline"),str)]
    return rows[0] if len(rows)==1 else {}

def date_from_url(url):
    m=re.search(r"/(\d{4})/(\d{2})/(\d{2})/",urllib.parse.urlsplit(url).path)
    if not m:return None
    try:return dt.date(*map(int,m.groups()))
    except ValueError:return None

def allowed_article(url,base,probe,origins,now,adapter=None):
    url=urllib.parse.urljoin(base,url)
    p=urllib.parse.urlsplit(url)
    url=urllib.parse.urlunsplit((p.scheme,p.netloc,p.path,"",""))
    day=date_from_url(url)
    if not probe.allowed(url,origins):return None
    if adapter=="single_author_article":
        if re.fullmatch(r"/article/author/[^/]+/page/[1-4]/?",p.path):return url
        if re.fullmatch(r"/(?:nfl|nba|ncaaf|ncaab|nhl|mlb|content)/[^/]+(?:/embed)?/?",p.path) and re.search(r"(?:prediction|picks?|best-bets)",p.path,re.I) and not re.search(r"(?:parlay|prop|futures|teaser)",p.path,re.I):return url.rstrip("/")
        return None
    if not day:return None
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

def author_card_rows(article,show,extractor):
    cfg=show["writtenCards"]
    profiles=cfg["identityProfiles"]
    def path(url):return urllib.parse.urlsplit(urllib.parse.urljoin("https://www.actionnetwork.com",url)).path.rstrip("/")
    known={path(url):name for name,url in profiles.items()}
    # Require exact author profile link AND displayed byline, confined to
    # the article header. Multi-author or editorial bylines are unresolved.
    authors=[(path(u),t) for u,t in article.byline_links if path(u).startswith("/article/author/") and t]
    schema=structured_article(article)
    if not authors and schema:
        author=schema.get("author",[])
        if isinstance(author,dict):author=[author]
        if isinstance(author,list) and len(author)==1 and isinstance(author[0],dict):
            a=author[0];u=a.get("url") or a.get("@id");n=a.get("name")
            if isinstance(u,str) and isinstance(n,str) and urllib.parse.urlsplit(urllib.parse.urljoin("https://www.actionnetwork.com",u)).hostname in ("www.actionnetwork.com","actionnetwork.com"):authors=[(path(u),n)]
    if len(set(authors))!=1:return []
    url,name=authors[0]
    if known.get(url)!=name:return []
    rows=[];seen=set();active=False
    title=next((v for tag,v in article.blocks if tag=="h1"),schema.get("headline",""))
    blocks=list(article.blocks)
    if isinstance(schema.get("articleBody"),str):blocks.extend(("p",x.strip()) for x in schema["articleBody"].splitlines() if x.strip())
    for tag,text in blocks:
        if re.search(r"^(?:about the author|top stories|related articles)",text,re.I):break
        if tag.startswith("h"):
            active=bool(re.search(r"\b(?:prediction|picks?)\b",text,re.I)) and not re.search(r"\b(?:odds|trends|props|parlay|preview)\b",text,re.I)
            continue
        if tag not in ("p","li"):continue
        m=re.fullmatch(r"(?:pick|(?:[A-Za-z0-9 .&'’-]+ (?:vs\.?|at) [A-Za-z0-9 .&'’-]+ pick)):\s*([A-Za-z][A-Za-z0-9 .&'’-]{1,55}?)\s+([+-]\d{1,2}(?:\.\d+)?)(?:\s*\(([+-]\d{3,4})(?:,\s*[A-Za-z0-9 ]+)?\))?[.!]?",text,re.I)
        if not m or (not active and not text.lower().startswith("pick:")):continue
        team,line,price=m.groups()
        if not re.search(r"\b"+re.escape(team)+r"\b",title,re.I):continue
        if not re.search(r"\b(?:vs\.?|at)\b",title,re.I):continue
        k=(team.casefold(),float(line))
        if k in seen:continue
        seen.add(k)
        for c in extractor.declarations({"complete":True,"segments":[{"start":0,"text":"Give me "+team+" "+line}]}):
            if c["market"]!="spreads":continue
            c.update(verifiedSpeaker=name,speakerLabel=None,selectionIntent="published_named_prediction",attributionReason="publisher_named_card",
                     attributionEvidence={"person":name,"method":"single_author_header_and_explicit_pick","profileUrl":profiles[name]},
                     quotation=(name+": "+team+" "+line+(" ("+price+")" if price else ""))[:240],context=title+" "+text,conversationalEvidence=True)
            if price:c["quotedPrice"]=int(price)
            rows.append(c)
    # A single-match article with conflicting line versions is held entirely.
    return rows if len(rows)==1 else []

def retrieval_status(article):
    if structured_article(article) or any(t=="h1" and v for t,v in article.blocks):return "readable"
    if not article.blocks and not article.links and not article.structured:return "empty_or_unreadable_response"
    return "unsupported_page_structure"

def feed_article_urls(rows,probe,origins,now,adapter):
    urls=set()
    for row in rows:
        for link in row.get("articleLinks",[])+re.findall(r'https://[^\s<>"\']+',row.get("description",""))[:100]:
            u=allowed_article(link.rstrip(".,);"),row["link"],probe,origins,now,adapter)
            if u:urls.add(u)
    return sorted(urls)

def run(shows,now,probe,extractor,verify_records,bounded_candidate,output):
    grader=probe.module("score-candidates.py","grader")
    work=[];summaries=[]
    for show in shows:
        cfg=show.get("writtenCards")
        if not cfg:continue
        access=cfg.get("websiteAccess",{})
        if access.get("status")=="permission_required":
            summaries.append({"sourceId":show["id"],"status":"permission_required","accessReview":access,"rssEpisodes":0,"pagesAttempted":0,"pagesFetched":0,"readablePages":0,"rssArticleLinks":0,"retrievalFailures":[],"articleLinksDiscovered":0,"linksNotAttempted":0,"pendingArticleUrls":[],"unresolvedArticleUrls":[],"profileMatches":{},"errors":[]})
            continue
        origins=tuple(cfg["origins"]);seen=set();pages={};errors=[];discovered=set();unreadable=[]
        # Existing RSS discovery provides episode landing pages; public article
        # links on those pages lead to individual named matchup cards.
        feed_receipt={"status":"unavailable"}
        try:
            limit=min(48*1024*1024,int(cfg.get("feedMaxBytes",probe.LIMIT)))
            feed,feed_receipt=probe.retrieve(show["observedFeedUrl"],tuple(cfg["feedOrigins"]),kind="feed",limit=limit,decoder=lambda raw:probe.parse_feed(raw,now),validator=lambda parsed:"readable" if parsed[0] else "feed_identity_missing")
            if feed is None:raise ValueError(feed_receipt["status"])
            _,rows=feed
        except Exception as exc:
            rows=[];errors.append("feed: "+type(exc).__name__+": "+str(exc)[:120])
        rss_links=feed_article_urls(rows,probe,origins,now,cfg.get("adapter"))
        discovered.update(rss_links)
        seeds=list(cfg["discoverySeeds"])+rss_links+[r["link"] for r in rows if probe.allowed(r["link"],origins)]
        def fetch_page(url):
            article,receipt=probe.retrieve(url,origins,kind="article",decoder=parse,validator=retrieval_status if cfg.get("adapter") else None)
            return url,article,receipt
        queue=list(dict.fromkeys(seeds));cap=int(cfg["maxArticles"])
        for depth in range(3):
            queue=[u for u in queue if u not in seen][:max(0,cap-len(seen))]
            if not queue:break
            seen.update(queue);next_urls=set()
            with ThreadPoolExecutor(max_workers=4) as pool:
                for url,article,receipt in pool.map(fetch_page,queue):
                    if article is None:
                        unreadable.append(receipt);continue
                    pages[url]=article
                    for link in article.links+[v["url"] for v in structured_nodes(article) if isinstance(v.get("url"),str)]:
                        u=allowed_article(link,url,probe,origins,now,cfg.get("adapter"))
                        if u:discovered.add(u);next_urls.add(u)
            queue=sorted(next_urls-seen,reverse=True)
        profiles={}
        for name,url in cfg["identityProfiles"].items():
            try:
                a=pages.get(url)
                if a is None and url in seen:profiles[name]=False;continue
                if a is None:a=parse(probe.fetch(url,origins))
                profiles[name]=any(tag=="h1" and name.casefold()==text.strip().casefold() for tag,text in a.blocks) or any(v.get("@type")=="Person" and v.get("name")==name and v.get("url")==url for v in structured_nodes(a))
            except Exception:profiles[name]=False
        for url,article in pages.items():
            leads=author_card_rows(article,show,extractor) if cfg.get("adapter")=="single_author_article" else card_rows(article,show,extractor)
            if not leads:continue
            title=next((t for tag,t in article.blocks if tag=="h1"),structured_article(article).get("headline",""))
            if cfg.get("adapter")=="single_author_article":
                sport=urllib.parse.urlsplit(url).path.split("/")[1].upper()
                if sport in ("NFL","NBA","NCAAF","NCAAB","NHL","MLB"):title=sport+" "+title
            # Only a timezone-aware publisher timestamp can establish pregame publication.
            raw=article.meta.get("article:published_time") or article.meta.get("og:published_time") or structured_article(article).get("datePublished")
            modified=article.meta.get("article:modified_time") or structured_article(article).get("dateModified")
            if cfg.get("adapter")=="single_author_article" and modified:
                try:
                    if extractor.iso(modified)>extractor.iso(raw):raw=modified
                except (ValueError,TypeError,AttributeError):raw=None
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
        summaries.append({"sourceId":show["id"],"rssEpisodes":len(rows),"pagesAttempted":len(seen),"pagesFetched":len(pages)+sum(bool(x.get("httpStatus")==200) for x in unreadable),"readablePages":len(pages),"rssArticleLinks":len(rss_links),"retrievalFailures":unreadable,"articleLinksDiscovered":len(discovered),"linksNotAttempted":len(discovered-seen),"pendingArticleUrls":sorted(discovered-seen),"unresolvedArticleUrls":sorted({x["url"] for x in unreadable}),"retrievalContract":"v1","feedRetrieval":feed_receipt,"profileMatches":profiles,"pageDiagnostics":[{"url":u,"headings":sum(t=="h1" for t,_ in a.blocks),"links":len(a.links),"structuredNodes":sum(1 for _ in structured_nodes(a)),"hasArticle":bool(structured_article(a))} for u,a in list(pages.items())[:6]] if cfg.get("adapter") else [],"errors":errors})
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
    for s in summaries:print("WRITTEN_CARD_SOURCE "+json.dumps({**{k:v for k,v in s.items() if k!="pendingArticleUrls"},"errors":s["errors"][:5],"errorCount":len(s["errors"]),"retrievalFailures":s["retrievalFailures"][:6],"retrievalFailureCount":len(s["retrievalFailures"])}),flush=True)

def test(extractor):
    show={"writtenCards":{"headings":["Our Picks"],"identityProfiles":{"Example Analyst":"https://example.org/person","Second Analyst":"https://example.org/second"}}}
    a=parse(b"<h1>NBA Best Bets</h1><h2>Our Picks</h2><ul><li><a>Example Analyst (@handle)</a>: Lakers -3</li><li>Second Analyst: Lakers -3</li><li>Unknown Guest: Bulls +3</li><li>Example Analyst: maybe Bulls +3</li></ul><h2>Recap</h2><li>Example Analyst: Celtics -3</li>")
    rows=card_rows(a,show,extractor)
    assert len(rows)==2 and {r["verifiedSpeaker"] for r in rows}=={"Example Analyst","Second Analyst"}
    assert all(r["selectionIntent"]=="published_named_prediction" for r in rows)
    b=parse(b'<h1>NBA Hawks vs Blazers Prediction</h1><a href="/article/author/example">Example Analyst</a><h2>Hawks vs Blazers Prediction</h2><li>Hawks vs Blazers pick: Hawks +1.5 (-112)</li><h2>Odds</h2><li>Blazers -1.5</li>')
    show["writtenCards"]["identityProfiles"]={"Example Analyst":"https://www.actionnetwork.com/article/author/example"}
    a=author_card_rows(b,show,extractor)
    assert len(a)==1 and a[0]["verifiedSpeaker"]=="Example Analyst" and a[0]["quotedPrice"]==-112
    schema={"@type":"NewsArticle","headline":"NBA Hawks vs Blazers Prediction","author":{"name":"Example Analyst","url":"https://www.actionnetwork.com/article/author/example"},"articleBody":"Pick: Hawks +1.5 (-112)"}
    b=parse(('<script type="application/ld+json">'+json.dumps(schema)+'</script>').encode())
    assert len(author_card_rows(b,show,extractor))==1
    schema["author"]=[schema["author"],{"name":"Other"}]
    assert not author_card_rows(parse(('<script type="application/ld+json">'+json.dumps(schema)+'</script>').encode()),show,extractor)
    assert retrieval_status(parse(b"<html><script>void 0</script></html>"))=="empty_or_unreadable_response"
    assert retrieval_status(parse(b"<h1>Article</h1>"))=="readable"
    print("Named card ownership fixtures passed")
