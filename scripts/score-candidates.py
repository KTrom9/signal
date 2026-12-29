"""Settle verified final scores against original lines. No odds provider requests."""
import datetime as dt, importlib.util, json, pathlib, re, sys, time, urllib.request, urllib.parse
from zoneinfo import ZoneInfo
BASE=pathlib.Path(".signal-private")
LEAGUES={"NFL":"football/nfl","NCAAF":"football/college-football","NBA":"basketball/nba","NCAAB":"basketball/mens-college-basketball","NHL":"hockey/nhl","MLB":"baseball/mlb"}
ET=ZoneInfo("America/Detroit")
def norm(x): return re.sub(r"[^a-z0-9]","",str(x).lower())
# Share the publisher's existing aliases and evidence-constrained fuzzy matching.
_MATCHER=None
def matcher():
 global _MATCHER
 if _MATCHER is None:
  spec=importlib.util.spec_from_file_location("signal_schedule_matcher",pathlib.Path(__file__).with_name("publish-transcript.py"))
  _MATCHER=importlib.util.module_from_spec(spec);spec.loader.exec_module(_MATCHER)
 return _MATCHER
def aliases(c):
 return matcher().team_aliases(c.get("team",{}))
def spread_missing(p):
 return str(p.get("market") or "").lower() in ("side","spread","spreads") and p.get("line") is None
def recovery_needed(p):
 return not p.get("eventId") or not p.get("gameDate") or spread_missing(p)
def recovery_team_matches(p,competitor,sport):
 if team_matches(p.get("team"),competitor):return True
 if p.get("sport")!=sport:return False
 return matcher().fuzzy_alias({"alias":p.get("team"),"allowFuzzy":True,"sportConstraint":[sport],
  "localContext":p.get("supportingQuotation") or ""},competitor.get("team",{}),sport)
def num(x):
 if isinstance(x,bool): raise ValueError("boolean is not a score")
 v=float(x)
 if not (0<=v<10000): raise ValueError("invalid score")
 return v
def prepare_pending(p):
 p=dict(p)
 sport=str(p.get("sport") or "").strip().upper()
 if sport in LEAGUES:p["sport"]=sport
 if not p.get("gameDate") and p.get("startTime"):
  try:
   p["gameDate"]=dt.datetime.fromisoformat(
    p["startTime"].replace("Z","+00:00")
   ).astimezone(ET).date().isoformat()
  except (ValueError,TypeError,AttributeError):pass
 return p

def team_matches(name, competitor):
 value=norm(name or "")
 if not value:return False
 return value in aliases(competitor)

def matching_final(p,events):
 found=[]
 for e in events:
  for c in e.get("competitions",[]):
   status=c.get("status",e.get("status",{})).get("type",{})
   if p.get("eventId") and str(e.get("id"))!=str(p["eventId"]):continue
   if not status.get("completed") or status.get("state")!="post" or not str(status.get("name","")).startswith("STATUS_FINAL"): continue
   try:
    day=dt.datetime.fromisoformat(c.get("date",e.get("date","")).replace("Z","+00:00")).astimezone(ET).date().isoformat()
   except (ValueError,AttributeError):continue
   if not p.get("eventId") and day!=p.get("gameDate"):continue
   teams=c.get("competitors",[])
   if len(teams)!=2:continue
   a=[t for t in teams if recovery_team_matches(p,t,p.get("sport"))]
   b=[t for t in teams if team_matches(p.get("opponent"),t)] if p.get("opponent") else [t for t in teams if t not in a]
   if len(a)==1 and len(b)==1 and a[0] is not b[0]:found.append((e,c,a[0],b[0]))
 return found[0] if len(found)==1 else None
