"""Common bounded public-source retrieval contract. No access-control bypass.
Payloads are ephemeral; callers persist only receipts and qualified evidence."""
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_LIMIT=12*1024*1024
MAX_LIMIT=110*1024*1024
USER_AGENT="SignalResearch/1.0 (public source qualification)"
TRANSIENT={408,500,502,503,504}

def allowed(url,domains):
    try:
        p=urllib.parse.urlsplit(url);host=p.hostname or ""
        return p.scheme=="https" and p.username is None and p.password is None and p.port in (None,443) and any(host==d or host.endswith("."+d) for d in domains)
    except (TypeError,ValueError):return False

class RetrievalError(ValueError):
    def __init__(self,status,receipt):
        super().__init__(status);self.status=status;self.receipt=receipt

def transport(url,domains,limit,timeout):
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            if not allowed(newurl,domains):raise RetrievalError("origin_not_approved",{})
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    req=urllib.request.Request(url,headers={"User-Agent":USER_AGENT})
    with urllib.request.build_opener(Redirect()).open(req,timeout=timeout) as res:
        final=res.geturl()
        if not allowed(final,domains):raise RetrievalError("origin_not_approved",{})
        declared=res.headers.get("Content-Length")
        if declared and declared.isdigit() and int(declared)>limit:raise RetrievalError("size_limit",{})
        return res.read(limit+1),res.status,final,res.headers.get("Content-Type","").split(";")[0]

def retrieve(url,domains,*,kind="document",limit=DEFAULT_LIMIT,timeout=20,decoder=None,validator=None,fetcher=transport,sleep=time.sleep):
    """Return (parsed payload or None, safe diagnostic receipt).
    Only transient transport failures receive one retry; 401/403/429 and
    unreadable content require an approved alternate source, not evasion."""
    receipt={"url":url,"kind":kind,"status":"origin_not_approved","attempts":0}
    if not allowed(url,domains):return None,receipt
    if not isinstance(limit,int) or not 1<=limit<=MAX_LIMIT or not 1<=timeout<=45:raise ValueError("Invalid retrieval bounds")
    for attempt in (1,2):
        receipt["attempts"]=attempt
        retry=False
        try:
            raw,status,final,content_type=fetcher(url,domains,limit,timeout)
            receipt.update(httpStatus=status,finalUrl=final,contentType=content_type,bytes=len(raw))
            if not allowed(final,domains):raise RetrievalError("origin_not_approved",{})
            if status!=200:raise RetrievalError("unexpected_http_status",{})
            if len(raw)>limit:raise RetrievalError("size_limit",{})
            if not raw.strip():raise RetrievalError("empty_response",{})
            try:
                parsed=decoder(raw) if decoder else raw
            except (ValueError,TypeError,UnicodeError,SyntaxError,KeyError):
                raise RetrievalError("unsupported_or_invalid_payload",{}) from None
            if validator:
                verdict=validator(parsed)
                if verdict!="readable":raise RetrievalError(verdict,{})
            receipt["status"]="readable"
            return parsed,receipt
        except urllib.error.HTTPError as exc:
            receipt["httpStatus"]=exc.code
            receipt["status"]={401:"access_restricted",403:"access_restricted",404:"not_found",410:"not_found",429:"rate_limited"}.get(exc.code,"http_error")
            retry=exc.code in TRANSIENT and not exc.headers.get("Retry-After")
        except RetrievalError as exc:receipt["status"]=exc.status
        except (urllib.error.URLError,TimeoutError,OSError):
            receipt["status"]="transport_unavailable";retry=True
        if not retry or attempt==2:break
        sleep(.5)
    return None,receipt

def fetch(url,domains,*,limit=DEFAULT_LIMIT,timeout=20):
    payload,receipt=retrieve(url,domains,limit=limit,timeout=timeout)
    if payload is None:raise RetrievalError(receipt["status"],receipt)
    return payload

