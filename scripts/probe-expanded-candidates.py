"""Read-only 60-day candidate inventory; no audio downloads or publishing."""
import datetime as dt
import importlib.util
import json
import pathlib
import re
import urllib.parse
import hashlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("probe",ROOT/"scripts/probe-candidates.py")
probe=importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
# Explicit publisher hosting allowlist. Unknown hosts stay pending review.
HOSTS=("amperwave.net","audacy.com","omny.fm","omnycontent.com","megaphone.fm","simplecast.com","simplecastaudio.com","libsyn.com","buzzsprout.com","soundcloud.com","feeds.acast.com","rss.com","redcircle.com","podbean.com","art19.com","spreaker.com","anchor.fm","spotify.com","transistor.fm","captivate.fm","blubrry.com","sportsgamblingpodcast.com","actionnetwork.com","sharpfootballanalysis.com","audioboom.com","iheart.com","pinecast.com","feedburner.com","feedpress.me","substack.com","beehiiv.com")
def norm(s):
    return re.sub(r"[^a-z0-9]","",s.lower())
def run(show, now, extractor):
    result={"show":show["name"],"id":show["id"],"role":show["role"],"active":False,"status":"pending","publishedSelections":0}
    try:
        lookup="https://itunes.apple.com/lookup?id="+str(show["appleId"])+"&entity=podcast&country=US"
        data=json.loads(probe.fetch(lookup,("itunes.apple.com",)))
        found=[x for x in data.get("results",[]) if x.get("collectionId")==show["appleId"] and x.get("feedUrl")]
        if len(found)!=1: raise ValueError("Unique Apple podcast feed not found")
        info=found[0]; feed=info["feedUrl"]
        result.update(feed=feed,appleTitle=info.get("collectionName"))
        if not probe.allowed(feed,HOSTS):raise ValueError("Publisher origin requires approval")
        # Limit raised only for the known large Simplecast archive.
        limit=48*1024*1024 if show["id"]=="sgp" else probe.LIMIT
        title, rows=probe.parse_feed(probe.fetch(feed,HOSTS,limit=limit),now)
        if not title:raise ValueError("Missing RSS channel title")
        a,b=norm(title),norm(info.get("collectionName",""))
        if not a or not b or not(a in b or b in a):raise ValueError("Feed title requires identity review")
        days={dt.datetime.fromisoformat(r["published"]).astimezone(probe.ZONE).date().isoformat() for r in rows}
        result.update(status="accessible",title=title,episodes=len(rows),publicationDays=len(days),latest=rows[0]["published"] if rows else None,transcriptTags=sum(bool(r["transcripts"]) for r in rows),descriptionEpisodes=sum(bool(r["description"].strip()) for r in rows),audioLinks=sum(r["audio"].startswith("https://") for r in rows))
        # Count across the entire available window; prioritize forward-looking selection episodes.
        selection_title=re.compile(r"\b(?:best bets?|picks?|betting preview|betting card|predictions?)\b",re.I)
        excluded_title=re.compile(r"\b(?:recap|reaction|futures|awards|trivia|parlay)\b",re.I)
        targeted=[r for r in rows if selection_title.search(r["title"]) and not excluded_title.search(r["title"])]
        result["selectionTitleEpisodes"]=len(targeted)
        result["descriptionLeadCount"]=sum(probe.review_counts(r["description"],extractor) for r in rows)
        result["sample"]=[{"title":r["title"],"published":r["published"],"sourceUrl":r["link"],"descriptionLeads":probe.review_counts(r["description"],extractor)} for r in (targeted or rows)[:5]]
        transcriber=probe.module("transcribe-podcasts.py","transcriber")
        result["transcriptSamples"]=[]
        eligible=[r for r in (targeted or rows) if r["transcripts"]][:3]
        for r in eligible:
            sample={"title":r["title"],"sourceUrl":r["link"],"published":r["published"],"status":"unavailable","candidates":0,"speakerVerified":False}
            for link in r["transcripts"][:2]:
                url=link["url"]
                if not probe.allowed(url,HOSTS):
                    sample["status"]="origin requires review"
                    continue
                try:
                    cues=transcriber.published_segments(probe.fetch(url,HOSTS))
                    if len(cues)<3 or not all(c["end"]>=c["start"]>=0 and c["text"].strip() for c in cues):
                        sample["status"]="unsupported or incomplete";continue
                    leads=extractor.research_declarations({"complete":True,"segments":cues,"title":r["title"],"source":show["name"]},show["people"])
                    sample.update(status="parsed",transcriptSource=url,cues=len(cues),candidates=len(leads),speakerVerified=any(c.get("verifiedSpeaker") for c in leads),speakerLabeledCues=sum(bool(c.get("speaker") or re.match(r"^Speaker\s+\d+:",c["text"],re.I)) for c in cues),reviewLeads=[{"seconds":c["seconds"],"alias":c["alias"],"market":c["market"],"line":c["line"],"direction":c["direction"],"verifiedSpeaker":c.get("verifiedSpeaker")} for c in leads[:5]])
                    break
                except Exception as exc:
                    sample["status"]=type(exc).__name__+": "+str(exc)[:120]
            result["transcriptSamples"].append(sample)
    except Exception as exc:
        result["error"]=type(exc).__name__+": "+str(exc)[:160]
    return result

