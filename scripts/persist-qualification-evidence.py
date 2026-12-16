"""Immutable, private qualification evidence; no selections or public tables written."""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import sys
import urllib.request
import urllib.error

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()
def norm(s):
    return " ".join(str(s or "").casefold().split())
def keys(c):
    # Only named, independently matched records with corroborated publisher
    # profile evidence can establish the cross-channel person key. Transcript
    # anchors remain hints, not identity equivalence.
    if c.get("matchStatus")!="independently_matched" or not c.get("identityProfileMatched") or not c.get("verifiedSpeaker") or not c.get("eventId"):return None
    market=norm(c.get("market"))
    pair=sorted([norm(c.get("team")),norm(c.get("opponent"))])
    person=norm(c["verifiedSpeaker"])
    # Team totals remain scoped to the named team; game totals to both teams.
    scope=norm(c.get("team")) if market=="team total" else pair
    base=[person,c.get("sport"),str(c["eventId"]),market,scope]
    side=pair if market in ("totals","total") else norm(c.get("team"))
    return digest(base),digest([base,side,norm(c.get("direction")),c.get("line")])

def annotate(reports):
    groups={};events={};all_candidates=[]
    for kind,report in reports:
        for p in report["publications"]:
            for c in p.get("candidates",[]):
                all_candidates.append(c)
                k=keys(c)
                c["duplicateReview"]="identity_or_event_unresolved" if not k else "distinct"
                if not k:continue
                event_key,selection_key=k
                c["personSelectionKey"]=selection_key
                c["personMarketKey"]=event_key
                groups.setdefault(selection_key,[]).append(c)
                events.setdefault(event_key,set()).add(selection_key)
    duplicates=0;conflicts=0
    for k,g in groups.items():
        # Preserve every source evidence item even when the pick is repeated.
        g.sort(key=lambda c:(c.get("publishedAt") or "",c.get("publicationUrl") or "",c.get("id") or ""))
        for i,c in enumerate(g):
            if i:duplicates+=1;c["duplicateReview"]="repeat_evidence"
            if len(events[c["personMarketKey"]])>1:
                c["conflictReview"]="changed_line_or_opposing_selection";conflicts+=1
            else:c["conflictReview"]="no_conflict_detected"
    return {"candidateDeclarations":len(all_candidates),"identityMatchedUniqueKeys":len(groups),"repeatEvidence":duplicates,"conflictEvidence":conflicts}

FORBIDDEN={"segments","transcript","audio","video","rawhtml","rawtext","context"}
def validate(obj):
    if isinstance(obj,dict):
        for k,v in obj.items():
            if k.casefold() in FORBIDDEN:raise ValueError("Raw source content prohibited")
            if k in ("evidenceExcerpt","excerpt") and isinstance(v,str) and len(v.split())>20:raise ValueError("Unbounded excerpt")
            validate(v)
    elif isinstance(obj,list):
        for v in obj:validate(v)

def row(kind,source,publication,url,stamp,evidence,revision):
    validate(evidence)
    # Immutable content-addressed version; replays don't create another row.
    # Revision is metadata, not part of the identity.
    if len(canonical(evidence).encode())>500000:raise ValueError("Evidence exceeds bounded payload")
    return {"evidence_id":digest([kind,source,publication,evidence]),"source_key":source,"publication_key":publication,
            "evidence_kind":kind,"publication_url":url,"published_at":stamp,"evidence":evidence,"source_revision":revision}

def build(reports,revision):
    summary=annotate(reports);rows={}
    for kind,report in reports:
        if report.get("mode")!="qualification_only":raise ValueError("Unexpected publication mode")
        for p in report["publications"]:
            if any(c.get("publicationStatus")!="held_for_source_qualification" for c in p.get("candidates",[])):raise ValueError("Publication bypass")
            key=p.get("publicationId") or digest(p["publicationUrl"])
            r=row(kind,p["sourceId"],key,p.get("publicationUrl"),p.get("publishedAt"),p,revision)
            rows[r["evidence_id"]]=r
        for s in report["sources"]:
            # Source coverage includes actual pending URLs, not raw pages.
            r=row("coverage",s["sourceId"],kind,None,None,s,revision)
            rows[r["evidence_id"]]=r
    return list(rows.values()),summary