def publication_routes(row,domains,max_routes=6):
    """Primary publisher-advertised transcripts, then approved equivalent editions.
    An alternative must be explicitly linked to this publication, not inferred from
    a similar title. A separate episode/post remains independent evidence."""
    import datetime as dt
    def stamp(value):
        try:
            t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
            return t if t.tzinfo is not None else None
        except (AttributeError,TypeError,ValueError):return None
    out=[];seen=set()
    def append(route):
        if route["url"] not in seen and len(out)<max_routes:
            seen.add(route["url"]);out.append(route)
    for link in row.get("transcripts",[])[:3]:
        if isinstance(link,dict) and isinstance(link.get("url"),str):
            append({"url":link["url"],"domains":tuple(domains),"platform":"publisher_transcript","publicationUrl":row["link"],"publishedAt":row["published"],"relation":"publisher_advertised"})
    for link in row.get("equivalentTranscripts",[])[:12]:
        if not isinstance(link,dict) or link.get("accessStatus")!="approved" or link.get("publicationId")!=row["id"] or link.get("relation") not in ("publisher_linked_equivalent","reviewed_equivalent"):continue
        url=link.get("url");source=link.get("publicationUrl");origins=link.get("approvedOrigins",[]);proof=link.get("relationEvidenceUrl")
        original=stamp(row.get("published"));alternate=stamp(link.get("publishedAt"))
        if not isinstance(origins,list) or not origins or not all(isinstance(d,str) and d for d in origins):continue
        if not all(isinstance(v,str) for v in (url,source,proof)) or not allowed(url,origins) or not allowed(source,origins) or not allowed(proof,tuple(domains)+tuple(origins)) or not original or not alternate:continue
        append({"url":url,"domains":tuple(origins),"platform":link.get("platform","equivalent_publication"),"publicationUrl":source,"publishedAt":max(original,alternate).isoformat(),"relation":link["relation"],"relationEvidenceUrl":proof})
    return out

def personality_routes(shows):
    """Discovery routes only; a show roster never proves selection authorship."""
    result={}
    for show in shows:
        for person in show.get("people",[]):
            result.setdefault(person,[]).append({"sourceId":show["id"],"feed":show.get("observedFeedUrl"),"transcriptBackfill":bool(show.get("transcriptBackfill")),"websiteAccess":show.get("writtenCards",{}).get("websiteAccess",{}).get("status","not_reviewed")})
    return result

def test():
    import io
    from email.message import Message
    url="https://publisher.example/article";origins=("publisher.example",)
    def response(body):return lambda *args:(body,200,url,"text/html")
    v,r=retrieve(url,origins,fetcher=response(b""),sleep=lambda _:None)
    assert v is None and r["status"]=="empty_response" and r["attempts"]==1
    v,r=retrieve(url,origins,fetcher=response(b"shell"),validator=lambda _: "empty_or_unreadable_response")
    assert v is None and r["status"]=="empty_or_unreadable_response"
    v,r=retrieve(url,origins,fetcher=response(b"data"),decoder=lambda b:b.decode(),validator=lambda _: "readable")
    assert v=="data" and r["bytes"]==4 and r["status"]=="readable"
    v,r=retrieve(url,origins,limit=2,fetcher=response(b"data"))
    assert v is None and r["status"]=="size_limit"
    v,r=retrieve(url,origins,fetcher=lambda *a:(b"data",200,"https://other.example/","text/plain"))
    assert v is None and r["status"]=="origin_not_approved"
    for status in (403,429,503):
        calls=[]
        def unavailable(*a):
            calls.append(1)
            raise urllib.error.HTTPError(url,status,"",Message(),io.BytesIO())
        v,r=retrieve(url,origins,fetcher=unavailable,sleep=lambda _:None)
        assert len(calls)==(2 if status==503 else 1) and v is None
    assert not allowed("https://publisher.example.evil.test",origins)
    row={"id":"ep1","link":url,"published":"2026-12-15T12:00:00Z","transcripts":[{"url":url}],"equivalentTranscripts":[{"publicationId":"ep1","url":"https://captions.example/episode.vtt","publicationUrl":"https://captions.example/episode","relationEvidenceUrl":url,"publishedAt":"2026-12-15T14:00:00Z","approvedOrigins":["captions.example"],"platform":"creator_transcript","relation":"publisher_linked_equivalent","accessStatus":"approved"}]}
    routes=publication_routes(row,origins)
    assert len(routes)==2 and routes[1]["publishedAt"]=="2026-12-15T14:00:00+00:00"
    for key,value in (("accessStatus","permission_required"),("publicationId","different"),("relation","similar_title"),("publishedAt",None),("approvedOrigins",["wrong.example"])):
        bad=dict(row["equivalentTranscripts"][0],**{key:value})
        assert len(publication_routes(dict(row,equivalentTranscripts=[bad]),origins))==1
    assert len(personality_routes([{"id":"a","people":["Person"]},{"id":"b","people":["Person"]}])["Person"])==2
    print("Shared retrieval and cross-platform route fixtures passed")

if __name__=="__main__":test()