def prop_observation(p,competitor,summary):
 # ESPN box scores group athlete stats by team and category.
 # Match the named athlete and exact stat column; never infer a missing stat as zero.
 if p.get("sport") not in ("NFL","NCAAF","NBA","NCAAB") or not p.get("player") or not isinstance(summary,dict):return None
 selection=str(p.get("selection","")).lower()
 direction=str(p.get("direction","")).lower()
 line=p.get("line")
 if p.get("sport") in ("NBA","NCAAB"):
  if direction not in ("over","under") or not isinstance(line,(int,float)) or isinstance(line,bool):return None
  # Only standalone stats, not combined PRA or fantasy points.
  if re.search(r"\b(?:fantasy|combined|plus|and|pra)\b|[+]",selection):return None
  categories={"points":"PTS","rebounds":"REB","assists":"AST"}
  matched=[v for k,v in categories.items() if re.search(r"\b"+k+r"\b",selection)]
  if len(matched)!=1:return None
  category,label,threshold=None,matched[0],line
 elif re.search(r"\binterceptions?\b",selection) and direction in ("yes","no"):
  category,label="passing","INT"
  threshold=.5
  direction="over" if direction=="yes" else "under"
 elif direction in ("over","under") and isinstance(line,(int,float)) and not isinstance(line,bool):
  categories={"passing yards":"passing","rushing yards":"rushing","receiving yards":"receiving","receptions":"receiving"}
  category=next((v for k,v in categories.items() if re.search(r"\b"+k+r"\b",selection)),None)
  if not category:return None
  label,threshold=("REC" if re.search(r"\breceptions\b",selection) else "YDS"),line
 else:return None
 matches=[]
 team_id=str(competitor.get("team",{}).get("id",""))
 if not team_id:return None
 for team in summary.get("boxscore",{}).get("players",[]):
  if str(team.get("team",{}).get("id",""))!=team_id:continue
  for group in team.get("statistics",[]):
   if category is not None and group.get("name")!=category:continue
   labels=group.get("labels",[])
   if label not in labels:continue
   index=labels.index(label)
   for row in group.get("athletes",[]):
    athlete=row.get("athlete",{})
    if matcher().player_name_key(p["player"]) not in {matcher().player_name_key(athlete.get(k,"")) for k in ("displayName","fullName")} or row.get("didNotPlay"):continue
    try:
     value=float(row["stats"][index])
     if not -1000<value<10000:continue
    except (KeyError,IndexError,ValueError,TypeError):continue
    matches.append(value)
 if len(matches)!=1:return None
 observed=matches[0]
 return observed,(observed-threshold)*(1 if direction=="over" else -1)

def settle(p,events,summary=None):
 match=matching_final(p,events)
 if not match:return None
 e,c,a,b=match
 try:
  score,opp=num(a["score"]),num(b["score"])
  market=str(p.get("market","")).lower()
  direction=str(p.get("direction","")).lower()
  if market not in ("first-half team total", "first-half moneyline") and ("first" in market or "half" in market or "quarter" in market or "period" in market or "regulation" in market):return None
  line=p.get("line")
  if market=="player prop":
   prop=prop_observation(p,a,summary)
   if prop is None or str((summary.get("header") or {}).get("id") or e.get("id"))!=str(e.get("id")):return None
   observed,margin=prop
  elif market in ("spread","spreads","puck line","run line") and isinstance(line,(int,float)) and not isinstance(line,bool):margin=score+line-opp
  elif market=="same-game teaser" and isinstance(line,(int,float)) and direction in ("over","under"):
   leg=re.search(r" & (Over|Under) (\d+(?:\.\d+)?) \(same-game teaser\)$",p.get("selection",""))
   if not leg or leg[1].lower()!=direction or line%1==0 or float(leg[2])%1==0:return None
   margin=min(score+line-opp,(score+opp-float(leg[2]))*(1 if direction=="over" else -1))
  elif market=="first-half moneyline":
   count={"NBA":2,"NCAAB":1,"NFL":2,"NCAAF":2}.get(p.get("sport"))
   if not count:return None
   def half_score(team):
    periods=team.get("linescores") or []
    if len(periods)<count:raise ValueError("Missing first-half scores")
    if any(x.get("period",i+1)!=i+1 for i,x in enumerate(periods[:count])):
     raise ValueError("Invalid period order")
    return sum(num(x["value"]) for x in periods[:count])
   score,opp=half_score(a),half_score(b)
   if score==opp:return None
   margin=score-opp
  elif market in ("moneyline","h2h"):
   if score==opp:return None # unknown two-way versus three-way settlement rules
   margin=score-opp
  elif market=="first-half team total" and p.get("sport") in ("NBA","NCAAB") and direction in ("over","under") and isinstance(line,(int,float)) and not isinstance(line,bool):
   # NBA first half is two quarters; NCAA mens first half is one period.
   count=2 if p["sport"]=="NBA" else 1
   periods=a.get("linescores") or []
   if len(periods)<count:return None
   if any(x.get("period",i+1)!=i+1 for i,x in enumerate(periods[:count])):return None
   observed=sum(num(x["value"]) for x in periods[:count])
   margin=(observed-line)*(1 if direction=="over" else -1)
  elif market in ("total","totals","team total") and direction in ("over","under") and isinstance(line,(int,float)) and not isinstance(line,bool):
   observed=score if market=="team total" else score+opp
   margin=(observed-line)*(1 if direction=="over" else -1)
  else:return None
  result="Win" if margin>0 else "Loss" if margin<0 else "Push"
  candidate={"id":p["id"],"gameDate":p["gameDate"],"score":score,"opponentScore":opp,"result":result,"eventId":e.get("id"),"scoreUrl":next((l["href"] for l in e.get("links",[]) if "href" in l),"https://www.espn.com/"),"status":"independent_score_candidate"}
  if market in ("total","totals","team total","first-half team total","player prop"):candidate["observed"]=observed
  return candidate
 except (KeyError,TypeError,ValueError):return None