def bounded_candidate(c, source, row, transcript_url):
    # Evidence only; never store the full transcript, surrounding text, audio or video.
    evidence={k:c.get(k) for k in ("seconds","alias","opponentAlias","market","line","direction","quotedPrice","reportedUnits","verifiedSpeaker")}
    evidence.update(sourceId=source["id"],publicationId=row["id"],publicationUrl=row["link"],publishedAt=row["published"],transcriptUrl=transcript_url,
                    evidenceExcerpt=" ".join(c.get("quotation","").split()[:20]),attributionStatus="identity_anchor_requires_independent_review" if c.get("verifiedSpeaker") else "unresolved",
                    publicationStatus="held_for_source_qualification")
    key=[source["id"],row["id"],c["seconds"],c.get("verifiedSpeaker"),c.get("speakerLabel"),c["alias"],c["market"],c["line"],c.get("direction")]
    evidence["id"]=hashlib.sha256(json.dumps(key,ensure_ascii=False).encode()).hexdigest()[:24]
    return evidence

def process_publication(show, row, extractor, transcriber):
    record={"sourceId":show["id"],"publicationId":row["id"],"publicationUrl":row["link"],"publishedAt":row["published"],"title":row["title"],
            "status":"no_transcript_advertised","candidates":[],"writtenLeadCount":0,"errors":[]}
    # Show notes are a lower-cost lead source. They are not personal wagers.
    try:
        record["writtenLeadCount"]=probe.review_counts(row.get("description",""),extractor)
    except Exception as exc:record["errors"].append("description: "+type(exc).__name__)
    routes=probe._retrieval.publication_routes(row,show["transcriptOrigins"])
    if not routes:return record, []
    record["status"]="transcript_unavailable"
    record["retrievalAttempts"]=[]
    for route in routes:
        url=route["url"]
        try:
            def decode(raw):return hashlib.sha256(raw).hexdigest(),transcriber.published_segments(raw)
            def valid(pair):return "readable" if len(pair[1])>=3 and all(s["end"]>=s["start"]>=0 and s["text"].strip() for s in pair[1]) else "unsupported_or_incomplete_transcript"
            parsed,receipt=probe.retrieve(url,route["domains"],kind="transcript",decoder=decode,validator=valid)
            receipt.update(platform=route["platform"],relation=route["relation"])
            record["retrievalAttempts"].append(receipt)
            if parsed is None:raise ValueError(receipt["status"])
            raw_hash,cues=parsed
            ep={"complete":True,"segments":cues,"title":row["title"],"source":show["name"]}
            leads=extractor.research_declarations(ep,show["people"])
            windows=extractor.research_review_windows(ep,show["people"])
            evidence_row=dict(row,link=route["publicationUrl"],published=route["publishedAt"])
            record.update(status="parsed_review_required",transcriptUrl=url,transcriptHash=raw_hash,cueCount=len(cues),
                          retrievalRoute={k:v for k,v in route.items() if k!="domains"},
                          evidencePublicationUrl=route["publicationUrl"],publishedAt=route["publishedAt"],
                          reviewLeadCount=len(windows),reviewWindows=windows,candidates=[bounded_candidate(c,show,evidence_row,url) for c in leads])
            # Only bounded candidate fields/context remain in memory for the independent check.
            return record,leads
        except Exception as exc:
            record["errors"].append(type(exc).__name__+": "+str(exc)[:140])
    return record,[]

