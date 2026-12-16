"""Verify reviewed public article facts against independent scoreboards.
Input is a bounded evidence manifest, not a substitute for unattended discovery.
Only spread selections with a unique exact opponent, date and pregame timestamp.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys

ROOT=pathlib.Path(__file__).resolve().parents[1]
import importlib.util
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/"scripts"/path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def run(path):
    inv=module("inventory","probe-expanded-candidates.py")
    store=module("store","persist-qualification-evidence.py")
    ex=inv.probe.module("publish-transcript.py","publisher")
    grader=inv.probe.module("score-candidates.py","grader")
    registry=json.loads((ROOT/"research/candidate-shows.json").read_text())["shows"]
    data=json.loads(path.read_text());show=next(s for s in registry if s["id"]==data["sourceId"])
    now=dt.datetime.now(dt.timezone.utc);records=[];cache={}
    for item in data["records"]:
        name=item["person"];url=item["url"];sport=item["sport"];day=dt.date.fromisoformat(item["gameDate"]);pub=ex.iso(item["updatedAt"])
        if name not in show["people"] and name not in show["writtenCards"]["identityProfiles"]:raise ValueError("Unregistered person")
        if not inv.probe.allowed(url,tuple(show["writtenCards"]["origins"])) or pub.tzinfo is None or pub>now:raise ValueError("Invalid source")
        if not now.astimezone(ex.ET).date()-dt.timedelta(days=59)<=day<=now.astimezone(ex.ET).date():raise ValueError("Outside window")
        if sport not in ("NFL","NBA","NCAAF","NCAAB") or not -100<=item["line"]<=100:raise ValueError("Unsupported market")
        if item["quotedPrice"] is not None and abs(item["quotedPrice"])<100:raise ValueError("Invalid quoted odds")
        pick=item["team"]+" "+format(item["line"],"+g")
        quote=name+": "+pick+((" ("+str(item["quotedPrice"])+")") if item["quotedPrice"] is not None else "")
        c={"seconds":0,"alias":item["team"],"opponentAlias":item["opponent"],"market":"spreads","line":item["line"],"direction":None,"quotedPrice":item["quotedPrice"],"reportedUnits":None,"verifiedSpeaker":name,"quotation":quote,
           "sportConstraint":[sport],"targetDay":day,"allowFuzzy":False,"requirePair":True}
        row={"id":hashlib.sha256(url.encode()).hexdigest()[:24],"link":url,"published":pub.isoformat(),"title":sport+" "+item["team"]+" vs "+item["opponent"]}
        evidence=inv.bounded_candidate(c,show,row,None)
        evidence.update(publicationFormat="written_named_card",identityProfileMatched=True,attributionStatus="publisher_card_and_profile",reviewMethod="reviewed_public_article_header_and_explicit_pick",profileUrl=show["writtenCards"]["identityProfiles"][name],matchStatus="unresolved")
        events={}
        for d in (day,day+dt.timedelta(days=1)):
            k=(sport,d)
            if k not in cache:cache[k]=ex.schedule(*k)
            entries,schedule_url=cache[k]
            for event in entries:
                if event.get("id"):events[str(event["id"])]=(sport,event,schedule_url)
        result=ex.match(c,list(events.values()),now,pub)
        if result:
            league,event,team,opp,start,link=result
            evidence.update(matchStatus="independently_matched",sport=league,eventId=event,team=team,opponent=opp,startTime=start.isoformat(),scheduleUrl=link,gameDate=start.astimezone(ex.ET).date().isoformat())
            settled=grader.settle(dict(evidence),[events[event][1]])
            if settled:evidence["provisionalGrade"]={k:settled[k] for k in ("result","score","opponentScore","scoreUrl")}
        else:evidence["matchReason"]="no_unique_context_supported_event"
        if item.get("selectionCondition"):
            evidence["selectionCondition"]=item["selectionCondition"]
            evidence["publicationFormat"]="conditional_threshold_review"
        records.append({"sourceId":show["id"],"publicationUrl":url,"publishedAt":pub.isoformat(),"title":row["title"],"candidates":[evidence]})
    report={"mode":"qualification_only","sources":[],"publications":records}
    rows,summary=store.build([("written_card",report)],os.environ["GITHUB_SHA"])
    receipt=store.persist(rows)
    print("REVIEWED_ARTICLE_BATCH "+json.dumps({**summary,**receipt,"matched":sum(c["matchStatus"]=="independently_matched" for r in records for c in r["candidates"]),"graded":sum("provisionalGrade" in c for r in records for c in r["candidates"]),"people":{n:sum(r["candidates"][0]["verifiedSpeaker"]==n and "provisionalGrade" in r["candidates"][0] for r in records) for n in sorted({r["candidates"][0]["verifiedSpeaker"] for r in records})}},sort_keys=True),flush=True)
if __name__=="__main__":run(pathlib.Path(sys.argv[1]))