def apply_settlements(data,verified):
 history=data.setdefault("history",[]);ids={p.get("id") for p in history};remaining=[]
 for p in data.get("pendingPicks",[]):
  c=verified.get(p.get("id"))
  if not c:remaining.append(p);continue
  if p["id"] in ids:continue
  graded=dict(p,score=c["score"],opponentScore=c["opponentScore"],result=c["result"],status="settled",scoreUrl=c["scoreUrl"],eventId=c["eventId"],settledDate=c["gameDate"],gameDate=c["gameDate"])
  for field in ("startTime","opponent"):
   if c.get(field):graded[field]=c[field]
  if "observed" in c:graded["observed"]=c["observed"]
  history.append(graded);ids.add(p["id"])
 data["pendingPicks"]=remaining
 for episode in data.get("episodes",[])+data.get("episodeArchive",[]):
  for call in episode.get("calls",[]):
   c=verified.get(call.get("id"))
   if c:call.update(result=c["result"],status="settled",scoreUrl=c["scoreUrl"])
 return data
def scoreboard_url(sport,day):
 params={"dates":day.replace("-",""),"limit":500}
 if sport=="NCAAF":params["groups"]=80
 elif sport=="NCAAB":params["groups"]=50
 return "https://site.api.espn.com/apis/site/v2/sports/"+LEAGUES[sport]+"/scoreboard?"+urllib.parse.urlencode(params)
def recover_event(p, cache):
 sport=p.get("sport")
 event_id=str(p.get("eventId") or "")
 if sport not in LEAGUES or not event_id:
  return p
 key=(sport,event_id)
 if key not in cache:
  try:
   url=("https://site.api.espn.com/apis/site/v2/sports/"
        +LEAGUES[sport]+"/summary?"
        +urllib.parse.urlencode({"event":event_id}))
   req=urllib.request.Request(
    url,headers={"User-Agent":"SignalResearch/1.0"})
   with urllib.request.urlopen(req,timeout=8) as res:
    cache[key]=json.loads(res.read())
  except Exception:
   cache[key]=None
 summary=cache[key]
 if not summary:return p
 header=summary.get("header",{})
 if str(header.get("id") or "")!=event_id:
  return p
 for comp in header.get("competitions",[]):
  try:
   start=dt.datetime.fromisoformat(
    comp["date"].replace("Z","+00:00"))
   p["gameDate"]=start.astimezone(ET).date().isoformat()
   p["startTime"]=start.isoformat()
   teams=comp.get("competitors",[])
   matched=[t for t in teams
            if team_matches(p.get("team"),t)]
   if len(matched)==1 and len(teams)==2:
    other=next(t for t in teams if t is not matched[0])
    p["opponent"]=other.get("team",{}).get(
     "displayName",p.get("opponent"))
   break
  except (KeyError,ValueError,TypeError):
   continue
 return p