def event_options(candidate, row, extractor):
    # Explicit title or quotation league only; unknown/mixed leagues stay unresolved.
    title=extractor.title_sports(row["title"])
    explicit=extractor.title_sports(candidate.get("quotation",""))
    leagues=explicit if len(explicit)==1 else title
    if len(leagues)!=1:return None
    league=next(iter(leagues))
    pub=extractor.iso(row["published"])
    day=pub.astimezone(extractor.ET).date()
    target=extractor.day_hint(candidate,pub)
    if target is None and re.search(r"\b(?:today|tonight)\b",candidate.get("quotation",""),re.I):target=day
    first=target or day
    # Include next UTC date for evening games. Do not infer a game date from release alone.
    days=[first+dt.timedelta(days=i) for i in range(2 if target else 9)]
    context=candidate.get("context","")
    opts=dict(candidate,sportConstraint=[league],targetDay=target,requireContext=True,requirePair=bool(candidate.get("conversationalEvidence")),
              allowFuzzy=False,pairContext=context,localContext=context)
    return league,days,pub,opts

def verify_records(work,extractor,grader,now,max_requests=160):
    cache={};requests=0
    for record,leads,row in work:
        for evidence,c in zip(record["candidates"],leads):
            evidence["matchStatus"]="unresolved"
            if extractor.candidate_rejection(c):
                evidence["matchStatus"]="rejected";evidence["matchReason"]=extractor.candidate_rejection(c);continue
            options=event_options(c,dict(row,published=evidence.get("publishedAt") or row["published"]),extractor)
            if not options:evidence["matchReason"]="league_ambiguous";continue
            sport,days,pub,opts=options
            missing=[(sport,day) for day in days if (sport,day) not in cache]
            if requests+len(missing)>max_requests:evidence["matchReason"]="scoreboard_budget";continue
            # Reuse the current independent schedule adapter. Cache successes and failures.
            requests+=len(missing)
            def get(key):
                try:return extractor.schedule(*key)
                except Exception:return None
            with ThreadPoolExecutor(max_workers=4) as pool:
                for key,value in zip(missing,pool.map(get,missing)):cache[key]=value
            if any(cache[(sport,day)] is None for day in days):evidence["matchReason"]="scoreboard_unavailable";continue
            events={}
            for day in days:
                rows,url=cache[(sport,day)]
                for event in rows:
                    if event.get("id"):events[str(event["id"])]=(sport,event,url)
            result=extractor.match(opts,list(events.values()),now,pub)
            if not result:evidence["matchReason"]="no_unique_context_supported_event";continue
            league,event,team,opp,start,url=result
            evidence.update(matchStatus="independently_matched",sport=league,eventId=event,team=team,opponent=opp,startTime=start.isoformat(),scheduleUrl=url,gameDate=start.astimezone(extractor.ET).date().isoformat())
            if c["market"] in ("puck line","run line") and league!=("NHL" if c["market"]=="puck line" else "MLB"):
                evidence.update(matchStatus="unresolved",matchReason="market_league_conflict");continue
            if c["market"]=="spreads" and league in ("NHL","MLB"):
                if abs(c["line"])!=1.5:evidence.update(matchStatus="unresolved",matchReason="market_league_conflict");continue
                evidence["market"]="puck line" if league=="NHL" else "run line"
            settlement=grader.settle(dict(evidence),[events[event][1]])
            if settlement:
                evidence["provisionalGrade"]={k:settlement[k] for k in ("result","score","opponentScore","scoreUrl")}
            # A match/grade is NOT publication approval or individual verification.
    return requests