def request(url,key,method,path,payload=None):
    if not url.startswith("https://") or not key:raise RuntimeError("Signal database credentials missing")
    headers={"apikey":key,"Accept":"application/json","Content-Type":"application/json"}
    if key.startswith("eyJ"):headers["Authorization"]="Bearer "+key
    if method=="POST":headers["Prefer"]="resolution=ignore-duplicates,return=representation"
    req=urllib.request.Request(url.rstrip("/")+"/rest/v1/"+path,headers=headers,method=method,data=None if payload is None else canonical(payload).encode())
    try:
        with urllib.request.urlopen(req,timeout=45) as res:return json.load(res)
    except urllib.error.HTTPError as exc:raise RuntimeError("Private evidence HTTP "+str(exc.code)) from None

def persist(rows):
    url=os.environ.get("SIGNAL_SUPABASE_URL","");key=os.environ.get("SIGNAL_SUPABASE_SERVICE_ROLE_KEY","")
    inserted=0;verified=0
    for offset in range(0,len(rows),20):
        batch=rows[offset:offset+20]
        result=request(url,key,"POST","qualification_evidence?on_conflict=evidence_id&select=evidence_id",batch)
        if not isinstance(result,list):raise RuntimeError("Invalid evidence insert receipt")
        inserted+=len(result)
        ids=[r["evidence_id"] for r in batch]
        found=request(url,key,"GET","qualification_evidence?select=evidence_id&evidence_id=in.("+",".join(ids)+")")
        if {r["evidence_id"] for r in found}!=set(ids):raise RuntimeError("Evidence readback failed")
        verified+=len(ids)
    return {"inserted":inserted,"existing":verified-inserted,"verified":verified}

def test():
    base={"matchStatus":"independently_matched","identityProfileMatched":True,"verifiedSpeaker":"Example Analyst","sport":"NFL","eventId":"test","market":"spreads","team":"Bills","opponent":"Jets","line":-3,"publicationStatus":"held_for_source_qualification","publishedAt":"2026-12-15T12:00:00+00:00"}
    c=[dict(base,id="a"),dict(base,id="b"),dict(base,id="c",verifiedSpeaker="Second Analyst"),dict(base,id="d",team="Jets",opponent="Bills",line=3),dict(base,id="e",identityProfileMatched=False)]
    report={"mode":"qualification_only","sources":[],"publications":[{"sourceId":"a","publicationId":"a","publicationUrl":"https://example.org/a","publishedAt":base["publishedAt"],"candidates":c}]}
    rows,s=build([("written_card",report)],"test")
    assert s=={"candidateDeclarations":5,"identityMatchedUniqueKeys":3,"repeatEvidence":1,"conflictEvidence":3},s
    assert len(rows)==1 and rows[0]["evidence_id"]==build([("written_card",report)],"other")[0][0]["evidence_id"]
    try:validate({"nested":{"segments":[]}})
    except ValueError:pass
    else:raise AssertionError("raw transcript accepted")
    print("Private evidence and person-level duplicate/conflict tests passed")

if __name__=="__main__":
    if "--test" in sys.argv:test()
    else:
        revision=os.environ["GITHUB_SHA"]
        reports=[(kind,json.loads(pathlib.Path(path).read_text())) for kind,path in [("transcript","transcript-backfill-report.json"),("written_card","written-card-report.json")]]
        rows,summary=build(reports,revision)
        # Real persistence is allowed only in the private qualification workflow.
        receipt=persist(rows)
        print("QUALIFICATION_PERSIST "+canonical({**summary,**receipt}),flush=True)