def spread_from_odds(selected_comp, opp_comp, comp):
 # Only explicitly labelled opening spreads are evidence. A live/closing
 # scoreboard spread is NOT an opening line and must not become a quoted bet.
 side=selected_comp.get("homeAway")
 if side not in ("home","away"):return None
 other_side="away" if side=="home" else "home"
 for odd in comp.get("odds") or []:
  points=odd.get("pointSpread") or {}
  for key,sign in ((side,1),(other_side,-1)):
   value=((points.get(key) or {}).get("open") or {}).get("line")
   if isinstance(value,bool) or value is None:continue
   if isinstance(value,str) and value.strip().upper() in ("PK","PICK","PICK'EM"):value=0
   try:
    line=float(value)
    if abs(line)<=100:return sign*line
   except (ValueError,TypeError):continue
 return None

def opening_spread(p, selected, other, comp, event_cache, deadline):
 spread=spread_from_odds(selected,other,comp)
 if spread is not None:return spread
 if time.monotonic()+8>deadline:return None
 key=(p["sport"],p["eventId"])
 if key not in event_cache:
  # Existing ESPN summary endpoint; reuse the same cached response as scoring.
  recover_event(dict(p),event_cache)
 summary=event_cache.get(key) or {}
 if str(summary.get("header",{}).get("id") or "")!=p["eventId"]:return None
 return spread_from_odds(selected,other,{"odds":summary.get("pickcenter") or []})

def prop_recovery_leagues(p):
 sport=str(p.get("sport") or "").upper()
 if sport in LEAGUES:return [sport]
 text=str(p.get("selection") or "").lower()
 if re.search(r"\b(?:passing|rushing|receiving|receptions?|touchdowns?|interceptions?)\b",text):return ["NFL","NCAAF"]
 if re.search(r"\b(?:points|rebounds|assists)\b",text):return ["NBA","NCAAB"]
 if re.search(r"\b(?:strikeouts|hits|home runs)\b",text):return ["MLB"]
 return []

def athlete_on_side(p,side,comp):
 name=matcher().player_name_key(p.get("player"))
 if not name:return None
 names=set()
 for group in side.get("leaders") or []:
  for lead in group.get("leaders") or []:
   athlete=(lead.get("athlete") or {}).get("displayName")
   if (lead.get("team") or {}).get("id") not in (None,side.get("team",{}).get("id")):continue
   if athlete and matcher().player_name_key(athlete)==name:names.add(athlete)
 return next(iter(names)) if len(names)==1 else None