def full_transcripts(shows,now,extractor,output):
    transcriber=probe.module("transcribe-podcasts.py","transcriber")
    grader=probe.module("score-candidates.py","grader")
    work=[];sources=[];started=time.monotonic()
    personality_routes=probe._retrieval.personality_routes(shows)
    for show in shows:
        if not show.get("transcriptBackfill"):continue
        report={"sourceId":show["id"],"feed":show["observedFeedUrl"],"status":"unavailable","publications":0,"advertisedTranscripts":0}
        sources.append(report)
        try:
            title,rows=probe.parse_feed(probe.fetch(show["observedFeedUrl"],tuple(show["transcriptOrigins"])),now)
            if norm(title or "")!=norm(show["expectedFeedTitle"]):raise ValueError("Feed identity mismatch")
            report.update(status="accessible",publications=len(rows),advertisedTranscripts=sum(bool(r["transcripts"]) for r in rows))
            with ThreadPoolExecutor(max_workers=4) as pool:
                for row,(record,leads) in zip(rows,pool.map(lambda r:process_publication(show,r,extractor,transcriber),rows)):
                    work.append((record,leads,row))
        except Exception as exc:report["error"]=type(exc).__name__+": "+str(exc)[:160]
    # Upcoming/recent events first; repeat disclosures retained as evidence, not counted as picks.
    work.sort(key=lambda x:x[0]["publishedAt"],reverse=True)
    requests=verify_records(work,extractor,grader,now)
    records=[r for r,_,_ in work]
    for source in sources:
        rr=[r for r in records if r["sourceId"]==source["sourceId"]]
        cc=[c for r in rr for c in r["candidates"]]
        source.update(relatedPersonalitySources={name:[r for r in routes if r["sourceId"]!=source["sourceId"]] for name,routes in personality_routes.items() if any(r["sourceId"]==source["sourceId"] for r in routes)},processed=len(rr),parsed=sum(r["status"]=="parsed_review_required" for r in rr),failed=sum(r["status"]=="transcript_unavailable" for r in rr),
                      writtenLeads=sum(r["writtenLeadCount"] for r in rr),contextLeads=sum(r.get("reviewLeadCount",0) for r in rr),candidates=len(cc),
                      eventMatched=sum(c.get("matchStatus")=="independently_matched" for c in cc),provisionallyGraded=sum("provisionalGrade" in c for c in cc),
                      namedLabel=sum(bool(c.get("verifiedSpeaker")) for c in cc),personalWagerLeads=sum(c.get("selectionIntent")=="reported_personal_wager" for c in cc),sharedLeads=sum(c.get("selectionIntent")=="shared_recommendation" for c in cc),publishedSelections=0)
        print("TRANSCRIPT_BACKFILL_SOURCE "+json.dumps(source),flush=True)
    report={"asOf":now.isoformat(),"mode":"qualification_only","scoreboardRequests":requests,"elapsedSeconds":round(time.monotonic()-started,2),"sources":sources,"publications":records}
    pathlib.Path(output).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("TRANSCRIPT_BACKFILL_TOTAL "+json.dumps({k:sum(s.get(k,0) for s in sources) for k in ("publications","advertisedTranscripts","processed","parsed","failed","writtenLeads","contextLeads","candidates","eventMatched","provisionallyGraded","namedLabel","personalWagerLeads","sharedLeads","publishedSelections")}|{"scoreboardRequests":requests,"elapsedSeconds":report["elapsedSeconds"]}),flush=True)