def recover_missing_event(p, cache, deadline, event_cache=None, late_upload=False):
 if event_cache is None:event_cache={}
 sport=str(p.get("sport") or "").upper()
 is_prop=str(p.get("market") or "").lower()=="player prop" and bool(p.get("player"))
 if not is_prop and (not p.get("team") or norm(p["team"]) in ("them","they","it","those","this")):return p
 if p.get("market")=="prediction market":return p
 if not recovery_needed(p):return p
 try:anchor=dt.date.fromisoformat(p.get("gameDate") or p.get("date") or "")
 except (ValueError,TypeError):return p
 quote=p.get("supportingQuotation") or ""
 pub=dt.datetime.combine(anchor,dt.time.min,tzinfo=ET)
 hint=matcher().day_hint({"quotation":quote},pub) if not p.get("gameDate") else None
 first=last=anchor if p.get("gameDate") else hint
 if first is None:first,last=anchor,anchor+dt.timedelta(days=7)
 sports=prop_recovery_leagues(p) if is_prop else [sport] if sport in LEAGUES else sorted(matcher().title_sports(quote)) or list(LEAGUES)
 if not sports:return p
 matches={}
 # A result is only unique if the entire relevant schedule was checked.
 for sp in sports:
  cur=first
  while cur<=last:
   day=cur.isoformat();cur+=dt.timedelta(days=1)
   key=("recovery",sp,day)
   if key not in cache:
    if time.monotonic()+8>deadline:return p
    try:
     req=urllib.request.Request(scoreboard_url(sp,day),headers={"User-Agent":"SignalResearch/1.0"})
     with urllib.request.urlopen(req,timeout=8) as res:
      cache[key]=json.loads(res.read()).get("events",[])
    except Exception as exc:
     print("Event recovery retry",sp,day,str(exc)[:120]);cache[key]=None
   if cache[key] is None:return p
   for event in cache[key]:
    eid=str(event.get("id") or "")
    if not eid or (p.get("eventId") and str(p["eventId"])!=eid):continue
    for comp in event.get("competitions",[]):
     teams=comp.get("competitors",[])
     if len(teams)!=2:continue
     selected=[t for t in teams if athlete_on_side(p,t,comp)] if is_prop and not p.get("team") else [t for t in teams if recovery_team_matches(p,t,sp)]
     if len(selected)!=1:continue
     a=selected[0];b=next(t for t in teams if t is not a)
     if p.get("opponent") and not team_matches(p["opponent"],b):continue
     # A scoreboard leader can appear in several games. Require independent
     # evidence for the opponent or date before inferring a player's fixture.
     if (is_prop or late_upload) and not (p.get("eventId") or p.get("gameDate") or hint or p.get("opponent")):
      if not matcher().alias_in_text(b.get("team",{}),quote):continue
     if not is_prop and not matcher().opponent_compatible({"quotation":quote},b.get("team",{})):continue
     try:
      start=dt.datetime.fromisoformat((comp.get("date") or event["date"]).replace("Z","+00:00"))
      game_day=start.astimezone(ET).date()
      if not first<=game_day<=last:continue
      if not all(t.get("team",{}).get("displayName") for t in teams):continue
     except (ValueError,TypeError,AttributeError,KeyError):continue
     matches[(sp,eid)]=(event,start,game_day,a,b,comp)
 # Context may distinguish several games; never select one merely because it is next.
 if len(matches)>1 and quote:
  contextual={k:v for k,v in matches.items() if matcher().alias_in_text(v[4]["team"],quote)}
  if len(contextual)==1:matches=contextual
 if len(matches)!=1:return p
 (matched_sport,eid),(event,start,day,a,b,comp)=next(iter(matches.items()))
 p.update(sport=matched_sport,eventId=eid,gameDate=day.isoformat(),startTime=start.isoformat(),
  team=a["team"]["displayName"],opponent=b["team"]["displayName"],recoveredMatch=True,
  scheduleUrl=next((link["href"] for link in event.get("links",[]) if link.get("href")),scoreboard_url(matched_sport,day.isoformat())))
 if is_prop:
  canonical=athlete_on_side(p,a,comp)
  if canonical and canonical!=p["player"]:
   p["selection"]=p["selection"].replace(p["player"],canonical,1);p["player"]=canonical
 # Preserve the original quoted line/odds and stable ID. A recovered line
 # is explicitly identified in persisted provenance, not attributed to the host.
 if spread_missing(p):
  spread=opening_spread(p,a,b,comp,event_cache,deadline)
  if spread is not None:
   p.update(market="spreads",line=spread,selection=f"{p['team']} {spread:+g}")
   p["provenance"]=(p.get("provenance") or "Source selection")+"; ESPN opening spread recovered (not handicapper-quoted)"
 print("Recovered event",p.get("id"),matched_sport,eid,p["gameDate"])
 return p

def next_scoreboard_day(day):
 return (dt.date.fromisoformat(day)+dt.timedelta(days=1)).isoformat()
def main(path,episode_titles=None):
 d=json.loads(pathlib.Path(path).read_text())
 pending=sorted((prepare_pending(p) for p in d.get("pendingPicks",[])),key=lambda p:p.get("gameDate") or "9999-12-31")
 oldpath=BASE/"score-candidates.json"
 old=json.loads(oldpath.read_text()) if oldpath.exists() else {"candidates":{}}
 active_ids={p.get("id") for p in d.get("history",[])+pending}
 result={k:v for k,v in old.get("candidates",{}).items() if k in active_ids}
 errors=[];cache={};summaries={};event_cache={};deadline=time.monotonic()+120
 today=dt.datetime.now(ET).date().isoformat()

 recovered=0
 recovery_cache={}
 recovery_deadline=min(deadline,time.monotonic()+45)

 # Prioritize recent records while rotating older
 # unresolved records across existing worker runs.
 unresolved=[
  p for p in pending
  if recovery_needed(p) and (dt.date.fromisoformat(today)-dt.timedelta(days=6)).isoformat() <= (p.get("date") or "") <= today
 ]
 unresolved.sort(
  key=lambda p:(p.get("date") or "",str(p.get("id"))),
  reverse=True
 )

 if unresolved:
  slot=int(time.time()//900)
  offset=(slot*20)%len(unresolved)
  unresolved=unresolved[offset:]+unresolved[:offset]

 for p in unresolved:
  if time.monotonic()+8>recovery_deadline:
   break

  # Late uploads of a dated daily show cannot establish a future fixture.
  # Keep the actual publication timestamp and never backdate a recommendation.
  late_upload=False
  title=(episode_titles or {}).get(p.get("episodeGuid"),"")
  printed=re.search(r"\b([A-Za-z]+ \d{1,2}, \d{4})\s*$",title)
  if printed and not p.get("eventId") and not p.get("gameDate"):
   try:show_day=dt.datetime.strptime(printed[1],"%B %d, %Y").date()
   except ValueError:show_day=None
   if show_day and show_day.isoformat()<p["date"] and not matcher().day_hint({"quotation":p.get("supportingQuotation") or ""},dt.datetime.combine(show_day,dt.time.min,tzinfo=ET)):
    late_upload=True
  before=(
   p.get("eventId"),
   p.get("gameDate"),
   p.get("startTime"),
   p.get("sport"),
   p.get("market"),
   p.get("line"),
   p.get("opponent")
  )

  if p.get("eventId") and not p.get("gameDate") and not spread_missing(p):
   p.update(recover_event(p,event_cache))
  else:
   p.update(
    recover_missing_event(
     p,recovery_cache,recovery_deadline,event_cache,late_upload
    )
   )

  after=(
   p.get("eventId"),
   p.get("gameDate"),
   p.get("startTime"),
   p.get("sport"),
   p.get("market"),
   p.get("line"),
   p.get("opponent")
  )

  if before!=after and p.get("eventId") and p.get("gameDate"):
   p["recoveredMatch"]=True
   recovered+=1

 # Persist recovered future games as well as finals.
 d["pendingPicks"]=pending

 pending.sort(
  key=lambda p:p.get("gameDate") or "9999-12-31"
 )

 def evaluate(p,events,fetch=True):
  summary=None
  if p.get("market","").lower()=="player prop":
   match=matching_final(p,events)
   if not match:return None
   event_id=str(match[0].get("id",""))
   if not event_id:return None
   if event_id not in summaries and fetch and time.monotonic()+15<=deadline:
    try:
     url="https://site.api.espn.com/apis/site/v2/sports/"+LEAGUES[p["sport"]]+"/summary?"+urllib.parse.urlencode({"event":event_id})
     req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"})
     with urllib.request.urlopen(req,timeout=15) as res:
      raw=res.read(12*1024*1024+1)
      if len(raw)>12*1024*1024:raise ValueError("summary too large")
      summaries[event_id]=json.loads(raw)
    except Exception as ex:
     errors.append({"event":event_id,"error":str(ex)[:200]});summaries[event_id]=None
   summary=summaries.get(event_id)
  return settle(p,events,summary)
 for p in pending:
  if time.monotonic()+15>deadline:break
  if p.get("eventId") and not p.get("gameDate"):
   p.update(recover_event(p,event_cache))
  if p.get("sport") not in LEAGUES or not p.get("gameDate") or p["gameDate"]>today or not p.get("team"):continue
  key=(p["sport"],p["gameDate"])
  if key not in cache:
   url=scoreboard_url(*key)
   try:
    req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"})
    with urllib.request.urlopen(req,timeout=15) as res:
     raw=res.read(12*1024*1024+1)
     if len(raw)>12*1024*1024:raise ValueError("scoreboard too large")
     cache[key]=json.loads(raw).get("events",[])
   except Exception as ex:
    errors.append({"sport":key[0],"date":key[1],"error":str(ex)[:200]});cache[key]=[]
  candidate=evaluate(p,cache[key])
  # A late Eastern game can appear in the following UTC date feed.
  # Never change the pick's original game date or event identity.
  if not candidate:
   next_key=(key[0],next_scoreboard_day(key[1]))
   if next_key not in cache:
    if time.monotonic()+15>deadline:continue
    try:
     req=urllib.request.Request(scoreboard_url(*next_key),headers={"User-Agent":"SignalResearch/1.0"})
     with urllib.request.urlopen(req,timeout=15) as res:
      raw=res.read(12*1024*1024+1)
      if len(raw)>12*1024*1024:raise ValueError("scoreboard too large")
      cache[next_key]=json.loads(raw).get("events",[])
    except Exception as ex:
     errors.append({"sport":next_key[0],"date":next_key[1],"error":str(ex)[:200]});cache[next_key]=[]
   extra=cache[next_key]
   known={str(e.get("id")) for e in cache[key]}
   cache[key]=cache[key]+[e for e in extra if str(e.get("id")) not in known]
   candidate=evaluate(p,cache[key])
  if not candidate and p.get("eventId"):
   previous_date=p.get("gameDate")
   p.update(recover_event(p,event_cache))
   recovered_date=p.get("gameDate")
   if recovered_date and recovered_date!=previous_date and recovered_date<=today:
    key=(p["sport"],recovered_date)
    if key not in cache and time.monotonic()+15<=deadline:
     try:
      req=urllib.request.Request(
       scoreboard_url(*key),
       headers={"User-Agent":"SignalResearch/1.0"})
      with urllib.request.urlopen(req,timeout=15) as res:
       cache[key]=json.loads(res.read()).get("events",[])
     except Exception as ex:
      errors.append({"event":p["eventId"],"error":str(ex)[:200]})
      cache[key]=[]
    candidate=evaluate(p,cache.get(key,[]))
  if candidate:
   if candidate["scoreUrl"]=="https://www.espn.com/":candidate["scoreUrl"]=scoreboard_url(*key)
   result[p["id"]]=candidate
 BASE.mkdir(parents=True,exist_ok=True)
 oldpath.write_text(json.dumps({"checkedAt":dt.datetime.now(dt.timezone.utc).isoformat(),"candidates":result,"errors":errors},indent=2)+"\n")
 # Only freshly verified finals settle records; stale candidates are not trusted.
 fresh={}
 for p in pending:
  key=(p.get("sport"),p.get("gameDate"))
  c=evaluate(p,cache.get(key,[]),fetch=False)
  if c:
   if c["scoreUrl"]=="https://www.espn.com/":c["scoreUrl"]=scoreboard_url(*key)
   for field in ("startTime","opponent"):
    if p.get(field):c[field]=p[field]
   result[p["id"]]=c;fresh[p["id"]]=c
 if fresh or recovered:
  import importlib.util
  spec=importlib.util.spec_from_file_location("publisher",pathlib.Path(__file__).with_name("publish-transcript.py"))
  publisher=importlib.util.module_from_spec(spec);spec.loader.exec_module(publisher)
  apply_settlements(d,fresh)
  d["asOf"]=dt.datetime.now(dt.timezone.utc).isoformat()
  publisher.write_snapshot(pathlib.Path(path).parent,d)
 print("Score candidates",len(result),"newly settled",len(fresh),"errors",len(errors),flush=True)
 print('Recovered event associations',recovered,flush=True)
 return len(fresh)+recovered
if __name__=="__main__":main(sys.argv[1])