def test_full():
    from unittest.mock import patch
    extractor=probe.module("publish-transcript.py","publisher")
    transcriber=probe.module("transcribe-podcasts.py","transcriber")
    grader=probe.module("score-candidates.py","grader")
    show={"id":"fixture","name":"Fixture","people":["Example Analyst"],"transcriptOrigins":["example.org"]}
    row={"id":"a","link":"https://example.org/a","published":"2026-12-15T12:00:00+00:00","title":"NBA Best Bets","description":"","transcripts":[{"url":"https://example.org/captions"}]}
    raw=b"1\n00:00:01,000 --> 00:00:03,000\nExample Analyst: Give me the Lakers minus three against Boston tonight.\n\n2\n00:00:05,000 --> 00:00:06,000\nSpeaker 2: Maybe later.\n\n3\n00:00:10,000 --> 00:00:11,000\nSpeaker 2: Good luck.\n"
    def fixture_retrieve(url,domains,**kwargs):
        return probe._retrieval.retrieve(url,domains,**kwargs,fetcher=lambda *args:(raw,200,url,"application/x-subrip"),sleep=lambda _:None)
    with patch.object(probe,"retrieve",side_effect=fixture_retrieve):
        record,leads=process_publication(show,row,extractor,transcriber)
    assert record["retrievalAttempts"][0]["status"]=="readable"
    with patch.object(probe,"retrieve",return_value=(None,{"status":"empty_response","attempts":1})):
        failed,_=process_publication(show,row,extractor,transcriber)
    assert failed["status"]=="transcript_unavailable" and failed["retrievalAttempts"][0]["status"]=="empty_response"
    alternative={"publicationId":"a","url":"https://other.example/episode.vtt","publicationUrl":"https://other.example/episode","relationEvidenceUrl":"https://example.org/a","publishedAt":"2026-12-15T13:00:00Z","approvedOrigins":["other.example"],"platform":"creator_transcript","relation":"publisher_linked_equivalent","accessStatus":"approved"}
    def fallback_retrieve(url,domains,**kwargs):
        if "example.org" in url:return None,{"status":"access_restricted","attempts":1}
        return fixture_retrieve(url,domains,**kwargs)
    with patch.object(probe,"retrieve",side_effect=fallback_retrieve):
        fallback,_=process_publication(show,dict(row,equivalentTranscripts=[alternative]),extractor,transcriber)
    assert fallback["status"]=="parsed_review_required" and len(fallback["retrievalAttempts"])==2
    assert fallback["candidates"][0]["publicationUrl"]==alternative["publicationUrl"]
    assert fallback["candidates"][0]["publishedAt"]=="2026-12-15T13:00:00+00:00"
    assert record["status"]=="parsed_review_required" and record["candidates"] and "segments" not in record
    assert len(record["candidates"][0]["evidenceExcerpt"].split())<=20
    assert record["candidates"][0]["publicationStatus"]=="held_for_source_qualification"
    with patch.object(extractor,"schedule",side_effect=AssertionError("budget exceeded")):
        assert verify_records([(record,leads,row)],extractor,grader,extractor.iso("2026-12-16T12:00:00Z"),max_requests=0)==0
    assert record["candidates"][0]["matchReason"]=="scoreboard_budget"
    print("Full transcript evidence and budget fixture passed")

if __name__=="__main__":
    shows=json.loads((ROOT/"research/candidate-shows.json").read_text())["shows"]
    extractor=probe.module("publish-transcript.py","publisher")
    now=dt.datetime.now(probe.UTC)
    if "--test-full" in sys.argv:
        test_full()
        probe.module("written-card-qualification.py","written").test(extractor)
    elif "--written-cards" in sys.argv:probe.module("written-card-qualification.py","written").run(shows,now,probe,extractor,verify_records,bounded_candidate,"written-card-report.json")
    elif "--full-transcripts" in sys.argv:full_transcripts(shows,now,extractor,"transcript-backfill-report.json")
    else:
        for show in shows:
            print("CANDIDATE_INVENTORY "+json.dumps(run(show,now,extractor),ensure_ascii=False),flush=True)
