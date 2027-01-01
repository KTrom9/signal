"""Immediate conservative transcript publisher. No AI, odds requests or paid service.
Verified subsets publish independently; unsupported and ambiguous language stays private."""
import datetime as dt, hashlib, importlib.util, json, os, pathlib, re, sys, time, urllib.parse, urllib.request
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/Detroit")
UTC=dt.timezone.utc
LEAGUES={"NFL":"football/nfl","NCAAF":"football/college-football","NBA":"basketball/nba","NCAAB":"basketball/mens-college-basketball","NHL":"hockey/nhl","MLB":"baseball/mlb"}
SOURCES={"The Daily Juice","Sharp or Square","Kickoff with Boomer and Valenti"}
REGISTERED_PLATFORMS={"X","YouTube","Reddit","Discord","Podcast","Website"}
def registered_episode(ep):
 return ep.get("source") in SOURCES or (
  ep.get("registeredSource") is True
  and ep.get("sourcePlatform") in REGISTERED_PLATFORMS
  and isinstance(ep.get("source"),str)
  and bool(ep["source"].strip())
 )
def verified_podcast_speaker(ep,seconds):
 # Named publisher cues or a stable numbered publisher cue with an explicit,
 # unambiguous full-name self-introduction. Never infer from the show roster.
 if ep.get("model")!="publisher transcript":return None
 hosts={str(name).strip().casefold():name for name in ep.get("registeredHosts",[]) if isinstance(name,str)}
 def label(seg):
  m=re.match(r"^(Speaker\s+\d+):\s*",str(seg.get("text","")),re.I)
  return str(seg.get("speaker") or (m.group(1) if m else "")).strip().casefold()
 introductions={}
 cues=ep.get("segments",[])
 cue_labels={label(s) for s in cues if s.get("start",0)<=seconds<=s.get("end",0)}
 if not cue_labels: # extraction timestamps are floored to an integer second
  cue_labels={label(s) for s in cues if seconds<=s.get("start",0)<seconds+1}
 names=dict(hosts)
 for alias,full in (ep.get("registeredSpeakerAliases") or {}).items():
  if isinstance(alias,str) and isinstance(full,str) and full.casefold() in hosts:names[alias.casefold()]=hosts[full.casefold()]
 # Combine adjacent introduction cues without crossing speaker turns.
 turns=[]
 for seg in cues:
  sp=label(seg)
  if seg.get("start",0)>180:break
  raw=re.sub(r"^Speaker\s+\d+:\s*","",str(seg.get("text","")),flags=re.I)
  if turns and turns[-1][0]==sp:turns[-1]=(sp,turns[-1][1]+" "+raw)
  else:turns.append((sp,raw))
 for sp,raw in turns:
  if not re.fullmatch(r"speaker\s+\d+",sp):continue
  if not hosts:
   for intro in re.finditer(r"(?:^|[.!?]\s+)(?:I'm|I am|My name is) (?:your host,? )?([A-Z][a-z]+(?:[-\x27][A-Z][a-z]+)? [A-Z][a-z]+)(?=[,.!]|$)",raw):
    if re.search(r"\b(?:your host|welcome to|hosting)\b",raw,re.I):
     introductions.setdefault(sp,set()).add(intro[1])
  for name,full in names.items():
   if re.search(r"\b(?:i am|i'm|my name is|this is)\s+(?:your host(?: tonight)?[, ]+)?"+re.escape(name)+r"(?=[,.!?]|$)",raw,re.I):
    introductions.setdefault(sp,set()).add(full)
 matches=set()
 for sp in cue_labels:
  if sp in hosts:matches.add(hosts[sp])
  elif sp in names:matches.add(names[sp])
  elif len(introductions.get(sp,set()))==1:matches.add(next(iter(introductions[sp])))
 return next(iter(matches)) if len(matches)==1 and len(cue_labels)==1 else None
def norm(s):return re.sub(r"[^a-z0-9]","",str(s).lower())
def iso(s):return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
def completed(ep):
 return ep.get("complete") is True or ("complete" not in ep and ep.get("status")=="machine_transcript_unreviewed" and bool(ep.get("segments")) and bool(ep.get("transcribedAt")))
def stable_partial_segments(ep):
 if ep.get("status")!="machine_transcript_partial":return []
 try:safe_until=float(ep["nextOffset"])-10
 except (KeyError,TypeError,ValueError):return []
 if safe_until<10:return []
 out=[]
 for segment in ep.get("segments",[]):
  try:
   if float(segment["end"])<=safe_until:out.append(segment)
  except (KeyError,TypeError,ValueError):continue
 return out
def reviewable(ep):return completed(ep) or bool(stable_partial_segments(ep))
def normalize_episode(ep):
 ep=dict(ep)
 if ep.get("registeredSource") and ep.get("youtubeVideoId") and ep.get("sourcePlatform")=="YouTube":
  ep["sourcePlatform"]="Podcast"
 if not completed(ep):ep["segments"]=stable_partial_segments(ep)
 if completed(ep) and not ep.get("date") and ep.get("publishedAt"):
  ep["date"]=iso(ep["publishedAt"]).astimezone(ET).date().isoformat()
 return ep
def sentences(segments):
 # Join contiguous cues belonging to the same speaker; preserve starting timestamp.
 # Split at sentence boundaries, not decimals; trailing clauses still require explicit evidence.
 buf=""; start=0; speaker=None
 for seg in segments:
  raw=str(seg.get("text","")).strip()
  m=re.match(r"^(Speaker\s+\d+):\s*",raw,re.I)
  sp=m.group(1).lower() if m else seg.get("speaker")
  if buf and sp!=speaker:
   yield start,buf.strip()
   buf=""
  if not buf:start=seg.get("start",0)
  speaker=sp
  if m:raw=raw[m.end():]
  buf=(buf+" "+raw).strip()
  while True:
   m=re.search(r"(?<![A-Z]\.[A-Z])[.!?](?=\s|$)",buf)
   if not m:break
   end=m.end();sentence=buf[:end].strip();buf=buf[end:].strip()
   yield start,sentence
   start=seg.get("start",start)
  if len(buf)>1600:buf=""
 if buf.strip():yield start,buf.strip()
# Conservative explicit declarations, including completed machine transcripts.
# Unknown or market-ambiguous language remains in private review.
CUE=re.compile(r"^(?:(?:so|but|and|again|once again)[, ]+)*(?:give me|i(?:'m| am) (?:taking|playing|laying|going with|betting)|i(?:'ll| will) (?:take|play|lay|bet)|we(?:'re| are) (?:going with|taking|playing)|(?:my|our) (?:official |best )?(?:pick|bet|play) is|(?:my|our|the) (?:official |best )?plays? for (?:today|tonight)|pick of the day)\s*[:,]?\s+",re.I)
BLOCK=re.compile(r"\b(?:if|unless|maybe|might|would|could|lean(?:ing)?|hypothetical|yesterday|last (?:week|night|game)|teas(?:er|ing|e)|parlay|first half|second half|quarter|period|player prop|alternate|regulation|three.way|not (?:taking|playing|betting)|(?:he|she|you|they) (?:said|took|bet)|scratch that|take that back)\b",re.I)
CONDITIONAL=re.compile(r"^(?:only if|if |unless |(?:but )?(?:i'm|i am) (?:not|no longer) (?:taking|playing|betting)|scratch that|take that back|actually[, ]+no\b)",re.I)
ALTERNATE_LINE_ADJUSTMENT=re.compile(r"^if\b(?=.{0,140}\b(?:buy|get|take)\s+(?:it|the number)\b)",re.I)
def conditional_follow_up(rows,index):
 if index+1>=len(rows):return False
 following=rows[index+1][1].strip()
 return bool(CONDITIONAL.search(following) and not ALTERNATE_LINE_ADJUSTMENT.search(following))
WORDS={w:i for i,w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS={w:10*i for i,w in enumerate("zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()) if i>=2}
WHISPER_TYPOS=(
 (re.compile(r"\bcooper\s+cup\b",re.I),"Cooper Kupp"),
 (re.compile(r"\bdevontae\s+smith\b",re.I),"DeVonta Smith"),
 (re.compile(r"\bt\.?j\.?\s+hackinson\b",re.I),"T.J. Hockenson"),
 (re.compile(r"\boregon\s+savior\b",re.I),"Oregon State"),
)
def spoken(s):
 s=s.replace("’","'").replace("−","-")
 for pat,rep in WHISPER_TYPOS:s=pat.sub(rep,s)
 def conv(m):
  a=m.group(0).lower().replace("-"," ").split()
  if a[0] in TENS:return str(TENS[a[0]]+(WORDS.get(a[1],0) if len(a)>1 else 0))
  return str(WORDS[a[0]])
 s=re.sub(r"\b(?:"+ "|".join(TENS)+r")(?:[- ](?:"+ "|".join(k for k,v in WORDS.items() if 0<v<10)+r"))?\b|\b(?:"+ "|".join(WORDS)+r")\b",conv,s,flags=re.I)
 s=re.sub(r"(\d+)\s+(?:and\s+)?(?:a\s+)?half\b",r"\1.5",s,flags=re.I)
 s=re.sub(r"(\d+)\s+point\s+(\d)\b",r"\1.\2",s,flags=re.I)
 s=re.sub(r"\b(minus|plus|laying)\s+the\s+(?=\d)",r"\1 ",s,flags=re.I)
 return s
NUM=r"\d{1,3}(?:\.\d+)?(?!\d|\.\d)"
TEAM=r"[A-Za-z][A-Za-z0-9 .&'’-]{1,55}?"
SIGN=r"(?:minus|plus|laying|[+-])"
TAIL=r"(?=\s*(?:$|[.,;!?]|\bat\b|\bhere\b|\btonight\b|\btoday\b|\bagainst\b|\bup against\b|\bon the road\b|\bon the game\b|\bin\b|\bfor\b|\bto beat\b|\bbecause\b|\bpoints?\b|\bas well\b|\bto cover\b|\bon (?:Sunday|Monday|Thursday|Friday|Saturday|Tuesday|Wednesday)\b|\band the (?:over|under)\b|\(-|\(\+))"
RECAP_FRAME=re.compile(r"^(?:(?:so|now|okay)[, ]+)?(?:here (?:are|were)|let's recap|recapping|looking back at|a recap of).{0,100}\b(?:yesterday|last (?:week|night|game))\b",re.I)
# Recommendations need not contain the words "official pick". Still require an
# explicit market and original line; broad opinions remain private review leads.
CONVERSATIONAL_CUE=re.compile(r"^(?:(?:so|but|and|again)[, ]+)*(?:i(?:'m| am) going to (?:take|play|lay|bet)|we(?:'re| are) going to (?:take|play|lay|bet)|i want to (?:play|bet|take)|we(?:'re| are) good to (?:play|bet|take)|i like|i love|we like|we love)\s+(?:the\s+)?",re.I)
TOTAL_FIRST_CUE=re.compile(r"^(?:(?:so|and|but)[, ]+)*(?:we(?:'re| are) going|i(?:'m| am) playing|i(?:'m| am) taking|i want to play)\s+(?:the\s+)?(over|under)\s+",re.I)
TAKE_AGAINST_CUE=re.compile(r"^i(?:'m| am) going to go against the[, ]+quote[, ]+professional money here and take\s+(?:the\s+)?",re.I)
RECOMMENDATION_BLOCK=re.compile(r"\b(?:not (?:a bet|a play|playing|betting|taking)|pass(?:ing)? on|stay away|too expensive|too much|not going to|no bet|would have|in the contest|contest lines|recap|last season)\b",re.I)
def retrospective(ep):
 title=ep.get("title","")
 return bool(re.search(r"\b(?:recap|reactions?)\b",title,re.I) and not re.search(r"\b(?:preview|picks?|best bets?|tonight|today)\b",title,re.I))
def conversational_declarations(episode,rows):
 if retrospective(episode):return []
 # Run only in forward-looking betting episodes. Reaction-only and season
 # futures discussions are not current recommendations.
 title=episode.get("title","")
 out=[]
 for i,(stamp,original) in enumerate(rows):
  raw=original.strip().replace("’","'")
  if BLOCK.search(raw) or RECOMMENDATION_BLOCK.search(raw):continue
  if i>0 and RECAP_FRAME.search(rows[i-1][1].strip()):continue
  if conditional_follow_up(rows,i) or (i+1<len(rows) and RECOMMENDATION_BLOCK.search(rows[i+1][1].strip())):continue
  cue=CONVERSATIONAL_CUE.match(raw) or TAKE_AGAINST_CUE.match(raw)
  total=TOTAL_FIRST_CUE.match(raw)
  body=None
  if cue:
   body=raw[cue.end():]
   body=re.sub(r"\b(?:catching|getting)\s+(?=\d|[a-z])","plus ",body,flags=re.I)
  elif total:
   # Direction-first totals must explicitly name both teams. Repeated line
   # and direction must agree; an adjacent teaser is never parsed as a single.
   normalized=spoken(raw[total.end():])
   m=re.match(rf"^({NUM})\s+for\s+({TEAM})\s+(?:and|versus|vs\.?|against)\s+({TEAM})\s+(over|under)\s+({NUM})(?=\s*(?:at\b|[.,!?;]|$))",normalized,re.I)
   if m and total[1].lower()==m[4].lower() and float(m[1])==float(m[5]):
    body=f"{m[2]} vs {m[3]} {m[4]} {m[5]}"+normalized[m.end():]
  if not body:continue
  parsed=declarations({"complete":True,"segments":[{"start":stamp,"text":"Give me "+body}]})
  for c in parsed:
   c.update(quotation=original[:240],context=" ".join(x[1] for x in rows[max(0,i-3):i+3])[:1500],conversationalEvidence=True)
   out.append(c)
 return out
# Weekly NFL matchup-by-matchup predictions. Preserve the originally announced
# spread from its matchup header; never infer a speaker or a wager.
BOOMER_NAME=r"[A-Z][A-Za-z0-9'-]*(?:\s+[A-Z][A-Za-z0-9'-]*){0,2}"
BOOMER_NUMBER=r"(?:\d+(?:\.\d+)?|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)(?:\s+and\s+(?:a\s+)?half)?)"
BOOMER_HEADER=re.compile(rf"(?<![A-Za-z])(?:[Tt]he\s+)?({BOOMER_NAME})\s+(?i:are\s+)?(?i:laying|lay in|lay at|layin)\s+({BOOMER_NUMBER})\s*(?i:points?\s+)?(?i:against|at|in|to|,?\s*they go to take on|as they take on|as they travel to)\s+(?i:the\s+)?({BOOMER_NAME})(?=\s|[.,!?]|$)")
BOOMER_TAKE=re.compile(rf"\b(?i:give me|i(?:'ll| will) take|i(?:'m| am) taking|i(?:'m| am| gonna) going to take|i(?:'m| am) gonna take|let's take)\s+(?i:the\s+)?([A-Za-z0-9'-]+(?:\s+[A-Za-z0-9'-]+){{0,2}})(?=\s|[.,!?]|$)")
def nfl_name(s):
 key=norm(s)
 for group in (("49ers","niners","sanfrancisco","sanfrancisco49ers"),("patriots","pats","newengland","newenglandpatriots"),("jags","jaguars","jacksonville","jacksonvillejaguars"),("bucs","buccaneers","tampabay","tampabaybuccaneers"),("chiefs","kansascity","kansascitychiefs"),("seahawks","seattle","seattleseahawks"),("raiders","lasvegas","lasvegasraiders"),("cowboys","dallas","dallascowboys"),("falcons","atlanta","atlantafalcons"),("chargers","bolts","losangeleschargers"),("jets","newyorkjets"),("giants","newyorkgiants"),("cardinals","cards","arizona","arizonacardinals"),("colts","indy","indianapolis","indianapoliscolts")):
  if key in group:return group[0]
 return key
def boomer_declarations(ep):
 if not re.search(r"\bWeek\s+\d+\b",ep.get("title",""),re.I) or not re.search(r"\bpicks\b",ep.get("title",""),re.I):return []
 pieces=[];offsets=[];n=0
 for seg in ep.get("segments",[]):
  raw=re.sub(r"^Speaker\s+\d+:\s*","",str(seg.get("text","")),flags=re.I).strip().replace("’","'")
  if raw:offsets.append((n,float(seg.get("start",0))));pieces.append(raw);n+=len(raw)+1
 text=" ".join(pieces)
 def stamp(pos):return max(0,int(next((s for off,s in reversed(offsets) if off<=pos),0)))
 frames=list(BOOMER_HEADER.finditer(text));out=[]
 for i,frame in enumerate(frames):
  favorite,num,dog=frame.groups()
  favorite=favorite.strip();dog=dog.strip()
  if nfl_name(favorite)==nfl_name(dog):continue
  try:line=float(spoken(num))
  except ValueError:continue
  if not 0<line<=45 or line*2!=round(line*2):continue
  end=min(frames[i+1].start() if i+1<len(frames) else len(text),frame.end()+3000)
  local=text[frame.end():end]
  choices=[]
  for m in BOOMER_TAKE.finditer(local):
   # Keep the literal selection statement, and require a complete unqualified
   # choice in its own clause. No extrapolation from likes, hypothetical lines,
   # prior-game results, or anonymous speaker turns.
   lo=max(local.rfind(".",0,m.start()),local.rfind("?",0,m.start()),local.rfind("!",0,m.start()))+1
   hi=min([p for p in (local.find(".",m.end()),local.find("?",m.end()),local.find("!",m.end())) if p>=0] or [len(local)])
   clause=local[lo:hi]
   if BLOCK.search(clause) or RECOMMENDATION_BLOCK.search(clause) or re.search(r"\b(?:i guess|i think i would|no bet|wouldn't bet|not a bet|moneyline|money line|straight up|outright)\b",clause,re.I):continue
   names=m[1].split()
   selected=next((" ".join(names[:j]) for j in range(len(names),0,-1) if nfl_name(" ".join(names[:j])) in (nfl_name(favorite),nfl_name(dog))),None)
   if selected is None:continue
   side=nfl_name(selected)
   # Explicit alternative line anywhere in the recommendation clause is held.
   if re.search(r"\b(?:minus|plus|laying|catching|getting)\s+\d",spoken(clause),re.I):continue
   team,opp,spread=(favorite,dog,-line) if side==nfl_name(favorite) else (dog,favorite,line)
   choices.append({"alias":team,"opponentAlias":opp,"market":"spreads","direction":None,"line":spread,"quotedPrice":None,"reportedUnits":None,"seconds":stamp(frame.end()+m.start()),"quotation":local[m.start():m.start(1)+len(selected)][:240],"context":(frame[0]+" | "+clause.strip())[:1500],"boomerPredictionEvidence":True})
  # Conflicting host predictions require speaker review. Do not double-count
  # anonymous opposing selections as a single source's consensus.
  if choices and len({nfl_name(x["alias"]) for x in choices})==1:out.append(choices[0])
 return out

def announced_list_declarations(episode):
 # A declared count, explicit sport, and current-day betting context gate this
 # generic parser. Individual market lines are never synthesized or completed.
 if not registered_episode(episode):return []
 chunks=[];offsets=[];length=0
 for segment in episode.get("segments",[]):
  raw=re.sub(r"^Speaker\s+\d+:\s*","",str(segment.get("text","")),flags=re.I).strip()
  if raw:
   offsets.append((length,float(segment.get("start",0))))
   chunks.append(raw);length+=len(raw)+1
 text=" ".join(chunks)
 text=re.sub(r"\band\s+and\s+half\b","and half",text,flags=re.I)
 text=spoken(text)
 intro=re.search(r"\b(?P<count>\d{1,2})\s+(?P<sport>NBA|NFL|NCAAF|NCAAB|NHL|MLB)\s+(?:official\s+)?(?:bets?|picks?|plays?)\s+for\s+(?:today|tonight)\b",text,re.I)
 if not intro:return []
 expected=int(intro["count"])
 if not 1<=expected<=10:return []
 sport=intro["sport"].upper()
 tail=text[intro.end():intro.end()+1800]
 lines=list(re.finditer(r"(?<![A-Za-z])(?P<sign>plus|minus|laying|\+|-)\s*(?P<line>\d{1,3}(?:\.\d+)?)\b",tail,re.I))
 candidates=[]
 cursor=0
 for match in lines:
  prefix=tail[cursor:match.start()]
  alias=re.split(r"\b(?:and|the)\b",prefix,flags=re.I)[-1].strip(" ,.;:-")
  alias=re.sub(r"\s+"," ",alias)
  try:line=float(match["line"])
  except ValueError:continue
  if not alias or len(alias)>55 or not 0<line<=45 or abs(line*2-round(line*2))>1e-9:continue
  direction=match["sign"].lower()
  signed=line if direction in ("plus","+") else -line
  start=intro.end()+match.start()
  seconds=max(0,int(next((stamp for offset,stamp in reversed(offsets) if offset<=start),0)))
  excerpt=(alias+" "+match.group(0)).strip()
  candidates.append({
   "alias":alias,"market":"spreads","direction":None,"line":signed,
   "quotedPrice":None,"reportedUnits":None,"seconds":seconds,
   "quotation":excerpt[:240],"context":tail[:1500],
   "explicitSport":sport,"announcedListEvidence":True,
  })
  cursor=match.end()
 if len(candidates)!=expected:return []
 if len({(norm(c["alias"]),c["line"]) for c in candidates})!=expected:return []
 return candidates

def priced_card_declarations(episode,rows):
 out=[]
 for i,(stamp,raw) in enumerate(rows):
  m=re.fullmatch(r"(?:And )?take (?:the )?("+TEAM+r"),?\s+("+SIGN+r")\s*("+NUM+r")\s+at\s+(minus|plus)\s+(\d{3})[.!]?",spoken(raw),re.I)
  if not m or not i or not re.search(r"\b(?:rather just lay|my (?:pick|bet|play) is|I'm taking)\b",rows[i-1][1],re.I):continue
  alias,sign,n,ps,price=m.groups();line=float(n)*(1 if sign.lower() in ("plus","+") else -1)
  out.append(dict(alias=alias,opponentAlias=None,market="spreads",line=line,direction=None,quotedPrice=int(price)*(1 if ps.lower()=="plus" else -1),reportedUnits=None,seconds=int(stamp),quotation=raw[:240],context=" ".join(t for _,t in rows[max(0,i-5):i+2])[:1500],cardEvidence=True))
 return out

def same_game_teaser_declarations(episode,rows):
 out=[]
 for i,(stamp,raw) in enumerate(rows):
  normalized=spoken(raw)
  m=re.search(r"\bI(?:'m| am) going to tease\s+("+TEAM+r")\s+("+SIGN+r")\s*("+NUM+r"),?\s+same.game teaser\s+(over|under)\s+("+NUM+r")(?:\s+for\s+(minus|plus)\s+(\d{1,3}(?: \d{2})?))?(?:\s+for\s+("+NUM+r")\s+units?)?",normalized,re.I)
  if not m or re.search(r"\b(?:if|maybe|might|not going to)\b",normalized,re.I):continue
  alias,sign,line,direction,total,price_sign,price,units=m.groups()
  line=float(line)*(1 if sign.lower() in ("plus","+") else -1);total=float(total)
  if not (0<abs(line)<=45 and 0<total<=400):continue
  # Half-point lines have unambiguous two-leg grading, independent of push rules.
  if line%1==0 or total%1==0:continue
  odds=int(price.replace(" ",""))*(1 if price_sign.lower()=="plus" else -1) if price else None
  if odds is not None and abs(odds)<100:odds=None
  out.append(dict(alias=alias,opponentAlias=None,market="same-game teaser",line=line,direction=direction.lower(),teaserTotal=total,quotedPrice=odds,reportedUnits=float(units) if units else None,seconds=int(stamp),quotation=raw[:240],context=" ".join(t for _,t in rows[max(0,i-4):i+2])[:1500],cardEvidence=True))
 return out

def recap_rows(ep,rows):
 # Split only before a new registered speaker making a selection. Do not split
 # a matchup or attribute a second handicapper's pick to the first.
 if ep.get("model")!="publisher recap":return rows
 hosts=[h for h in ep.get("registeredHosts",[]) if isinstance(h,str)]
 names=hosts+[h.split()[0] for h in hosts if sum(x.split()[0].casefold()==h.split()[0].casefold() for x in hosts)==1]
 if not names:return rows
 names="|".join(re.escape(n) for n in sorted(set(names),key=len,reverse=True))
 pattern=rf"(?i)\s*[,;]?\s+(?:while|whereas|and)\s+(?=(?:{names})\s+(?:backs|takes|likes|lays|plays|picks|bets|is taking|is playing)\b)"
 return [(stamp,clause.strip()) for stamp,raw in rows for clause in re.split(pattern,raw) if clause.strip()]

def recap_declarations(ep):
 # Written recaps are third-person evidence, never impersonated as audio.
 # Use the explicitly named host, forward-looking selection and literal line.
 out=[]
 hosts=list(ep.get("registeredHosts",[]))
 if ep.get("source")=="The Daily Juice":hosts+=["Matt Perrault"]
 names={name.casefold():name for name in hosts if isinstance(name,str)}
 for name in list(names.values()):
  surname=name.split()[-1].casefold()
  if sum(n.split()[-1].casefold()==surname for n in hosts)==1:names[surname]=name
 if not names:return []
 person="|".join(re.escape(n) for n in sorted(names,key=len,reverse=True))
 cue=rf"\b(?P<person>{person})\s+(?:backs|backed|takes|took|plays|played|picks|picked|bets|bet|is taking|is playing|is going with)\s+(?:the\s+)?"
 for seg in ep.get("segments",[]):
  for _,sentence in recap_rows(ep,[(seg["start"],x) for x in re.split(r"(?<=[.!?])\s+",seg["text"])]):
   if re.search(r"\b(?:last (?:week|night)|yesterday|cashed|won|lost|push(?:ed)?|if|might|maybe|would|could|think about|parlay|teaser)\b",sentence,re.I):continue
   for m in re.finditer(rf"{cue}(?P<team>[A-Za-z][A-Za-z .’'-]{{0,50}}?)\s*(?P<line>[+-]\s*\d+(?:\.5)?)(?![\d.])(?:\s*(?:at\s+)?\(?(?P<price>[+-]\d{{3,4}})\)?)?",sentence,re.I):
    line=float(m["line"].replace(" ",""))
    if not 0<abs(line)<=45:continue
    quote=m.group(0);tail=sentence[m.end():]
    opposite=re.match(r"\s+against\s+(?:the\s+)?([A-Za-z][A-Za-z .’'-]*?)(?=,|[.!?]|$|\s+and\s+)",tail,re.I)
    opponent=opposite[1].strip() if opposite else None
    price=int(m["price"]) if m["price"] and abs(int(m["price"]))>=100 else None
    out.append(dict(alias=m["team"].strip(),opponentAlias=opponent,market="spreads",direction=None,line=line,quotedPrice=price,reportedUnits=None,seconds=int(seg["start"]),quotation=quote,context=sentence,recapSpeaker=names[m["person"].casefold()]))
   for m in re.finditer(rf"\b(?P<person>{person})\s+(?:lays|is laying)\s+(?:the\s+)?(?P<line>\d+(?:\.5)?)\s+with\s+(?:the\s+)?(?P<team>[A-Za-z][A-Za-z .’'-]*?)(?=,|[.!?]|$|\s+against\s+)",sentence,re.I):
    line=-float(m["line"])
    if 0<abs(line)<=45:out.append(dict(alias=m["team"].strip(),opponentAlias=None,market="spreads",direction=None,line=line,quotedPrice=None,reportedUnits=None,seconds=int(seg["start"]),quotation=m.group(0),context=sentence,recapSpeaker=names[m["person"].casefold()]))
 return out

def special_market_declarations(ep,rows):
 # Literal market phrases from explicit declarations, including mixed-market closing cards.
 out=[]
 def add(stamp,quote,context,**fields):
  out.append(dict(alias=None,opponentAlias=None,market=None,direction=None,line=None,quotedPrice=None,reportedUnits=None,seconds=int(stamp),quotation=quote[:240],context=context[:1500]) | fields)
 for i,(stamp,raw) in enumerate(rows):
  q=spoken(raw)
  local=" ".join(t for _,t in rows[max(0,i-4):i+3])
  direct=re.search(r"\b(?:give me|let's (?:go|take)|(?:then )?we(?:'re| are) going with|i(?:'ll| will) take|i(?:'m| am) (?:taking|playing)|(?:the )?(?:other|next|second) play i like is)\s+(?:the\s+)?",q,re.I)
  if direct and not re.search(r"\b(?:if|unless|maybe|might|would|could|not taking|scratch that)\b",q,re.I):
   body=q[direct.end():]
   m=re.match(rf"({TEAM})\s*,?\s+(over|under)\s+({NUM})\s+((?:(?:passing|rushing|receiving|reception|longest rush|total)\s+)?(?:yards|points|rebounds|assists|receptions|goals|shots|strikeouts|touchdowns))\b",body,re.I)
   if m:
    player=re.sub(r"\s+(?:going|getting)$","",m[1],flags=re.I)
    add(stamp,raw,local,alias=player,player=player,market="player prop",direction=m[2].lower(),line=float(m[3]),propMetric=m[4].lower())
   m=re.match(rf"({TEAM})\s+(?:(?:to win the )?first[- ]half(?:\s+money\s*line)?|first[- ]half\s+money\s*line)\b",body,re.I)
   if m and re.search(r"\b(?:to win the first[- ]half|first[- ]half money\s*line)\b",body,re.I):
    add(stamp,raw,local,alias=m[1],market="first-half moneyline")
   else:
    m=re.match(rf"({TEAM})\s+(?:on the )?money\s*line\b",body,re.I)
    if m:add(stamp,raw,local,alias=m[1],market="moneyline")
  m=re.search(rf"\b(?:bet|play|take)\s+(?:the\s+yes\s+on\s+)?({TEAM})\s+to throw (?:a pick|an interception)\b",q,re.I)
  if m and not re.search(r"\b(?:if|unless|maybe|might|would|could|not bet)\b",q,re.I):
   add(stamp,raw,local,alias=m[1],player=m[1],market="player prop",direction="yes",propMetric="interception")
  # Explicit same-game teaser: carry both legs and spoken price together.
  m=re.search(rf"\bsame[- ]game teaser(?: of)?[. :]+(?:the )?({TEAM})\s+({SIGN})\s*({NUM})\s+and\s+(?:the )?(over|under)(?:\s+at)?\s+({NUM})(?:\s+for\s+(minus|plus|[+-])\s*(\d{{3}}))?",spoken(" ".join(t for _,t in rows[i:i+2])),re.I)
  if m and re.search(r"\bsame[- ]game teaser\b",q,re.I) and not re.search(r"\b(?:if|maybe|might|would|could)\b",q,re.I):
   alias,sign,line,direction,total,ps,price=m.groups()
   add(stamp," ".join(t for _,t in rows[i:i+2]),local,alias=alias,market="same-game teaser",line=float(line)*(1 if sign.lower() in ("plus","+") else -1),direction=direction.lower(),teaserTotal=float(total),quotedPrice=int(price)*(1 if ps in ("plus","+") else -1) if price else None)
 return out

PERIOD_TOTAL_RE=re.compile(rf"^({TEAM})(?:'s?)?\s+(first|second|third|1st|2nd|3rd)[- ]period\s+(over|under)\s+({NUM})(?:\s+(?:on the road\s+)?(?:at|against|up against)\s+(?!minus\b|plus\b|[+-]?\d)(?:the\s+)?({TEAM}){TAIL})?",re.I)
def parse_period_total(clean):
 m=PERIOD_TOTAL_RE.match(clean)
 if not m:return None
 alias,per,direction,line,opp=m.groups()
 label={"first":"first","1st":"first","second":"second","2nd":"second","third":"third","3rd":"third"}[per.lower()]
 return m,{"alias":alias.strip(),"opponentAlias":opp.strip() if opp else None,"market":f"{label}-period total","direction":direction.lower(),"line":float(line)}

def declarations(episode):
 if episode.get("model")=="publisher recap":
  if episode.get("youtubeVideoId"):
   picks=[]
   for seg in episode.get("segments",[]):
    text=seg["text"]
    m=re.fullmatch(r"(?:my |our )?(?:free |official |best )?(?:pick|bet|play)\s*[:\-]\s*(.+?)[.!]?",text,re.I)
    if not m or BLOCK.search(text):continue
    body=re.sub(r"\s+(?:ML|money ?line)$"," moneyline",m[1],flags=re.I)
    c=matchup_declaration(episode,seg["start"],"Give me "+body)
    if c:c.update(quotation=text);picks.append(c)
   return picks
  return recap_declarations(episode)
 if not reviewable(episode):return []
 found=[]
 rows=list(sentences(episode.get("segments",[])))
 for i,(stamp,original) in enumerate(rows):
  raw=original.strip().replace("’","'")
  # A speaker may pivot from commentary to a direct wager, or give the
  # quoted spread immediately after naming the team in a separate sentence.
  pivot=re.search(r",\s+but (I(?:'m| am) (?:going to|gonna) take\b.*)$",raw,re.I)
  if pivot and not re.search(r"\b(?:if|unless|yesterday|last night)\b",raw,re.I):raw=pivot[1]
  raw=re.sub(r"^I(?:'m| am) (?:(?:going to|gonna) take|also on)\s+","Give me ",raw,flags=re.I)
  cue=CUE.match(raw)
  if cue and re.fullmatch(r"(?:the )?[A-Za-z .&'-]{2,38}[.]",raw[cue.end():],re.I) and i+1<len(rows):
   stamp2,following=rows[i+1]
   follow=re.match(r"^I (?:got|took) ((?:plus|minus)\s+.+)",following,re.I)
   if follow and 0<=stamp2-stamp<=12 and not conditional_follow_up(rows,i+1) and not any(s.get("speaker") or re.match(r"Speaker \d+:",s.get("text",""),re.I) for s in episode.get("segments",[]) if stamp<=s.get("start",0)<=stamp2):
    raw=raw[:-1]+" "+follow[1]
    original+=" "+following
  if not cue and not BLOCK.search(raw) and not RECOMMENDATION_BLOCK.search(raw):
   # Spoken introductions often precede a direct bet in the same caption.
   prefix=re.match(r"^(?:all right|okay|ok|so|for (?:my|our) (?:first|next|last|final) (?:bet|pick|play))[,.:! ]+",raw,re.I)
   if prefix and CUE.match(raw[prefix.end():]):
    raw=raw[prefix.end():];cue=CUE.match(raw)
  if not cue:continue
  if i>0 and RECAP_FRAME.search(rows[i-1][1].strip()):continue
  if conditional_follow_up(rows,i):continue
  context=" ".join(x[1] for x in rows[max(0,i-3):i+3])[:1500]
  body=spoken(raw[cue.end():]).strip()
  body=re.sub(r"^(?:(?:it\s+)?with\s+)?(?:the\s+)*","",body,flags=re.I)
  total=re.fullmatch(rf"(over|under)\s+({NUM})\s+(?:with|for|in)\s+(?:the )?({TEAM})\s+(?:and|vs\.?|versus|at|against)\s+(?:the )?({TEAM})(?: in (?:that|this) match ?up(?: there)?)?[.!]?",body,re.I)
  if total:body=f"{total[3]} vs {total[4]} {total[1]} {total[2]}"
  if re.search(r"\b(?:laying|lay)\s*$",cue[0],re.I):
   body=re.sub(r"^the\s+(?=\d)","",body,flags=re.I)
   if re.match(r"\d",body):body="laying "+body
  body=re.sub(r"\bhere(?=\s+at\s+(?:plus|minus|[+-]))","",body,flags=re.I)
  body=re.sub(r"\s+"," ",body).strip()
  pt=parse_period_total(body)
  if pt:
   pm_match,pt_data=pt
   suffix=body[pm_match.end():]
   pm=re.search(r"\b(?:at\s+)?\(?\s*(minus|plus|[+-])\s*(\d{3,4})\b",suffix,re.I)
   price=(int(pm[2])*(1 if pm[1].lower() in ("plus","+") else -1)) if pm else None
   if price is not None and abs(price)<100:price=None
   um=re.search(r"\bfor\s+(\d+(?:\.\d+)?)\s+units?\b",suffix,re.I)
   units=float(um[1]) if um else None
   found.append({**pt_data,"quotedPrice":price,"reportedUnits":units,"seconds":max(0,int(stamp)),"quotation":original[:240],"context":context})
   continue
  if BLOCK.search(raw):continue
  # An explicit signed line or direction is mandatory; don't infer puck line sign.
  candidates=[]
  for market,pat in [
   ("team total",rf"^({TEAM})\s+team total\s+(over|under)\s+({NUM}){TAIL}"),

   ("first-half moneyline",rf"^({TEAM})\s+first[- ]half\s+money\s*line{TAIL}"),
   ("moneyline",rf"^({TEAM})\s+(?:on\s+the\s+)?money\s*line{TAIL}"),
   ("puck line",rf"^({TEAM})\s+(?:on\s+the\s+)?puck line\s+({SIGN})\s*({NUM}){TAIL}"),
   ("run line",rf"^({TEAM})\s+(?:on\s+the\s+)?run line\s+({SIGN})\s*({NUM}){TAIL}"),
   ("spreads",rf"^({SIGN})\s*({NUM})\s+(?:points?\s+)?with\s+({TEAM}){TAIL}"),
   ("spreads",rf"^({TEAM})\s+(?:at\s+)?({SIGN})\s*({NUM}){TAIL}"),
   ("totals",rf"^({TEAM})\s*(?:,| versus | vs\.? | at | and | against )\s*({TEAM})\s*,?\s+(over|under)\s+({NUM}){TAIL}")]:
   m=re.search(pat,body,re.I)
   if not m:continue
   v=m.groups();alias=v[0].strip();direction=None;opponent=None;line=None
   if market=="totals":opponent=v[1].strip();direction=v[2].lower();line=float(v[3])
   elif market=="team total":direction=v[1].lower();line=float(v[2])
   elif market not in ("moneyline","first-half moneyline"):
    sign,n=v[1:3]
    if re.fullmatch(SIGN,v[0],re.I):sign,n,alias=v;alias=alias.strip()
    line=float(n)*(1 if sign.lower() in ("plus","+") else -1)
    if not 0<abs(line)<=45:continue
    if market in ("puck line","run line") and abs(line)!=1.5:continue
   if line is not None and (not 0<abs(line)<=400 or abs(line*2-round(line*2))>1e-9):continue
   alias=re.sub(r"^the\s+","",alias,flags=re.I).strip()
   alias=re.sub(r"^(?:points for|we're going to|to|(?:the )?(?:polymarket )?pick of the day is)\s+","",alias,flags=re.I).strip()
   alias=re.sub(r"\s+(?:to come here|here|a)$","",alias,flags=re.I).strip()
   if norm(alias) in {"them","it","him","her","us","points","thepoints"}:continue
   suffix=body[m.end():]
   pm=re.match(r"\s*(?:points?\s*)?(?:at\s+)?\(?\s*(minus|plus|[+-])\s*(\d{3,4})\b",suffix,re.I)
   price=(int(pm[2])*(1 if pm[1].lower() in ("plus","+") else -1)) if pm else None
   if price is not None and abs(price)<100:price=None
   um=re.search(r"\bfor\s+(\d+(?:\.\d+)?)\s+units?\b",suffix,re.I)
   units=float(um[1]) if um else None
   candidates.append({"alias":alias,"opponentAlias":opponent,"market":market,"direction":direction,"line":line,"quotedPrice":price,"reportedUnits":units,"seconds":max(0,int(stamp)),"quotation":original[:240],"context":context})
   # Only an explicit conjoined full-game total is a second selection.
   if market=="spreads":
    second=re.match(r"\s+and the (over|under)\s+("+NUM+r")"+TAIL,suffix,re.I)
    if second:
     total=float(second[2])
     if 0<total<=400 and abs(total*2-round(total*2))<1e-9:
      candidates.append(dict(candidates[-1],market="totals",direction=second[1].lower(),line=total,quotedPrice=None,reportedUnits=None))
   break
  # Multiple independent bets in one card are not assumed to be separate official plays.
  found.extend(candidates)
 # All admitted sources receive the same extraction passes. Each pass
 # still requires its own actual spoken evidence and market context.
 if registered_episode(episode) and not retrospective(episode):
  found.extend(priced_card_declarations(episode,rows))
  found.extend(closing_declarations(episode,rows))
  found.extend(same_game_teaser_declarations(episode,rows))
  found.extend(final_recap_declarations(episode,rows))
  found.extend(weekend_card_declarations(episode))
  found.extend(contest_card_declarations(episode))
  found.extend(boomer_declarations(episode))
  found.extend(conversational_declarations(episode,rows))
  found.extend(named_pick_declarations(episode,rows))
  found.extend(registered_podcast_declarations(episode,rows))
  if single_matchup(episode):
   for idx,(stamp,raw) in enumerate(rows):
    c=matchup_declaration(episode,stamp,raw)
    if c and not conditional_follow_up(rows,idx) and not (idx and RECAP_FRAME.search(rows[idx-1][1])):
     found=[other for other in found if not (other.get("quotation")==raw and other.get("market")==c["market"] and other.get("line")==c["line"])]
     found.append(c)
 for c in special_market_declarations(episode,rows):
  if not any(candidate_key(c)==candidate_key(x) and c["seconds"]==x["seconds"] for x in found):found.append(c)
 found.extend(announced_list_declarations(episode))
 unique={}
 for c in found:
  k=(candidate_key(c),c["seconds"],c.get("quotation"),c.get("recapSpeaker"),c.get("opponentAlias"))
  if k not in unique:unique[k]=c
  else:
   # Keep the strongest matching context and evidence flags without
   # replacing a directly quoted price or unit with an absent one.
   first=unique[k]
   for key,val in c.items():
    if val is not None and (first.get(key) is None or key.endswith("Evidence")):first[key]=val
 return list(unique.values())
# A named official pick can be phrased as "A and B over X for our pick of the day".
# Require the literal named matchup, direction, number and explicit forward-looking cue.
NAMED_PICK=re.compile(r"^(?:the\s+)?(?P<body>.+?)\s+(?:here\s+)?for\s+(?:our|my|the)\s+(?:[a-z]+\s+)?(?:official\s+)?(?:pick|play|bet) of the day[.!]?$",re.I)
def named_pick_declarations(episode,rows):
 if re.search(r"\b(?:recap|reactions?)\b",episode.get("title",""),re.I):return []
 out=[]
 for i,(stamp,original) in enumerate(rows):
  raw=original.strip().replace("’","'")
  m=NAMED_PICK.fullmatch(raw)
  if not m or BLOCK.search(raw) or RECOMMENDATION_BLOCK.search(raw):continue
  if i and RECAP_FRAME.search(rows[i-1][1].strip()):continue
  if conditional_follow_up(rows,i):continue
  context=" ".join(x[1] for x in rows[max(0,i-3):i+2])[:1500]
  for c in declarations({"complete":True,"segments":[{"start":stamp,"text":"Give me "+m["body"]+"."}]}):
   if c["market"]!="totals" or not c.get("opponentAlias"):continue
   c.update(quotation=original[:240],context=context,cardEvidence=True)
   # Only use an unambiguous league explicitly stated in nearby speech.
   leagues=title_sports(context)
   if len(leagues)==1:c["explicitSport"]=next(iter(leagues))
   out.append(c)
 return out

# New shows use natural spoken wager declarations, not just the legacy
# Daily Juice closing-card syntax. Keep exact original line and quotation.
# Do not turn generic opinions, projections, conditional bets or recaps into picks.
REGISTERED_WAGER=re.compile(r"^(?:(?:well|so|but|and|again|regardless|look|okay|now)[, ]+)*(?:i (?:bet|played|took|laid)|i(?:'m| am) (?:on|going to (?:take|play|lay|bet))|i(?:'ll| will) (?:take|play|lay|bet)|(?:my|our) (?:main|official|best) (?:play|bet|pick) is)\s+(?:the\s+)?",re.I)
def single_matchup(ep):
 """One named fixture, explicit league and publication date. Titles supply context only."""
 title=ep.get("title","")
 sports=title_sports(title)
 if len(sports)!=1 or len(re.findall(r"\bvs\.?\s+",title,re.I))!=1:return
 hit=re.fullmatch(r"(.{2,52}?)\s+vs\.?\s+(.{2,52}?)\s+(?=(?:\d{1,2}/|NFL\b|NBA\b|NHL\b|NCAAB\b|NCAAF\b|MLB\b|College Football|College Basketball)).+",title,re.I)
 if not hit:return
 pairs=[s.strip() for s in hit.groups()]
 if any(re.search(r"[|,:/&]|\band\b",s,re.I) for s in pairs):return
 dates=re.findall(r"\b\d{1,2}/\d{1,2}/(?:\d{4}|\d{2})\b",title)
 if len(dates)!=1:return
 try:day=dt.datetime.strptime(dates[0],"%m/%d/%Y" if len(dates[0].split("/")[-1])==4 else "%m/%d/%y").date()
 except ValueError:return
 if day.isoformat()!=ep.get("date"):return
 return pairs,next(iter(sports)),day

def matchup_declaration(ep,stamp,raw):
 fixture=single_matchup(ep)
 if not fixture:return
 pair,sport,day=fixture
 q=raw.strip().replace("’","'")
 if BLOCK.search(q) or RECOMMENDATION_BLOCK.search(q):return
 cue=re.match(r"^(?:(?:so|and|but)\s+)?(?:give me|i(?:'m| am) (?:going to take|taking|playing)|i(?:'ll| will) (?:take|play))\s+(?:the )?",q,re.I)
 if not cue:return
 body=q[cue.end():].strip().rstrip(".!")
 winner=re.fullmatch(r"(.+?)(?: here| in this one| tonight)* (?:to win(?: outright)?|(?:on the )?money ?line)(?: (?:against|over) (.+))?",body,re.I)
 total=re.fullmatch(r"(over|under) (\d{1,3}(?:\.5)?)(?: here| in this one| tonight)*",body,re.I)
 named=re.fullmatch(r"(over|under)(?: here| in this one)* with (?:the )?(.+?) and (?:the )?(.+)",body,re.I)
 if named:
  return dict(alias=pair[0],opponentAlias=pair[1],market="totals",line=None,direction=named[1].lower(),
              spokenPair=[named[2],named[3]],explicitSport=sport,seconds=int(stamp),quotation=raw,
              context=ep["title"]+" "+raw,quotedPrice=None,reportedUnits=None,fixtureDay=day.isoformat())
 if winner:
  if norm(winner[1]) not in [norm(n) for n in pair]:return
  if norm(winner[1])!=norm(pair[0]):pair.reverse()
  if winner[2] and norm(winner[2])!=norm(pair[1]):return
 elif not total:
  spread=re.fullmatch(r"(.+?) ([+-]\d{1,2}(?:\.5)?)",body)
  if not spread or abs(float(spread[2]))>45 or norm(spread[1]) not in [norm(n) for n in pair]:return
  if norm(spread[1])!=norm(pair[0]):pair.reverse()
  return dict(alias=pair[0],opponentAlias=pair[1],market="spreads",line=float(spread[2]),direction=None,
              explicitSport=sport,seconds=int(stamp),quotation=raw,context=ep["title"]+" "+raw,
              quotedPrice=None,reportedUnits=None,fixtureDay=day.isoformat())
 return dict(alias=pair[0],opponentAlias=pair[1],market="moneyline" if winner else "totals",
             line=float(total[2]) if total else None,direction=total[1].lower() if total else None,
             explicitSport=sport,seconds=int(stamp),quotation=raw,context=ep["title"]+" "+raw,
             quotedPrice=None,reportedUnits=None,fixtureDay=day.isoformat())

def opening_total(events,sport,event,candidate,summary_cache=None,deadline=None):
 # Confirm both spoken teams against the titled event. Never use a live or closing price.
 values=set()
 for league,game,_ in events:
  if league!=sport or str(game.get("id"))!=event:continue
  for comp in game.get("competitions",[]):
   aliases=[team_aliases(x["team"]) for x in comp["competitors"]]
   for names in aliases:
    if "detroitmercytitans" in names:names.add("detroit")
   a,b=map(norm,candidate["spokenPair"])
   if len(aliases)!=2 or a==b or not any(a in aliases[i] and b in aliases[1-i] for i in (0,1)):continue
   odds_rows=comp.get("odds") or []
   if not any((((o.get("total") or {}).get(candidate["direction"]) or {}).get("open") or {}).get("line") is not None for o in odds_rows) and summary_cache is not None and deadline is not None and deadline-time.monotonic()>8:
    key=(sport,event)
    if key not in summary_cache:
     try:
      url="https://site.api.espn.com/apis/site/v2/sports/"+LEAGUES[sport]+"/summary?"+urllib.parse.urlencode({"event":event})
      with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"}),timeout=8) as response:
       summary=json.loads(response.read(12*1024*1024+1))
      summary_cache[key]=summary.get("pickcenter",[]) if str(summary.get("header",{}).get("id"))==event else []
     except (OSError,ValueError,KeyError,TypeError):summary_cache[key]=[]
    odds_rows=summary_cache[key]
   for odds in odds_rows:
    direction=candidate["direction"]
    raw=(((odds.get("total") or {}).get(direction) or {}).get("open") or {}).get("line")
    m=re.fullmatch(direction[0]+r"?(\d{1,3}(?:\.5)?)",str(raw),re.I)
    if m and 0<float(m[1])<=400:values.add(float(m[1]))
 return next(iter(values)) if len(values)==1 else None

def retained_matchups(inventory,queue,now):
 for key,ep in inventory.items():
  if not ep.get("processingComplete") or not registered_episode(ep) or not ep.get("date") or not review_window(ep["date"],now):continue
  review=queue.get(ep.get("guid"),{})
  if review.get("fixtureReview") or not review.get("transcriptVersion") or not review.get("evaluationComplete"):continue
  candidates=[]
  for u in review.get("unresolvedCandidates",[]):
   if u.get("reason")!="selection_target_not_identified" or not u.get("quotation") or u.get("seconds") is None:continue
   c=matchup_declaration(ep,u["seconds"],u["quotation"])
   if c:candidates.append(c)
  if candidates:yield key,ep,review,candidates

def registered_podcast_declarations(episode,rows):
 if retrospective(episode):return []
 title=episode.get("title","")
 out=[]
 for i,(stamp,original) in enumerate(rows):
  raw=original.strip().replace("’","'")
  cue=REGISTERED_WAGER.match(raw)
  suffix=re.fullmatch(r"(.+?)\s+is what I(?:'m| am) taking[.!]?",raw,re.I)
  if not (cue or suffix) or BLOCK.search(raw) or RECOMMENDATION_BLOCK.search(raw):continue
  if i>0 and RECAP_FRAME.search(rows[i-1][1]):continue
  if i+1<len(rows) and CONDITIONAL.search(rows[i+1][1].strip()):continue
  body=raw[cue.end():] if cue else suffix[1]
  if cue and re.search(r"\bi (?:bet|played|took|laid)\b",cue[0],re.I):
   body=re.split(r"\s+earlier this week\b",body,maxsplit=1,flags=re.I)[0]
  body=re.sub(r"\b(?:catching|getting)\s+(?=\d|[a-z])","plus ",body,flags=re.I)
  # Reuse the existing explicit market parser, with no synthetic price or line.
  for c in declarations({"complete":True,"segments":[{"start":stamp,"text":"Give me "+body}]}):
   c.update(quotation=original[:240],context=" ".join(x[1] for x in rows[max(0,i-4):i+2])[:1500],registeredWagerEvidence=True)
   out.append(c)
 return out

# Preserve a selection discussion even when the market parser cannot normalize it.
# Never infer a player, odds, line, game or personal wager from the wording.
DISCUSSION_CUE=re.compile(r"\b(?:give me|i(?:'m| am) (?:taking|playing|laying|betting|going with|going to (?:take|play|bet|lay)|leaning)|i(?:'ll| will| would) (?:take|play|bet|lay)|i (?:like|love|prefer|lean|predict|pick|bet|played|took)|we(?:'re| are) (?:taking|playing|going with|leaning)|we (?:like|love|lean|pick|predict)|(?:my|our) (?:best |official )?(?:pick|play|bet|lean|prediction) (?:is|would be)|(?:lean|pick) (?:is|towards?|on)|(?:(?:he|she|(?-i:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}))\s+(?:backs|takes|likes|lays|plays|picks|leans on|is taking|is playing)))\s+[^.!?]{2,}",re.I)
RAW_MARKET=re.compile(r"\b(?:over|under|money\s*line|spread|points?|touchdowns?|yards?|rebounds?|assists?|goals?|puck line|run line|parlay|teaser|prop|cover|win|beat|favorite|underdog)\b|[+-]\s*\d",re.I)
# Attach source-supported details to the raw record, never require them to publish.
NFL_DISCUSSION_TEAMS="Cardinals Falcons Ravens Bills Panthers Bears Bengals Browns Cowboys Broncos Lions Packers Texans Colts Jaguars Chiefs Raiders Chargers Rams Dolphins Vikings Patriots Saints Giants Jets Eagles Steelers 49ers Seahawks Buccaneers Titans Commanders".split()
def discussion_details(quote,previous,aliases):
 # Prefer the named selection immediately after the cue, not its opponent.
 cue=DISCUSSION_CUE.search(quote.replace("’","'"))
 if not cue:return {}
 body=quote.replace("’","'")[cue.start():]
 body=re.sub(r"^(?:give me|i(?:'m| am) (?:taking|playing|laying|betting|going with|leaning)|i(?:'ll| will| would) (?:take|play|bet|lay)|i (?:like|love|prefer|lean|predict|pick|bet|played|took)|we(?:'re| are) (?:taking|playing|going with|leaning)|we (?:like|love|lean|pick|predict))\s+(?:the\s+)?","",body,flags=re.I)
 body=re.sub(r"^(?:(?:he|she|[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\s+(?:backs|takes|likes|lays|plays|picks|leans on|is taking|is playing)|(?:my|our) (?:best |official )?(?:pick|play|bet|lean|prediction) (?:is|would be))\s+(?:the\s+)?","",body)
 names=sorted(aliases,key=len,reverse=True)
 direct=next((name for name in names if re.match(r"^"+re.escape(name)+r"\b",body,re.I)),None)
 # A capitalized team immediately after a cue is also useful verbatim.
 if not direct:
  m=re.match(r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})(?=\s|[,.!?]|$)",body)
  if m and m[1].split()[0] not in {"I","The","We","It","That","This","They","He","She","My","Our","Over","Under","First","Second"}:direct=m[1]
 frame=spoken(previous)
 # Resolve pronouns/points only when the preceding sentence explicitly names a
 # single side and its spread. Never copy a line from an unrelated matchup.
 sides=[]
 for name in names:
  m=re.search(r"\b"+re.escape(name)+rf"\b\s+(?:(?:are|is|were|was)\s+)?(getting|catching|receiving|plus|laying|minus|[+-])\s*({NUM})",frame,re.I)
  if m:sides.append((name,m[1],float(m[2])))
 reference=bool(re.match(r"^(?:them|it|the points|points|the number)\b",body,re.I))
 if not direct and reference and len(sides)==1:direct=sides[0][0]
 details={"alias":direct,"market":"side"} if direct else {}
 own=spoken(body)
 if direct and re.match(r"^"+re.escape(direct)+r"\s+(?:(?:here|too|out\s*right|i'll write)\s+)?(?:on the )?money\s*line\b",own,re.I):details.update(market="moneyline")
 if reference and re.match(r"^them\s+(?:out\s*right\s+)?(?:on the )?money\s*line\b",own,re.I):
  # A prior explicitly chosen side may support a pronoun; a matchup alone cannot.
  chosen=[n for n in names if re.search(r"\b(?:i (?:like|love|prefer)|give me|i(?:'m| am) taking)\s+(?:the\s+)?"+re.escape(n)+r"\b",previous,re.I)]
  if len(chosen)==1:details.update(alias=chosen[0],market="moneyline",line=None)
  elif direct and len(sides)==1:details.update(alias=direct,market="moneyline",line=None)
 if direct:
  prop=re.match(rf"^{re.escape(direct)}\s*,?\s+(over|under)\s+({NUM})\s+((?:(?:passing|rushing|receiving|reception|longest rush|total)\s+)?(?:yards|points|rebounds|assists|receptions|goals|shots|strikeouts|touchdowns))\b",own,re.I)
  td=re.match(rf"^{re.escape(direct)}\s+(anytime touchdown|first touchdown|interception)\b",own,re.I)
  if prop:details.update(market="player prop",player=direct,direction=prop[1].lower(),line=float(prop[2]),propMetric=prop[3].lower())
  elif td:details.update(market="player prop",player=direct,propMetric=td[1].lower())
  price=re.search(r"\bat\s+(plus|minus|[+-])\s*(\d{3,4})\b",own,re.I)
  if price and int(price[2])>=100:details["quotedPrice"]=int(price[2])*(-1 if price[1].lower() in ("minus","-") else 1)
 if direct and re.match(r"^"+re.escape(direct)+r"\s+(?:and |with )?(?:the )?points\b",own,re.I):details.update(market="spreads")
 if direct and re.match(r"^"+re.escape(direct)+r"\s+trading\b",own,re.I):details.update(market="prediction market")
 m=re.search(rf"(?<!\w)(getting|catching|receiving|plus|laying|minus|[+-])\s*({NUM})",own,re.I)
 if direct and m and re.match(r"^"+re.escape(direct)+r"\s*(?:(?:are|is|at)\s+)?(?:getting|catching|receiving|plus|laying|minus|[+-])",own,re.I) and not re.match(r"\s*%",own[m.end():]):
  details.update(market="spreads",line=float(m[2])*(-1 if m[1].lower() in ("laying","minus","-") else 1))
 elif direct and reference and len(sides)==1 and details.get("market")!="moneyline":
  _,sign,line=sides[0]
  amount=re.search(rf"\bat\s+({NUM})",own,re.I)
  if amount:line=float(amount[1])
  if (re.match(r"^(?:the )?points\b",body,re.I) and sign.lower() not in ("laying","minus","-")) or amount:
   details.update(market="spreads",line=line*(-1 if sign.lower() in ("laying","minus","-") else 1))
 total=re.match(rf"^(?:the )?(over|under)(?:\s+({NUM}))?(?:\s+(?:on|in|for)\s+)?\s*(?:the )?(first half|second half|first quarter|second quarter|third quarter|fourth quarter|first period|second period|third period)?(?:\s+(?:of|for|in)\s+)?",own,re.I)
 if total:
  # The matchup must be stated, not inferred from the current date or odds feed.
  rest=own[total.end():]
  pair=re.search(r"([A-Z][A-Za-z0-9 .'-]*?)\s+(?:vs\.?|versus|against|at)\s+([A-Z][A-Za-z0-9 .'-]*?)(?=[,.!?]|$)",rest) or re.search(r"([A-Z][A-Za-z0-9 .'-]*?)\s+(?:vs\.?|versus|against|at)\s+([A-Z][A-Za-z0-9 .'-]*?)(?=[,.!?]|$)",previous)
  if pair:
   a,b=(v.strip() for v in pair.groups())
   details=dict(alias=a,opponentAlias=b,market=(total[3]+" total") if total[3] else "totals",direction=total[1].lower(),line=float(total[2]) if total[2] else None)
 return details

def reported_label(c):
 # Card titles are derived only from selection fields; quotation is evidence.
 side=c.get("alias");opp=c.get("opponentAlias");market=c.get("market");line=c.get("line");direction=c.get("direction")
 if not side:return None
 if market in ("spreads","spread","puck line","run line"):
  return f"{side} {line:+g}" if line is not None else f"{side} — spread"
 if market=="moneyline":return f"{side} moneyline"
 if market=="first-half moneyline":return f"{side} first-half moneyline"
 if market=="player prop" and c.get("propMetric"):
  return " ".join(str(v) for v in (side,direction.title() if direction else None,f"{line:g}" if line is not None else None,c["propMetric"]) if v is not None)
 if market=="same-game teaser" and line is not None and c.get("teaserTotal") is not None:return f"{side} {line:+g} & {direction.title()} {c['teaserTotal']:g} (same-game teaser)"
 if direction in ("over","under"):
  target=f"{side} vs {opp}" if opp else side
  period=f" {market}" if market not in ("totals","total") else ""
  return f"{target}{period} {direction.title()}"+(f" {line:g}" if line is not None else "")
 if market in ("side","pick discussion",None):return f"{side} — side"
 return f"{side} — {market}"+(f" {line:g}" if line is not None else "")

def context_pass(ep,structured):
 # Recover split or embedded explicit declarations. Never manufacture a number from the title.
 if ep.get("model")=="publisher recap":return []
 rows=list(sentences(ep.get("segments",[])));out=[]
 for i,(stamp,raw) in enumerate(rows):
  if BLOCK.search(raw) or RECOMMENDATION_BLOCK.search(raw) or conditional_follow_up(rows,i):continue
  cue=re.search(r"\b(?:give me|my (?:official )?(?:play|pick|bet) is|i(?:'m| am) (?:taking|playing)|we(?:'re| are) (?:taking|playing))\s+",raw,re.I)
  if not cue or re.search(r"\b(?:yesterday|last week|last night|he said|she said|never|not)\b",raw[:cue.start()],re.I):continue
  body=raw[cue.start():]
  if i+1<len(rows) and 0<=rows[i+1][0]-stamp<=12 and re.match(r"^(?:plus|minus|money ?line|over|under|[+-]\d)",rows[i+1][1],re.I):
   body=body.rstrip(".!?")+" "+rows[i+1][1]
  if body==raw:continue
  for c in declarations({"complete":True,"segments":[{"start":stamp,"text":body}]}):
   if not any(candidate_key(c)==candidate_key(x) and c["seconds"]==x["seconds"] for x in structured+out):
    out.append(dict(c,context=" ".join(t for _,t in rows[max(0,i-2):i+3])[:1500]))
 return out

def explicit_side(c):
 q=c.get("quotation","").replace("’","'")
 return bool(c.get("alias") and not re.search(r"\b(?:first touchdown|anytime touchdown|player prop)\b",c.get("context",""),re.I) and not BLOCK.search(q) and not RECOMMENDATION_BLOCK.search(q) and
  re.search(r"\b(?:give me|i(?:'ll| will) take|i(?:'m| am) (?:taking|playing|on)|we(?:'re| are) (?:taking|playing|going with)|(?:my|our) (?:official |best )?(?:pick|play|bet) is)\s+(?:the )?"+re.escape(c["alias"])+r"(?=\s*(?:[.!?,;]|$|here\b|tonight\b|today\b|against\b|to win\b))",q,re.I))

def discussion_declarations(ep,structured):
 out=[]
 rows=recap_rows(ep,list(sentences(ep.get("segments",[]))))
 aliases=set(NFL_DISCUSSION_TEAMS)|{c["alias"] for c in structured if c.get("alias")}
 for i,(stamp,raw) in enumerate(rows):
  quote=raw.strip()
  if not DISCUSSION_CUE.search(quote.replace("’","'")):continue
  previous=rows[i-1][1] if i and 0<=stamp-rows[i-1][0]<=45 else ""
  if i>=2 and 0<=stamp-rows[i-2][0]<=45 and re.search(r"\b(?:taking the points|bet them|taking them)\b",previous,re.I):previous=rows[i-2][1]
  details=discussion_details(quote,previous,aliases)
  if not (details or RAW_MARKET.search(quote) or CUE.match(quote) or CONVERSATIONAL_CUE.match(quote) or REGISTERED_WAGER.match(quote) or re.search(r"\b(?:i|we) (?:bet|played|took|pick|predict)\b",quote,re.I)):continue
  if any(norm(c.get("quotation","")) in norm(quote) or norm(quote) in norm(c.get("quotation","")) for c in structured if c.get("quotation")):continue
  candidate=dict(alias=None,opponentAlias=None,market="pick discussion",direction=None,line=None,quotedPrice=None,reportedUnits=None,seconds=max(0,int(stamp)),quotation=quote[:240],context=(previous+" "+quote).strip()[:1500],rawDiscussion=True)
  candidate.update(details)
  if candidate.get("market")=="side" and explicit_side(candidate) and not conditional_follow_up(rows,i):candidate.pop("rawDiscussion",None)
  if candidate.get("market") in ("moneyline","spreads","totals","team total") and (candidate["market"]=="moneyline" or candidate.get("line") is not None) and not BLOCK.search(quote) and not RECOMMENDATION_BLOCK.search(quote):
   candidate.pop("rawDiscussion",None)
  # First-name attribution is accepted only if it uniquely matches a registered publisher host.
  if ep.get("model")=="publisher recap":
   hosts=ep.get("registeredHosts",[])
   matching=[h for h in hosts if re.match(r"^"+re.escape(h)+r"\b",quote,re.I) or re.match(r"^"+re.escape(h.split()[0])+r"\b",quote,re.I)]
   if len(matching)==1:candidate["recapSpeaker"]=matching[0]
  out.append(candidate)
 return out

def reported_call(ep,c,transcript_id,version):
 quote=c.get("quotation","").strip()
 minute,second=divmod(c["seconds"],60)
 speaker=c.get("recapSpeaker") or verified_podcast_speaker(ep,c["seconds"]) or ep.get("personality")
 market=c.get("market") or "side"
 label=reported_label(c)
 # Raw discussion and unmatched structured declarations remain openly labeled.
 identity_market,identity_line,identity_direction=("formatted:"+market+":"+norm(c.get("alias")),c.get("line"),c.get("direction")) if c.get("rawDiscussion") else (market,c.get("line"),c.get("direction"))
 key=hashlib.sha256(f"{ep['source']}|{ep['guid']}|{speaker or ''}|{identity_market}|{norm(quote)}|{identity_line}|{identity_direction}".encode()).hexdigest()[:20]
 return {"id":"REP-"+key,"source":ep["source"],"episodeGuid":ep["guid"],"date":ep["date"],"selection":label,"sport":c.get("explicitSport"),"market":market,"team":None if c.get("player") else c.get("alias"),"player":c.get("player"),"opponent":c.get("opponentAlias"),"direction":c.get("direction"),"line":c.get("line"),"quotedPrice":c.get("quotedPrice"),"reportedUnits":c.get("reportedUnits"),"handicapper":speaker,"gameDate":None,"startTime":None,"eventId":None,"scheduleUrl":None,"sourceUrl":ep["sourceUrl"],"timestamp":None if ep.get("model")=="publisher recap" else f"{minute:02}:{second:02}","transcriptId":transcript_id,"transcriptVersion":version,"supportingQuotation":" ".join(quote.split()[:20]),"evidenceStatus":"Reported selection; event or details unverified","provenance":"Source selection formatted; original quotation preserved","type":"Reported podcast selection"}

def announced_count(title):
 m=re.search(r"\btop\s+(\d+)\s+(?:sports\s+)?(?:betting\s+)?(?:bets|picks|plays)\b",title,re.I)
 return int(m[1]) if m and not re.search(r"\b(?:recap|reactions?)\b",title,re.I) else None

def deferred_publication(episode):
 # Report a source's explicit deferral; never treat it as a verified selection.
 for _,sentence in sentences(episode.get("segments",[])):
  if re.search(r"\b(?:bets?|picks?|plays?|props)\b",sentence,re.I) and re.search(r"\b(?:will (?:be|give)|going to|later|day of play)\b",sentence,re.I) and re.search(r"\b(?:discord|channel|newsletter)\b",sentence,re.I):return True
 return False

RECOVERY_VERSION=22
CONTEXT_REVISION=1
MAX_RETRIES=4
def queue_write(path,queue):
 path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_suffix(".tmp")
 temp.write_text(json.dumps(queue,indent=2)+"\n",encoding="utf-8")
 temp.replace(path)

def retryable(item):
 return bool(
  item.get("scheduleErrors")
  or item.get("unresolvedCandidates")
  or item.get("conflictingCandidates")
  or item.get("unresolved")
 )

def needs_review(prior,version,existing_ids,now,registered_podcast=False):
 if registered_podcast and prior.get("registeredPodcastRevision")!=2:return True
 if prior.get("candidateVersion")!=RECOVERY_VERSION or prior.get("transcriptVersion")!=version:return True
 if not prior.get("evaluationComplete") or not set(prior.get("autoVerifiedIds",[]))<=existing_ids:return True
 if prior.get("unresolvedCandidates") and prior.get("contextRevision")!=CONTEXT_REVISION:return True
 if prior.get("attributionRevision")!=1 and any(c.get("reason")=="speaker_attribution_unverified" for c in prior.get("unresolvedCandidates",[])):return True
 due=prior.get("retryAfter")
 if retryable(prior) and due and iso(due)<=now:return True
 reassessment=prior.get("blockedReassessmentAfter")
 return bool(retryable(prior) and prior.get("recoveryStatus")=="blocked_retry_exhausted" and int(prior.get("blockedReassessmentCount",0))<1 and reassessment and iso(reassessment)<=now)

def reconcile(old,ep,call=None):
 # Exact source and publication day, and either exact transcript identity or
 # exact publisher URL. Never reassign a selection already linked elsewhere.
 if old.get("episodeGuid") or old.get("source")!=ep["source"] or old.get("date")!=ep["date"]:return False
 def identity(url):
  x=urllib.parse.urlsplit(url or "")
  return (x.netloc.lower(),x.path.rstrip("/").lower()) if x.netloc and x.path else None
 url=identity(old.get("sourceUrl"))
 if not (url and url==identity(ep.get("sourceUrl"))) and not (call and old.get("transcriptId") and old.get("transcriptId")==call.get("transcriptId") and old.get("transcriptVersion")==call.get("transcriptVersion")):return False
 if call and old.get("eventId") and str(old["eventId"])!=str(call.get("eventId")):return False
 old["episodeGuid"]=ep["guid"]
 return True

def url_slug(url):
 path=urllib.parse.unquote(urllib.parse.urlsplit(url or "").path).rstrip("/")
 parts=path.split("/")
 if parts and re.fullmatch(r"id\d+",parts[-1]):parts.pop()
 slug=parts[-1] if parts else ""
 slug=re.sub(r"-\d+$","",slug)
 return norm(re.sub(r"\bamp\b","",slug,flags=re.I))

def reconcile_reviewed(data,episodes,queue):
 # A matched published ID is necessary but not sufficient: additionally require
 # one unique episode with the same source, publication day and long episode slug.
 # The title match supports Apple episode URLs when the publisher uses a feed URL.
 by_id={p["id"]:p for p in data.get("history",[])+data.get("pendingPicks",[]) if p.get("id")}
 possible={}
 for _,ep in episodes:
  if not ep.get("guid") or not ep.get("date"):continue
  title=ep.get("title","")
  for slug in {url_slug(ep.get("sourceUrl")),norm(title.replace("&","")),norm(re.sub(r"\s*(?:&|and)\s+more\s*$","",title,flags=re.I))}:
   if len(slug)>=20:possible.setdefault((ep.get("source"),ep["date"],slug),set()).add(ep["guid"])
 count=0
 for guid,review in queue.items():
  if review.get("candidateVersion")!=RECOVERY_VERSION or not review.get("evaluationComplete"):continue
  for c in review.get("candidateDispositions",[]):
   if c.get("disposition")!="already_published" or len(c.get("selectionIds",[]))!=1:continue
   old=by_id.get(c["selectionIds"][0])
   if not old or old.get("episodeGuid") or old.get("source")!=review.get("source") or old.get("date")!=review.get("date"):continue
   slug=url_slug(old.get("sourceUrl"))
   if possible.get((old["source"],old["date"],slug))!={guid}:continue
   old["episodeGuid"]=guid
   review.setdefault("reconciledIds",[]).append(old["id"])
   count+=1
  review["linkedSelectionCount"]=linked_count(data,guid)
 return count

def classify_lead_windows(episodes,queue):
 # Review references are broad transcript windows, not unique selections.
 # Record the evidence boundary for every window, even where no supported
 # declaration can be resolved. This never promotes a lead into a wager.
 for _,ep in episodes:
  review=queue.get(ep.get("guid"),{})
  if review.get("candidateVersion")!=RECOVERY_VERSION or not review.get("evaluationComplete"):continue
  segments=ep.get("segments",[])
  for lead in review.get("reviewLeads",[]):
   lo=lead.get("startSeconds");hi=lead.get("endSeconds")
   if lo is None:lo=0
   if hi is None:
    j=lead.get("endIndex",0)
    hi=segments[j].get("start",lo) if 0<=j<len(segments) else lo
   candidates=[c for c in review.get("candidateDispositions",[]) if lo<=c.get("seconds",-1)<=hi]
   if candidates:
    lead["disposition"]="parsed_declaration_window"
    lead["candidateIndexes"]=[c["candidateIndex"] for c in candidates]
    lead["reason"]="See candidate-specific verification dispositions; one window may include analysis or repeated calls."
   else:
    lead["disposition"]="unresolved_no_supported_explicit_declaration"
    lead["reason"]="Cue window has no independently resolved explicit full-game market declaration from the supported parser; retained for evidence review, not a confirmed omission."

def linked_count(data,guid):
 return len({p["id"] for p in data.get("history",[])+data.get("pendingPicks",[]) if p.get("episodeGuid")==guid and p.get("id")})

def retry_review(item,prior,now,reason):
 attempts=(int(prior.get("reviewAttempts",0)) if prior.get("candidateVersion")==RECOVERY_VERSION and prior.get("transcriptVersion")==item.get("transcriptVersion") else 0)+1
 item.update(reviewAttempts=attempts,lastReviewAttempt=now.isoformat(),retryReason=reason)
 fresh=item.get("date","")>=(now.astimezone(ET).date()-dt.timedelta(days=1)).isoformat()
 minutes=0
 if retryable(item) and attempts<MAX_RETRIES:
  item["retryAfter"]=(now+dt.timedelta(minutes=minutes)).isoformat()
  item["recoveryStatus"]="temporarily_blocked"
 elif retryable(item):
  item["recoveryStatus"]="blocked_retry_exhausted"
  item.pop("retryAfter",None)
  count=int(item.get("blockedReassessmentCount",prior.get("blockedReassessmentCount",0)))
  item["blockedReassessmentCount"]=count
  if count<1:item["blockedReassessmentAfter"]=(now).isoformat()
  else:item.pop("blockedReassessmentAfter",None)
 else:
  item["recoveryStatus"]="classified"


# Explicit current-day closing card; do not treat analysis, ads, or historical recaps as cards.
REPEATED_CARD_FRAME=re.compile(r"\bonce again[, ]+we(?:\'re| are) (?:going and playing|playing|taking)\b",re.I)
CARD_FRAME=re.compile(r"\b(?:once again[, ]+we(?:\'re| are) (?:going and playing|playing|taking)|our plays(?: for (?:us|today|tonight))?|plays for (?:us|today|tonight)(?: coming up here)?(?: today|tonight)?|our picks for (?:today|tonight))\b",re.I)
CARD_END=re.compile(r"\b(?:my name is|you guys can follow|every morning|sign up|promo code|i will talk|i'll talk|you can follow|i like road dogs|we will talk|it is the daily juice)\b",re.I)
CARD_PREFIX=re.compile(r"^(?:(?:and|so|once again|on a (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)|today|for today|coming up here)[, :]+|(?:we(?:'re| are) (?:taking|going with|going|playing|dropping)|we (?:have|got)|we've got|i(?:'m| am) (?:taking|playing)|the)\s+)+",re.I)
# The publisher sometimes punctuates a single closing card as separate fragments.
# Recover explicit full-game lines from the original speech, not inferred bets.
WEEKEND_CARD_FRAME=re.compile(r"\b(?:plays for today|(?:the|our) plays for today|so (?:once again[, ]+)?we(?:'re| are) (?:playing|going)(?: today)?|our (?:three|four|five|\d+) college football (?:games|plays|bets) are|for our polymarket pick of the day today)\b",re.I)
WEEKEND_CARD_STOP=re.compile(r"\b(?:i will talk|i'll talk|we will talk|my name is|you guys can follow|that takes us|a reminder that|a reminder|sign up|promo code|for our discord)\b",re.I)
CARD_SKIP=re.compile(r"\b(?:hedge|futures?|last season|last week|not a play|sorry|rather|correction|i guess|if|maybe|would|could|first half|second half|quarter|teas(?:er|ing|e)|parlay|alternate)\b",re.I)
WEEKEND_PREFIX=re.compile(r"^(?:(?:on a (?:Saturday|Sunday)|today|and|so|the|we(?:'re| are) (?:going with|going|playing|taking)|for today)[, ]+)+",re.I)
# A final contest card is a published prediction, not proof of a personal wager.
# Only use forward-looking final-bets episodes and explicit signed spreads.
CONTEST_FRAME=re.compile(r"\b(?:our final five|our picks are going to be)\b",re.I)
CONTEST_END=re.compile(r"\b(?:give me your biggest bets|that's our show|that is our show|we will be back|we'll be back|those are our final five|our instant reactions)\b",re.I)
CONTEST_PREFIX=re.compile(r"^(?:(?:and|then|the|again)[, ]+|(?:i think we(?:'re| are) doing|i guess we(?:'re| are) doing|we(?:'re| are) (?:on|doing|going to go with|going with)|we will go with)\s+)+",re.I)
def contest_card_declarations(ep):
 if not re.search(r"\bFINAL NFL\b.*\bBets\b",ep.get("title",""),re.I):return []
 segs=ep.get("segments",[])
 if not segs:return []
 pieces=[];offsets=[];n=0
 for seg in segs:
  raw=re.sub(r"^Speaker\s+\d+:\s*","",str(seg.get("text","")),flags=re.I).strip().replace("’","'")
  if not raw:continue
  offsets.append((n,float(seg.get("start",0))));pieces.append(raw);n+=len(raw)+1
 text=" ".join(pieces)
 def stamp(pos):return max(0,int(next((s for off,s in reversed(offsets) if off<=pos),0)))
 frames=[m for m in CONTEST_FRAME.finditer(text) if stamp(m.start())>=segs[-1].get("start",0)*.6]
 if not frames:return []
 # "Those are our final five" is an ending, not a new declaration.
 frames=[m for m in frames if not re.search(r"\bthose are\s*$",text[max(0,m.start()-18):m.start()],re.I)]
 if not frames:return []
 frame=frames[-1];start=frame.end();card=text[start:start+1100]
 stop=CONTEST_END.search(card)
 if stop:card=card[:stop.start()]
 # Corrections require explicit named opponents. In ambiguous correction cards,
 # independently stated complete matchups may still be recovered.
 corrected=bool(re.search(r"\b(?:sorry|rather|correction|scratch that|take that back)\b",card,re.I))
 result=[]
 for m in re.finditer(r".+?(?:[.!?](?=\s|$)|$)",card):
  original=m.group(0).strip(" ,.")
  if not original or BLOCK.search(original) or re.search(r"\b(?:sorry|rather|correction|scratch|teaser|contest lines|who am i missing)\b",original,re.I):continue
  clean=CONTEST_PREFIX.sub("",original).strip(" ,.")
  # Handle the introductory frame in the same sentence.
  clean=re.sub(r"^(?:it's going to be|here (?:are|is)|are going to be|going to be)\s+(?:the\s+)?","",clean,flags=re.I)
  # If the team name is interrupted by a comma, remove only that punctuation.
  clean=re.sub(r",\s*(?=(?:minus|plus|laying)\b)"," ",clean,flags=re.I)
  if corrected and not re.search(r"\b(?:against|versus|vs\.?)\s+",clean,re.I):continue
  parsed=declarations({"complete":True,"segments":[{"start":stamp(start+m.start()),"text":"Give me "+clean+"."}]})
  for c in parsed:
   if c["market"]!="spreads":continue
   c.update(quotation=original[:240],context=card[:1500],cardEvidence=True,contestCardEvidence=True,reportedUnits=None,quotedPrice=None)
   result.append(c)
 return result

def weekend_card_declarations(ep):
 # Explicitly framed forward-looking cards from any admitted source.
 if not re.search(r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b",ep.get("title",""),re.I):return []
 if not re.search(r"\b(?:bets?|picks?|predictions)\b",ep.get("title",""),re.I) or re.search(r"\b(?:reaction|recap)\b",ep.get("title",""),re.I):return []
 segs=ep.get("segments",[])
 if not segs:return []
 pieces=[];offsets=[];n=0
 for seg in segs:
  raw=re.sub(r"^Speaker\s+\d+:\s*","",str(seg.get("text","")),flags=re.I).strip().replace("’","'")
  if not raw:continue
  offsets.append((n,float(seg.get("start",0))))
  pieces.append(raw);n+=len(raw)+1
 text=" ".join(pieces)
 def stamp(pos):
  return max(0,int(next((s for start,s in reversed(offsets) if start<=pos),0)))
 end=segs[-1].get("start",0)
 frames=list(WEEKEND_CARD_FRAME.finditer(text))
 if not frames:return []
 # First complete, explicit late-episode recap; stop at ad/outro/next market discussion.
 frame=frames[-1];start=frame.end()
 card=text[start:start+1100]
 stop=WEEKEND_CARD_STOP.search(card)
 if stop:card=card[:stop.start()]
 # Teaser cards need distinct grading. Never accidentally count a teaser leg.
 if re.search(r"\bteas(?:er|ing|e)\b",card,re.I):return []
 if re.search(r"\b(?:sorry|correction|scratch that|take that back)\b",card,re.I):return []
 # Preserve the full original fragment and timestamp even when punctuation is repaired.
 frags=list(re.finditer(r"[^,;]+?(?:[.!?](?=\s|$)|(?=[,;])|$)",card))
 results=[]
 pair=rf"({TEAM})\s+(?:on the road (?:at|against)|at home (?:against|up against)|at|against|up against)\s+({TEAM})"
 signed=rf"(minus|plus|laying|catching|getting|[+-])\s*({NUM})"
 for i,m in enumerate(frags):
  raw=m.group(0).strip(" ,;")
  if not raw or CARD_SKIP.search(raw):continue
  fragment=WEEKEND_PREFIX.sub("",raw).strip(" .")
  # A repeated qualifier split by ASR punctuation is allowed only when the
  # preceding fragment is exactly a team/opponent pair and the next is a signed line.
  if re.fullmatch(pair,fragment,re.I) and i+1<len(frags):
   nxt=frags[i+1].group(0).strip(" ,;.")
   if not BLOCK.search(nxt) and not CARD_SKIP.search(nxt) and re.match(rf"^{signed}\b",spoken(nxt),re.I):
    raw=card[m.start():frags[i+1].end()].strip()
    fragment=fragment+" "+nxt
  clean=spoken(fragment)
  clean=re.sub(r"\b(?:catching|getting)\s+(?=\d)","plus ",clean,flags=re.I)
  clean=re.sub(r"\bis laying\s+(?=\d)","laying ",clean,flags=re.I)
  # Normalize hyphenated matchups like "Vegas-Anaheim over 6.5" -> "Vegas vs Anaheim over 6.5".
  clean=re.sub(r"^([A-Za-z][A-Za-z .']+)-([A-Za-z][A-Za-z .']+)\s+(over|under)\b",r"\1 vs \2 \3",clean,flags=re.I)
  # Period-specific totals (e.g., NHL first period under 1.5).
  pt=parse_period_total(clean)
  if pt:
   _,pt_data=pt
   results.append({**pt_data,"quotedPrice":None,"reportedUnits":None,"seconds":stamp(start+m.start()),"quotation":raw[:240],"context":card[:1500],"cardEvidence":True,"weekendCardEvidence":True})
   continue
  if BLOCK.search(raw):continue
  # An explicitly named matchup can precede its line, e.g. A at B laying 3.5.
  match_pair=re.match(rf"^{pair}\s+{signed}(?=\s*(?:$|[.!?]|points?\b|here\b|today\b|at\b|for\b|on\b))",clean,re.I)
  opponent=None
  if match_pair:
   team,opponent,sign,line=match_pair.groups()
   clean=f"{team} {sign} {line}"+clean[match_pair.end():]
  else:
   # Full-game direction-first totals must state both teams and the exact number.
   total=re.match(rf"^(?:with\s+)?(?:the\s+)?(over|under)\s+({NUM})\s+for\s+({TEAM})\s+(?:and|versus|vs\.?|against)\s+({TEAM})(?=\s*(?:$|[.!?]|at\b|for\b|here\b|today\b))",clean,re.I)
   if total:
    direction,line,team,opponent=total.groups()
    clean=f"{team} vs {opponent} {direction} {line}"+clean[total.end():]
  # Do not parse a team-total, partial game, or unsupported market as full-game.
  if not clean or BLOCK.search(clean):continue
  parsed=declarations({"complete":True,"segments":[{"start":stamp(start+m.start()),"text":"Give me "+clean.rstrip(".")+"."}]})
  for c in parsed:
   if c["market"] not in ("spreads","totals"):continue
   if opponent:c["opponentAlias"]=opponent.strip()
   c.update(quotation=raw[:240],context=card[:1500],cardEvidence=True,weekendCardEvidence=True)
   results.append(c)
 return results

FINAL_RECAP_FRAME=re.compile(r"\bonce again[, ]+(?:what\s+)?we(?:'re| are) playing(?:\s+for)?(?:\s+here)?\s+(?:today|tonight)\b",re.I)
FINAL_RECAP_BLOCK=re.compile(r"\b(?:if|unless|maybe|might|would|could|lean(?:ing)?|yesterday|last (?:week|night)|not (?:playing|betting|taking)|scratch that|parlay|teaser|hedge|alternate)\b",re.I)
def final_recap_declarations(episode,rows):
 # An explicit final current-day card is stronger evidence than isolated cues.
 # Parse each independent clause; keep period markets distinct and never infer a line.
 if not rows:return []
 frames=[(stamp,raw) for stamp,raw in rows if stamp>=rows[-1][0]*.65 and FINAL_RECAP_FRAME.search(raw)]
 if not frames:return []
 stamp,raw=frames[-1]
 tail=raw[FINAL_RECAP_FRAME.search(raw).end():].strip(" ,:")
 if FINAL_RECAP_BLOCK.search(tail):return []
 out=[]
 for clause in re.split(r",\s*(?:and\s+)?|;\s*",tail):
  clause=clause.strip(" .")
  body=spoken(clause)
  half=re.match(rf"^({TEAM})\s+first[- ]half\s+team total\s+(over|under)\s+({NUM}){TAIL}",body,re.I)
  if half:
   alias,direction,line=half.groups()
   if not 0<float(line)<=400 or float(line)*2!=round(float(line)*2):continue
   suffix=body[half.end():]
   price=re.match(r"\s*(?:at\s+)?(minus|plus|[+-])\s*(\d{3,4})\b",suffix,re.I)
   quoted=int(price[2])*(-1 if price[1].lower() in ("minus","-") else 1) if price else None
   parsed=[{"alias":alias,"opponentAlias":None,"market":"first-half team total","direction":direction.lower(),"line":float(line),"quotedPrice":quoted,"reportedUnits":None,"seconds":int(stamp),"quotation":clause,"context":raw}]
  else:
   # Remove a definite article from a named opponent, not from the evidence.
   body=re.sub(r"\b(and|against|versus|vs\.?|at)\s+the\s+",r"\1 ",body,flags=re.I)
   parsed=declarations({"complete":True,"segments":[{"start":stamp,"text":"Give me "+body+"."}]})
  for c in parsed:
   c.update(quotation=clause[:240],context=raw[:1500],cardEvidence=True)
   # Earlier explicit quotes can corroborate a missing price or units. Require
   # exact direction+line and a named team in a tight window, and no conflicting prices.
   corroborated=[]
   alias=c["alias"].split()[-1]
   for i,(t,sentence) in enumerate(rows):
    if t>=stamp:break
    w=" ".join(x[1] for x in rows[max(0,i-2):i+3])
    if not re.search(r"\b"+re.escape(alias)+r"\b",w,re.I):continue
    normalized=spoken(w)
    m=re.search(rf"\b{c.get('direction')}[. ]+{c['line']:g}\b(?P<between>[^.!?]{{0,100}}?)\s+at\s+(?P<sign>minus|plus|[+-])\s*(?P<price>\d{{3,4}})\b(?:\s+for\s+(?P<units>\d+(?:\.\d+)?)\s+units?)?",normalized,re.I)
    if m:
     val=int(m["price"])*(-1 if m["sign"].lower() in ("minus","-") else 1)
     if abs(val)>=100:corroborated.append((val,float(m["units"]) if m["units"] else None))
   if len({a for a,b in corroborated})==1 and c["quotedPrice"] is None:c["quotedPrice"]=corroborated[0][0]
   units={b for a,b in corroborated if a==c["quotedPrice"] and b is not None}
   if len(units)==1 and c["reportedUnits"] is None:c["reportedUnits"]=units.pop()
   out.append(c)
 return out

def closing_declarations(episode,rows):
 # A final card only supplies a candidate. The event must still match independently.
 if len(rows)<4:return []
 end=rows[-1][0]
 frames=[i for i,(stamp,raw) in enumerate(rows) if stamp>=end*.65 and CARD_FRAME.search(raw) and not BLOCK.search(raw)]
 if not frames:return []
 i=frames[-1];found=[]
 for j,(stamp,raw) in enumerate(rows[i:i+5],i):
  stop=CARD_END.search(raw)
  if stop:raw=raw[:stop.start()]
  if j==i:raw=raw[CARD_FRAME.search(raw).end():]
  if BLOCK.search(raw):continue
  for clause in re.split(r"[,;](?!\d)|\s+and (?=(?:the )?[A-Z][A-Za-z])",raw):
   fragment=CARD_PREFIX.sub("",clause.strip(" ,:.")).strip()
   if not fragment or len(fragment)>160:continue
   # Keep the original clause, not synthetic text, as evidence. Do not infer a
   # missing puck/run line or a player/period market from a score.
   fragment=re.sub(r"\b(?:catching|getting)\s+(?=\d|[a-z])","plus ",fragment,flags=re.I)
   parsed=declarations({"complete":True,"segments":[{"start":stamp,"text":"Give me "+fragment.rstrip(".")+". "}]})
   for c in parsed:
    c.update(quotation=clause.strip()[:240],context=" ".join(x[1] for x in rows[max(0,j-3):j+3])[:1500],cardEvidence=True)
    found.append(c)
  if stop:break
 return found
# Broad conversational cues are private review leads, never automatic selections.
# Include nearby context and keep all full transcripts accessible to reviewers.
REVIEW_CUE=re.compile(r"\b(?:give me|i like|i(?:'ll| will) (?:lay|take|play|bet|ride)|i(?:'m| am) (?:taking|playing|betting|laying|going with)|we(?:'re| are) (?:taking|playing|betting|laying|going with)|(?:my|our|the) (?:official |best )?(?:picks?|bets?|plays?|selections?|card)|pick of the day|plays for (?:us|today)|(?:over|under|plus|minus)\s+(?:\d|one\b|two\b|three\b|four\b|five\b|six\b|seven\b|eight\b|nine\b|ten\b))\b",re.I)
def review_leads(episode):
 if not completed(episode):return []
 rows=episode.get("segments",[])
 hits=[]
 for i,row in enumerate(rows):
  # Cues can cross segment boundaries; record offsets rather than republishing transcript text.
  phrase=" ".join(str(x.get("text","")) for x in rows[i:i+2])
  if REVIEW_CUE.search(phrase):hits.append(i)
 # Merge overlapping evidence windows without dropping their cue indexes.
 windows=[]
 for i in hits:
  lo=max(0,i-3);hi=min(len(rows)-1,i+4)
  if windows and lo<=windows[-1]["endIndex"]:
   windows[-1]["endIndex"]=max(hi,windows[-1]["endIndex"])
   windows[-1]["cueIndexes"].append(i)
  else:windows.append({"startIndex":lo,"endIndex":hi,"cueIndexes":[i]})
 for w in windows:
  w["startSeconds"]=rows[w["startIndex"]].get("start")
  w["endSeconds"]=rows[w["endIndex"]].get("end")
  w["status"]="candidate_only_context_review_required"
 return windows
def review_window(day,now):
 today=now.astimezone(ET).date()
 return (today-dt.timedelta(days=6)).isoformat()<=day<=today.isoformat()
def scoreboard_url(sport,day):
 params={"dates":day.strftime("%Y%m%d"),"limit":500}
 if sport=="NCAAF":params["groups"]=80
 elif sport=="NCAAB":params["groups"]=50
 return "https://site.api.espn.com/apis/site/v2/sports/"+LEAGUES[sport]+"/scoreboard?"+urllib.parse.urlencode(params)
def schedule(sport,day):
 url=scoreboard_url(sport,day)
 req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"})
 with urllib.request.urlopen(req,timeout=12) as res:
  raw=res.read(12*1024*1024+1)
  if len(raw)>12*1024*1024:raise ValueError("schedule too large")
 return json.loads(raw).get("events",[]),url
def team_aliases(team):
 names={norm(team.get(k,"")) for k in ("displayName","shortDisplayName","name","abbreviation","location")}-{""}
 full=norm(team.get("displayName",""))
 for actual,nickname in (("jacksonvillejaguars","jags"),("tennesseevolunteers","vols"),("tampabaybuccaneers","bucs"),("floridastateseminoles","noles"),("newenglandpatriots","pats"),("northcarolinatarheels","unc"),("northcarolinastatewolfpack","ncstate")):
  if full==actual:names.add(nickname)
 if full=="ulmonroewarhawks":names.add("ulmonro")
 if full=="minnesotagoldengophers":names.add("gophers")
 if full=="cincinnatibengals":names.update(("cincy","bangles"))
 if full=="tampabaybuccaneers":names.add("bucks")
 if full=="lasvegasraiders":names.add("vegas")
 if full=="ucfknights":names.add("centralflorida")
 if full=="jamesmadisondukes":names.add("jmu")
 if full=="brighamyoungcougars":names.add("byu")
 if full=="sanfrancisco49ers":names.add("niners")
 if full=="losangeleschargers":names.add("bolts")
 if full=="arizonacardinals":names.add("cards")
 if full=="indianapoliscolts":names.add("indy")
 if full=="newyorkgiants":names.add("newyorkfootballgiants")
 if full in ("miamiohredhawks","miamiohioredhawks"):names.update(("miamiofohio","miamiohio","miamioh"))
 if full=="pittsburghpanthers":names.update(("pitt","pit"))
 if full=="kennesawstateowls":names.add("kennesaw")
 if full=="illinoisfightingillini":names.add("illini")
 if full in ("northcarolinastatewolfpack","ncstatewolfpack"):names.update(("ncstate","northcarolinastate","wolfpack"))
 return names
def title_sports(title):
 patterns={"NFL":r"\bNFL\b|(?:Monday|Thursday|Sunday) Night Football","NCAAF":r"\b(?:NCAAF|CFB|college football|NCAA football|Bowl Season Betting Preview|Army vs Navy)\b","NBA":r"\bNBA\b","NCAAB":r"\b(?:NCAAB|college basketball|NCAA basketball)\b","NHL":r"\bNHL\b","MLB":r"\bMLB\b|World Series"}
 return {sport for sport,pat in patterns.items() if re.search(pat,title,re.I)}
def alias_in_text(team,text,minimum=4):
 # Match complete words, never a substring of another team or arbitrary token.
 words=re.findall(r"[a-z0-9]+",str(text).lower())
 for lo in range(len(words)):
  for hi in range(lo+1,min(len(words),lo+8)+1):
   val="".join(words[lo:hi])
   if len(val)>=minimum and val in team_aliases(team):return True
 return False
def opponent_compatible(candidate,other):
 quote=candidate.get("quotation","")
 # A market declaration can contain an earlier non-matchup phrase (e.g.
 # "against the market"). Prefer the opponent after the explicit line.
 line_part=re.search(r"\b(?:minus|plus|laying|over|under)\s+\d+(?:\.\d+)?",spoken(quote),re.I)
 if line_part:
  normalized=spoken(quote);after=normalized[line_part.end():]
  m=re.search(r"\b(?:up against|against|versus|vs\.?)\s+(?:the\s+)?(.+)",after,re.I)
 else:m=None
 if not m:m=re.search(r"\b(?:up against|against|versus|vs\.?)\s+(?:the\s+)?(.+)",quote,re.I)
 if not m:return True
 fragment=re.sub(r"^(?:against\s+)(?:the\s+)?","",m[1].strip(),flags=re.I)
 if re.match(r"(?:their|our|his|her|that|this|a|an)\b",fragment,re.I):return True
 # An explicitly named opponent must match the event; only examine the first matchup phrase.
 words=re.findall(r"[a-z0-9]+",fragment.lower())
 return any("".join(words[:i]) in team_aliases(other) for i in range(1,min(len(words),8)+1))
def edit_distance(a,b):
 prev=list(range(len(b)+1))
 for i,x in enumerate(a,1):
  cur=[i]
  for j,y in enumerate(b,1):cur.append(min(cur[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
  prev=cur
 return prev[-1]
def fuzzy_alias(candidate,team,sport):
 alias=norm(candidate.get("alias",""))
 if len(alias)<5 or len(alias)>30 or not candidate.get("allowFuzzy"):return False
 if candidate.get("sportConstraint")!=[sport]:return False
 # Require the corrected canonical name in original local speech. Never
 # approximate numbers, dates, markets, opponents or short abbreviations.
 names=team_aliases(team)
 return any(len(n)>=5 and abs(len(n)-len(alias))<=2 and edit_distance(alias,n)<=2 and alias_in_text({"displayName":n},candidate.get("localContext",""),5) for n in names)
def contextual_team_candidate(c,rows):
 # Normalize only the extracted team, never rewrite the source quotation or price.
 if c.get("market") not in ("moneyline","first-half moneyline","spreads","side"):return c
 alias=c.get("alias") or ""
 alias=re.sub(r"\s+(?:here|too|out\s*right|i['’]ll write)$","",alias,flags=re.I).strip()
 local=" ".join(t for stamp,t in rows if c["seconds"]-75<=stamp<=c["seconds"]+12)
 context=local+" "+c.get("context","")
 # Known ASR variant: corroboration must come from the same conversation
 # and the independent opponent schedule, never from phonetics alone.
 if norm(alias) in {"cl","cnall"} and re.search(r"\bDePaul\b",context,re.I) and re.search(r"\b(?:Seton Hall|Shaheen (?:Holloway|Hallway))\b",context,re.I):
  return dict(c,alias="Seton Hall",opponentAlias="DePaul",explicitSport="NCAAB")
 if norm(alias) in {"them","themoutright","it","they","those","this"} and c.get("market")=="moneyline":
  # Use only the immediately preceding sentence, not a whole episode's picks.
  previous=[t for stamp,t in rows if 0<=c["seconds"]-stamp<=45 and norm(t)!=norm(c.get("quotation","")) and stamp<c["seconds"]]
  if previous:
   m=re.search(r"\b(?i:i (?:like|love|prefer)|give me|i(?:'m| am) taking)\s+(?i:the\s+)?([A-Z][A-Za-z.'’-]*(?:\s+[A-Z][A-Za-z.'’-]*){0,3})(?=\s*(?:[.,!?]|$|with\b|to\b|plus\b|minus\b))",previous[-1])
   if m:alias=m[1].rstrip(".")
 return dict(c,alias=alias)

def malformed_target(target):
 # Not a team or player: pronouns, stray conversational clauses and
 # uncorroborated ASR fragments from the published-card regressions.
 key=norm(target)
 return not key or key in {"them","themoutright","they","it","those","this","ash","dicks","cl","cnall","akc"} or bool(re.search(r"^(?:this bunch|fact you|the fact|you(?:'re| are)|a KC\b)|\b(?:you(?:'re| are) still|out right moneyline)\b",target,re.I))

def candidate_rejection(c):
 alias=c.get("alias","")
 quote=c.get("quotation","")
 if re.search(r"\b(?:not (?:laying|lay|taking|take|betting|bet|playing|play)|scratch that|take that back)\b",quote,re.I):return "conflicting_or_withdrawn_declaration"
 if re.search(r"\b(?:under|over|laying|minus|plus|championship game|pick of the day)\b",alias,re.I):return "malformed_team_or_market"
 return None
def same_evidence_record(c,prior,transcript_id,version):
 if prior.get("transcriptId")!=transcript_id or prior.get("transcriptVersion")!=version:return False
 minute,second=divmod(c["seconds"],60)
 if prior.get("timestamp")!=f"{minute:02}:{second:02}":return False
 if str(prior.get("market","")).lower()!=c.get("market") or prior.get("line")!=c.get("line") or prior.get("direction")!=c.get("direction"):return False
 quote=norm(prior.get("supportingQuotation",""))
 return len(quote)>=20 and norm(c.get("quotation","")).startswith(quote)
def candidate_key(c):
 return (norm(c.get("alias","")),norm(c.get("opponentAlias","")),c.get("market"),c.get("direction"),c.get("line"))
def day_hint(c,published):
 quote=c.get("quotation","")
 day=published.astimezone(ET).date()
 m=re.search(r"\b(?:on|for)\s+(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b",quote,re.I)
 if m:
  target=["monday","tuesday","wednesday","thursday","friday","saturday","sunday"].index(m[1].lower())
  return day+dt.timedelta(days=(target-day.weekday())%7)
 if re.search(r"\btomorrow\b",quote,re.I):return day+dt.timedelta(days=1)
 if re.search(r"\b(?:today|tonight)\b",quote,re.I):return day
 return None
def contextual_pair(candidate,team,other):
 # The explicit closing declaration may omit its opponent. Require a
 # separately spoken matchup in a bounded, nearby sentence window.
 return any(alias_in_text(team,window,3) and alias_in_text(other,window,3) for window in candidate.get("matchupWindows",[]))

def player_name_key(name):
 key=norm(name or "")
 return {"stephdigs":"stefondiggs","stephdiggs":"stefondiggs","devontaesmith":"devontasmith","ramondrestevenson":"rhamondrestevenson"}.get(key,key)

def prop_match(c,events,rows,published):
 # Use the same schedule payload as team picks. A recap may repeat the
 # player's name several minutes after the original matchup discussion.
 name=c.get("player") or ""
 if len(name.split())<2:return None
 target=day_hint(c,published) or published.astimezone(ET).date()
 mentions=[stamp for stamp,line in rows if norm(name) in norm(line)]
 context=" ".join(line for stamp,line in rows if any(abs(stamp-t)<=60 for t in mentions))
 matches={}
 for sport,event,url in events:
  if c.get("explicitSport") and sport!=c["explicitSport"]:continue
  for comp in event.get("competitions",[]):
   teams=comp.get("competitors",[])
   when=comp.get("date") or event.get("date")
   if len(teams)!=2 or not when or not event.get("id"):continue
   start=iso(when)
   if start<=published or start.astimezone(ET).date()!=target:continue
   if comp.get("status",event.get("status",{})).get("type",{}).get("state") not in ("pre","in","post"):continue
   for i,side in enumerate(teams):
    team=side.get("team",{});other=teams[1-i].get("team",{})
    for group in side.get("leaders") or []:
     for leader in group.get("leaders") or []:
      athlete=(leader.get("athlete") or {}).get("displayName") or ""
      if not athlete or not team.get("displayName") or not other.get("displayName"):continue
      if (leader.get("team") or {}).get("id") not in (None,team.get("id")):continue
      # Omny sometimes drops the silent h in Rhamondre.
      if player_name_key(athlete)!=player_name_key(name):continue
      if norm(athlete)!=norm(name) and not (alias_in_text(team,context) or alias_in_text(other,context)):continue
      matches[sport,event["id"],team["displayName"]]=dict(eventId=str(event["id"]),sport=sport,team=team["displayName"],opponent=other["displayName"],gameDate=target.isoformat(),startTime=start.isoformat(),scheduleUrl=url,player=athlete,selection=reported_label(dict(c,alias=athlete)),evidenceStatus="Explicit transcript declaration; independent schedule match",verificationStatus="explicit_transcript_schedule_match")
 return next(iter(matches.values())) if len(matches)==1 else None

def match(candidate,events,now,published):
 matches=[]
 for sport,e,url in events:
  if candidate.get("sportConstraint") and sport not in candidate["sportConstraint"]:continue
  for comp in e.get("competitions",[]):
   try:
    start=iso(comp.get("date") or e["date"])
    if not published<start<=published+dt.timedelta(days=8):continue
    if candidate.get("targetDay") and start.astimezone(ET).date()!=candidate["targetDay"]:continue
    if candidate.get("latestDay") and start.astimezone(ET).date()>candidate["latestDay"]:continue
    if comp.get("status",e.get("status",{})).get("type",{}).get("state") not in ("pre","in","post"):continue
    teams=comp["competitors"]
    if len(teams)!=2:continue
    for i,x in enumerate(teams):
     team=x["team"];other=teams[1-i]["team"]
     # Alias matches require a unique event across all covered leagues.
     names=team_aliases(team)
     exact=norm(candidate["alias"]) in names
     if not exact and not fuzzy_alias(candidate,team,sport):continue
     if candidate.get("opponentAlias") and norm(candidate["opponentAlias"]) not in team_aliases(other):
      # Correct an ASR opponent only with a single explicit league and the
      # canonical opponent spoken elsewhere in the same local evidence.
      name=norm(candidate["opponentAlias"])
      if candidate.get("sportConstraint")!=[sport] or len(name)<5 or not any(len(n)>=5 and edit_distance(name,n)==1 and alias_in_text({"displayName":n},candidate.get("localContext",""),5) for n in team_aliases(other)):continue
     if not opponent_compatible(candidate,other):continue
     if candidate.get("requirePair") and not candidate.get("opponentAlias"):
      if not alias_in_text(other,candidate.get("pairContext",""),3) and not contextual_pair(candidate,team,other):continue
     if candidate.get("cardEvidence") and not candidate.get("opponentAlias"):
      # Closing cards may omit the opponent. Require the matchup in the card's
      # local context or a separate nearby declaration; do not use title alone.
      if not alias_in_text(other,candidate.get("cardContext",""),3) and not contextual_pair(candidate,team,other):continue
     if candidate.get("requireContext") and not candidate.get("sportConstraint") and not candidate.get("opponentAlias"):
      if norm(candidate["alias"])!=norm(team.get("displayName","")) and not alias_in_text(other,candidate.get("pairContext",candidate.get("context","")),3):continue
     if not team.get("displayName") or not other.get("displayName") or not e.get("id"):continue
     matches.append((sport,str(e["id"]),team["displayName"],other["displayName"],start,url))
   except (KeyError,TypeError,ValueError):continue
 if candidate.get("sameDay"):
  same=[m for m in matches if m[4].astimezone(ET).date()==published.astimezone(ET).date()]
  matches=same
 return matches[0] if len(matches)==1 else None
def semantic(p):
 market=str(p.get("market","")).lower()
 market={"spread":"spreads","total":"totals","h2h":"moneyline"}.get(market,market)
 team,opp=norm(p.get("player") or p.get("team") or ""),norm(p.get("opponent") or "")
 if market=="totals":team,opp=sorted((team,opp))
 return (p.get("source"),p.get("gameDate") or p.get("date"),p.get("sport"),team,opp,market,p.get("selection") if market in ("same-game teaser","pick discussion","player prop") else p.get("direction"),p.get("line"),p.get("handicapper"))
def equivalent(a,b):
 ka,kb=semantic(a),semantic(b)
 if ka==kb:return True
 # Compare stable event identity when present, preserving side and market.
 if not a.get("eventId") or a.get("eventId")!=b.get("eventId"):return False
 return ka[:3]==kb[:3] and ka[3:]==kb[3:]
def merge(data,episode,calls,now):
 source=episode["source"];day=episode["date"];guid=episode["guid"]
 if not registered_episode(episode) or not review_window(day,now):return False
 # Do not replace or modify an already reviewed episode (including manually verified records).
 previous=next((e for e in data.get("episodes",[]) if e.get("source")==source),None)
 historical=bool(previous and previous.get("date","")>=day)
 allprior=data.get("pendingPicks",[])+data.get("history",[])
 keys={semantic(p) for p in allprior};ids={p.get("id") for p in allprior}
 unique=[]
 for c in calls:
  k=semantic(c)
  if c["id"] in ids or k in keys or any(equivalent(c,p) for p in allprior):continue
  unique.append(c);keys.add(k);ids.add(c["id"])
 if not unique:return False
 if previous and not historical:
  archive=data.setdefault("episodeArchive",[])
  if not any(e.get("source")==source and e.get("date")==previous.get("date") and e.get("url")==previous.get("url") for e in archive):archive.append(previous)
 new={"source":source,"date":day,"guid":guid,"publishedAt":episode["publishedAt"],"title":episode["title"],"url":episode["sourceUrl"],"status":"Explicit declarations published · full episode review pending","summary":"Reported selections; schedule and market details are verified when available.","calls":unique}
 if historical:
  if previous.get("guid")==guid:
   previous.setdefault("calls",[]).extend(unique)
  else:
   archive=data.setdefault("episodeArchive",[])
   existing=next((e for e in archive if e.get("guid")==guid),None)
   if existing:existing.setdefault("calls",[]).extend(unique)
   else:archive.append(new)
 else:
  data["episodes"]=[e for e in data.get("episodes",[]) if e.get("source")!=source]+[new]
 data.setdefault("pendingPicks",[]).extend(dict(c,status="pending") for c in unique)
 if not historical:data.setdefault("feedResearch",{})[source]={"checkedAt":now.isoformat(),"episodeGuid":guid,"status":"Initial explicit selections published; full transcript review pending"}
 data["asOf"]=now.isoformat()
 return True
def write_snapshot(root,data):
 root=pathlib.Path(root);path=root/"index.html";html=path.read_text(encoding="utf-8")
 a=html.index("const SEED=")+len("const SEED=");b=html.index("; let d=SEED",a)
 old=json.loads(html[a:b]) # Never overwrite an unrecognized embedded snapshot.
 if old!=json.loads((root/"data.json").read_text(encoding="utf-8")):raise ValueError("Published seed/data mismatch")
 payload=json.dumps(data,ensure_ascii=True,separators=(",",":")).replace("<",r"\u003c")
 (root/"data.json").write_text(json.dumps(data,ensure_ascii=True,indent=2)+"\n",encoding="utf-8")
 path.write_text(html[:a]+payload+html[b:],encoding="utf-8")
def main(root,transcript_root,queue_path,withheld_ids=()):
 withheld_ids=set(withheld_ids or ())
 root=pathlib.Path(root);queue_path=pathlib.Path(queue_path);now=dt.datetime.now(UTC)
 spec=importlib.util.spec_from_file_location("podcast_pipeline",pathlib.Path(__file__).with_name("transcribe-podcasts.py"))
 p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
 data=json.loads((root/"data.json").read_text(encoding="utf-8"))
 queue=json.loads(queue_path.read_text(encoding="utf-8")) if queue_path.exists() else {}
 changed=False;cache={};schedule_errors={};summary_cache={};evaluated=0;new_count=0;candidate_count=0
 deadline=time.monotonic()+min(600,max(1,int(os.environ.get("SIGNAL_RECOVERY_SECONDS","480"))))
 paths=list(pathlib.Path(transcript_root).glob("*.json"))
 episodes=[(path,normalize_episode(json.loads(path.read_text(encoding="utf-8")))) for path in paths]
 inventory_path=pathlib.Path(transcript_root).parent/"inventory.json"
 inventory=json.loads(inventory_path.read_text(encoding="utf-8")).get("episodes",{}) if inventory_path.exists() else {}
 # Replay only stored timestamped evidence. Never redownload a reviewed video.
 present={path.stem for path,_ in episodes}
 for key,row,review,candidates in retained_matchups(inventory,queue,now):
  if key not in present:
   episodes.append((pathlib.Path(transcript_root)/(key+".json"),dict(row,retainedEvidence=candidates,
    transcribedAt=review["transcriptVersion"],model="publisher transcript",segments=[],complete=True,status="machine_transcript_unreviewed")))
 for path,ep in episodes:
  row=inventory.get(path.stem,{})
  if ep.get("registeredSource") and row.get("source")==ep.get("source"):
   for field in ("registeredHosts","registeredSpeakerAliases"):
    if field in row:ep[field]=row[field]
 if os.environ.get("SIGNAL_FRESH_ONLY")=="true":
  floor=(now.astimezone(ET).date()-dt.timedelta(days=1)).isoformat()
  episodes=[(path,ep) for path,ep in episodes if ep.get("date","")>=floor and registered_episode(ep)]
 today=now.astimezone(ET).date().isoformat()
 recent=(now.astimezone(ET).date()-dt.timedelta(days=2)).isoformat()
 def rank(pair):
  ep=pair[1];prior=queue.get(ep.get("guid"),{})
  return (0 if ep.get("date")==today else 1 if ep.get("date","")>=recent else 2, prior.get("lastReviewAttempt",""), -iso(ep["publishedAt"]).timestamp() if ep.get("publishedAt") else 0)
 for path,ep in sorted(episodes,key=rank):
  if time.monotonic()>deadline:break
  if changed:
   write_snapshot(root,data)
   changed=False
  queue_write(queue_path,queue)
  guid=ep.get("guid")
  if not guid or not registered_episode(ep) or not reviewable(ep) or not ep.get("date"):continue
  # Keep every complete episode in the queue for contextual review, including zero matches.
  version=ep.get("transcribedAt")
  active=review_window(ep["date"],now)
  if not active:
   if guid in queue:queue[guid]["activeBackfill"]=False
   continue
  prior=queue.get(guid,{})
  existing_ids={p.get("id") for p in data.get("history",[])+data.get("pendingPicks",[])}
  expected=announced_count(ep.get("title",""))
  previous_count=linked_count(data,guid)
  if not ep.get("retainedEvidence") and not needs_review(prior,version,existing_ids,now,ep.get("registeredSource") is True and ep.get("sourcePlatform")=="Podcast"):
   prior["activeBackfill"]=True
   continue
  extraction_started=time.monotonic()
  repeated_card=any(REPEATED_CARD_FRAME.search(raw) for _,raw in sentences(ep.get("segments",[])))
  conversational=conversational_declarations(ep,list(sentences(ep.get("segments",[]))))
  weekend_card=weekend_card_declarations(ep)
  contest_card=contest_card_declarations(ep)
  boomer=boomer_declarations(ep)
  evaluated+=1
  item={"source":ep["source"],"date":ep["date"],"title":ep["title"],"transcriptId":path.stem,"transcriptVersion":version,"state":"full_review_required","autoPrepared":0,"reviewedAt":None,"processingStages":dict(prior.get("processingStages",{}))}
  item["candidateVersion"]=RECOVERY_VERSION
  if prior.get("recoveryStatus")=="blocked_retry_exhausted" and int(prior.get("blockedReassessmentCount",0))<1:
   item["blockedReassessmentCount"]=int(prior.get("blockedReassessmentCount",0))+1
  item["contextRevision"]=CONTEXT_REVISION
  item["attributionRevision"]=1
  if ep.get("registeredSource") is True and ep.get("sourcePlatform")=="Podcast":item["registeredPodcastRevision"]=2
  item["autoVerifiedIds"]=[i for i in prior.get("autoVerifiedIds",[]) if i in existing_ids]
  item["reconciledIds"]=[i for i in prior.get("reconciledIds",[]) if i in existing_ids]
  item["expectedAnnouncedCount"]=expected
  item["deferredPublication"]=deferred_publication(ep)
  item["lastReviewAttempt"]=now.isoformat()
  review_started=time.monotonic()
  p.record_stage(item,"contextual_review",now.isoformat(),"running")
  queue[guid]=item
  queue_write(queue_path,queue)
  if repeated_card:item["repeatedCardRevision"]=1
  if conversational:item["conversationalRevision"]=1
  if weekend_card:item["weekendCardRevision"]=1
  if contest_card:item["contestCardRevision"]=1
  if boomer:item["boomerPredictionRevision"]=2
  item["activeBackfill"]=True
  item["priority"]=ep.get("priority",0)
  item["reviewLeads"]=review_leads(ep)
  item["reviewLeadCount"]=len(item["reviewLeads"])
  reviewed=(data.get("episodeReviews") or {}).get(guid,{})
  if reviewed.get("transcriptVersion")==version:
   item["state"]="announced_card_reviewed_unresolved" if reviewed.get("unresolved") else "announced_card_reviewed"
   item["verifiedIds"]=reviewed.get("verifiedIds",[])
   item["unresolved"]=reviewed.get("unresolved",[])
  # Carry explicit contextual review decisions forward only for the unchanged
  # transcript and an existing stable selection ID.
  item["reviewResolutions"]=[x for x in prior.get("reviewResolutions",[]) if x.get("transcriptVersion")==version and x.get("selectionId") in existing_ids]
  item["declarations"]=ep.get("retainedEvidence") or declarations(ep)
  item["declarations"].extend(context_pass(ep,item["declarations"]))
  item["declarations"].extend(discussion_declarations(ep,item["declarations"]))
  # Keep an explicit unresolved wager eligible even when no parser recognized its target.
  if ep.get("model")!="publisher recap":
   for stamp,raw in sentences(ep.get("segments",[])):
    if not (CUE.match(raw) or REGISTERED_WAGER.match(raw)) or BLOCK.search(raw) or RECOMMENDATION_BLOCK.search(raw):continue
    if not RAW_MARKET.search(raw) or any(norm(raw).startswith(norm(c.get("quotation",""))) or abs(c["seconds"]-stamp)<1 for c in item["declarations"]):continue
    item["declarations"].append(dict(alias=None,opponentAlias=None,market="pick discussion",line=None,direction=None,seconds=int(stamp),quotation=raw[:240],rawDiscussion=True))
  transcript_rows=list(sentences(ep.get("segments",[])))
  item["declarations"]=[contextual_team_candidate(c,transcript_rows) for c in item["declarations"]]
  item["explicitCandidates"]=len(item["declarations"])
  queue[guid]=item
  candidates=item["declarations"]
  item["explicitCandidates"]=len(candidates)
  candidate_count+=len(candidates)
  extraction_completed=dt.datetime.now(UTC).isoformat()
  p.record_stage(item,"selection_extraction",now.isoformat(),"completed",extraction_completed,int((time.monotonic()-extraction_started)*1000),candidateCount=len(candidates))
  if not candidates:
   item["evaluationComplete"]=True
   item["linkedSelectionCount"]=previous_count
   item["state"]="announced_card_reviewed" if item["deferredPublication"] else "full_review_complete"
   item["reviewLeadDisposition"]="unresolved_no_explicit_supported_declaration"
   if item["deferredPublication"]:
    retry_review(item,prior,now,"source_deferred")
   else:
    item["recoveryStatus"]="classified"
   completed_at=dt.datetime.now(UTC).isoformat()
   p.record_stage(item,"independent_verification",extraction_completed,"skipped",completed_at,0,reason="no_explicit_candidates")
   p.record_stage(item,"contextual_review",item["lastReviewAttempt"],"completed",completed_at,int((time.monotonic()-review_started)*1000),candidateCount=0)
   p.record_stage(item,"selection_publication",item["lastReviewAttempt"],"skipped",completed_at,0,verifiedSelectionCount=0)
   queue_write(queue_path,queue)
   continue
  # Search all relevant leagues, so an ambiguous team name never silently selects a sport.
  # NFL-specific episode titles constrain to NFL only when the title contains no other league.
  sports=list(LEAGUES)
  title=ep.get("title","")
  title_hint=title_sports(title)
  constraint=sorted(title_hint) if len(title_hint)==1 else []
  explicit_sports={c.get("explicitSport") for c in candidates if c.get("explicitSport") in LEAGUES}
  for c in candidates:explicit_sports.update(title_sports(c.get("quotation","")))
  if constraint:sports=sorted(set(constraint)|explicit_sports)
  if candidates and all(c.get("explicitSport") in LEAGUES for c in candidates):
   sports=sorted({c["explicitSport"] for c in candidates})
  focused_list=bool(candidates) and all(c.get("announcedListEvidence") or c.get("fixtureDay") for c in candidates)
  preview=bool(re.search(r"\b(?:Thanksgiving|Black Friday|preview)\b",title,re.I))
  pub=iso(ep["publishedAt"])
  events=[];failures=[];event_keys=set();coverage={}
  verification_started=time.monotonic()
  # Date-first requests keep today's events available even if a later
  # scoreboard stalls. Explicitly dated selections need only their ET day
  # and the following UTC scoreboard, not the full preview window.
  stated=[dt.date.fromisoformat(c["fixtureDay"]) if c.get("fixtureDay") else day_hint(c,pub) for c in candidates]
  first=pub.astimezone(ET).date()
  if focused_list:
   schedule_days={first}
   for d in stated:
    if d:schedule_days.update((d,d+dt.timedelta(days=1)))
  elif all(stated):
   schedule_days={d+dt.timedelta(days=offset) for d in stated for offset in (0,1)}
  else:
   days=max([8]+[(d-first).days+1 for d in stated if d is not None])+1
   schedule_days={dt.date.fromisoformat(ep["date"])+dt.timedelta(days=offset) for offset in range(days)}
  for day in sorted(schedule_days):
   for sport in sports if any(not c.get("rawDiscussion") or c.get("market")=="player prop" for c in candidates) else []:
    key=(sport,day)
    try:
     if key in schedule_errors:raise OSError(schedule_errors[key])
     if key not in cache:
      if time.monotonic()>deadline:raise TimeoutError("review time budget reached")
      cache[key]=schedule(sport,day)
     rows,url=cache[key]
     coverage[sport]=coverage.get(sport,0)+len(rows)
     for e in rows:
      event_key=(sport,str(e.get("id")))
      if event_key in event_keys:continue
      event_keys.add(event_key);events.append((sport,e,url))
    except Exception as ex:
     schedule_errors[key]=str(ex)[:160]
     failures.append({"sport":sport,"date":day.isoformat(),"error":schedule_errors[key]})
  item["scheduleCoverage"]=coverage
  if failures:
   item["scheduleErrors"]=failures
   print("Schedule coverage incomplete",ep["source"],ep["date"],json.dumps(failures),flush=True)
  calls=[]
  item["evaluationComplete"]=True
  seen=set()
  for idx,c in enumerate(candidates):
   c=dict(c,candidateIndex=idx)
   if c.get("market")=="moneyline" and re.search(r"\s+first[- ]half$",c.get("alias") or "",re.I):
    c.update(alias=re.sub(r"\s+first[- ]half$","",c["alias"],flags=re.I),market="first-half moneyline")
   resolved=next((x for x in item["reviewResolutions"] if x.get("alias")==c["alias"] and x.get("seconds")==c["seconds"] and x.get("market")==c["market"] and x.get("line")==c["line"] and x.get("quotation")==c["quotation"]),None)
   evidence=[x for x in data.get("history",[])+data.get("pendingPicks",[]) if (x.get("eventId") and same_evidence_record(c,x,path.stem,version)) or (resolved and resolved.get("selectionId")==x.get("id"))]
   if evidence:
    if len(evidence)==1 and reconcile(evidence[0],ep,dict(c,transcriptId=path.stem,transcriptVersion=version)):
     changed=True;item.setdefault("reconciledIds",[]).append(evidence[0]["id"])
    item["existingMatches"]=item.get("existingMatches",0)+1
    item.setdefault("candidateDispositions",[]).append(dict(c,disposition="already_published",selectionIds=[x["id"] for x in evidence]))
    continue
   if c.get("market")=="player prop" and c.get("propMetric") and c.get("player"):
    call=reported_call(ep,c,path.stem,version)
    game=prop_match(c,events,transcript_rows,pub)
    if game:call.update(game)
    else:
     reason="independent_schedule_unavailable" if any(not c.get("explicitSport") or f["sport"]==c["explicitSport"] for f in failures) else "no_unique_player_event"
     item.setdefault("unresolvedCandidates",[]).append(dict(candidateIndex=idx,reason=reason,seconds=c["seconds"]))
    calls.append(dict(call,_candidateIndex=idx));continue
   if c.get("rawDiscussion"):
    if c.get("market")=="side" and c.get("line") is None:
     item.setdefault("candidateDispositions",[]).append(dict(c,disposition="discussion_only",reason="market_not_reported"))
     continue
    if reported_label(c):
     call=reported_call(ep,c,path.stem,version)
     calls.append(dict(call,_candidateIndex=idx))
    else:
     # No identifiable selection exists yet. Keep the source reference for
     # contextual recovery; never turn commentary or pronouns into card titles.
     explicit=(CUE.match(c["quotation"]) or REGISTERED_WAGER.match(c["quotation"])) and RAW_MARKET.search(c["quotation"]) and not BLOCK.search(c["quotation"])
     item.setdefault("candidateDispositions",[]).append(dict(c,disposition="unresolved" if explicit else "discussion_only",reason="selection_target_not_identified"))
     if explicit:
      item.setdefault("unresolvedCandidates",[]).append(dict(seconds=c["seconds"],quotation=c["quotation"],reason="selection_target_not_identified",candidateIndex=idx))
    continue
   if c.get("market")=="player prop":
    calls.append(dict(reported_call(ep,c,path.stem,version),_candidateIndex=idx));continue
   reject=candidate_rejection(c)
   context=c.get("context","");quote=c.get("quotation","")
   quote_pos=context.find(quote)
   if quote_pos>=0 and re.match(r"\s*(?:sorry[, ]+[^.!?]{1,40}\brather\b|scratch that|take that back)",context[quote_pos+len(quote):],re.I):
    reject="explicit_following_correction"
   if re.search(r"\b(?:heading|head) into halftime\b",context,re.I) and re.search(r"\bcan.t put them in our contest\b",context,re.I):
    reject="in_progress_game_excluded_from_contest"
   if reject:
    item.setdefault("candidateDispositions",[]).append(dict(c,disposition="conditional_or_withdrawn",reason=reject));continue
   ck=candidate_key(c)
   # Deduplicate only identical declarations after resolution; a second
   # declaration with stronger context must have a chance to match.
   local=" ".join(s for stamp,s in transcript_rows if c["seconds"]-75<=stamp<=c["seconds"]+12)
   pair_context=local+" "+c.get("context","")
   alias_words=re.escape(c["alias"])
   if c.get("cardEvidence"):
    for row_idx,(stamp,sentence) in enumerate(transcript_rows):
     if re.search(r"\b"+alias_words+r"\b",sentence,re.I):
      pair_context+=" "+" ".join(s for _,s in transcript_rows[max(0,row_idx-1):row_idx+2])
   explicit=title_sports(c.get("quotation",""))
   candidate_constraint=[c["explicitSport"]] if c.get("explicitSport") else sorted(explicit) if len(explicit)==1 else constraint
   pub=iso(ep["publishedAt"])
   target=dt.date.fromisoformat(c["fixtureDay"]) if c.get("fixtureDay") else day_hint(c,pub)
   if c.get("announcedListEvidence"):
    target=pub.astimezone(ET).date()
   # Candidate-specific league can override a misleading episode title.
   # City-only names require a real opponent mention even with a league hint.
   # Search surrounding discussion, not title alone; bound to windows of at
   # most three contiguous sentences with the actual matchup names.
   windows=[" ".join(s for _,s in transcript_rows[max(0,i-1):i+2]) for i in range(len(transcript_rows))]
   opts=dict(c,matchupWindows=windows,cardContext=pair_context,pairContext=pair_context,localContext=local,context=c.get("context",""),sameDay=False,sportConstraint=candidate_constraint,requireContext=True,allowFuzzy=True,targetDay=target)
   if not candidate_constraint:opts["matchupWindows"]=[]
   if c.get("announcedListEvidence"):
    opts.update(sameDay=True,requirePair=False,allowFuzzy=False)
   if c.get("recapSpeaker"):
    opts.update(requirePair=not (c.get("market")=="moneyline" and target and candidate_constraint),allowFuzzy=False,localContext=local,pairContext=pair_context,matchupWindows=[*windows,c["context"]])
   if c.get("registeredWagerEvidence"):
    opts.update(requirePair=True,allowFuzzy=False)
   if c.get("conversationalEvidence") or c.get("weekendCardEvidence") or c.get("contestCardEvidence"):
    opts.update(requirePair=True,allowFuzzy=False)
   if c.get("contestCardEvidence"):
    opts.update(sportConstraint=["NFL"],latestDay=pub.astimezone(ET).date()+dt.timedelta(days=1))
   if c.get("boomerPredictionEvidence"):
    opts.update(sportConstraint=["NFL"],requirePair=True,allowFuzzy=False,latestDay=pub.astimezone(ET).date()+dt.timedelta(days=4))
   if c.get("weekendCardEvidence") and len(title_hint)==1:
    opts["sportConstraint"]=sorted(title_hint)
   if target and target!=pub.astimezone(ET).date():
    opts.update(sameDay=False,requirePair=True)
   # Unrelated league outages must not block a candidate with explicit sport evidence.
   # For ambiguous candidates all leagues remain required for unique matching.
   relevant=opts.get("sportConstraint") or sports
   relevant_days={target.isoformat(),(target+dt.timedelta(days=1)).isoformat()} if target else None
   incomplete=any(f["sport"] in relevant and (not relevant_days or f["date"] in relevant_days) for f in failures)
   # Missing future scoreboards need not hold a unique, exact same-day
   # matchup when both teams are explicit and today's coverage is complete.
   if incomplete and c.get("opponentAlias") and not target:
    today_et=pub.astimezone(ET).date()
    dates={today_et.isoformat(),(today_et+dt.timedelta(days=1)).isoformat()}
    if not any(f["sport"] in relevant and f["date"] in dates for f in failures):
     exact=match(dict(opts,allowFuzzy=False),events,now,pub)
     if exact and exact[4].astimezone(ET).date()==today_et:
      opts.update(allowFuzzy=False,targetDay=today_et)
      incomplete=False
   if incomplete and ep.get("youtubeVideoId") and ep.get("model")=="publisher recap":continue
   if incomplete:
    item.setdefault("unresolvedCandidates",[]).append(dict(candidateIndex=idx,reason="independent_schedule_unavailable",seconds=c["seconds"]))
    calls.append(dict(reported_call(ep,c,path.stem,version),_candidateIndex=idx));continue
   if re.match(r"^it\s+",opts["alias"],re.I) and re.search(r"\blay it\b",c.get("quotation",""),re.I):opts["alias"]=re.sub(r"^it\s+","",opts["alias"],flags=re.I)
   result=match(opts,events,now,pub)
   if not result and c.get("cardEvidence") and len(title_hint)>1 and re.search(r"\b(?:against|versus|vs\.?)\s+.+\s+in the (?:NFL|NBA|NHL|MLB)\.?$",quote,re.I):
    result=match(dict(opts,sportConstraint=sorted(title_hint),requirePair=True,allowFuzzy=False),events,now,pub)
   if not result and preview and not target and re.search(r"\b(?:Thanksgiving|Black Friday|Thursday|Friday|tomorrow)\b",local,re.I):
    result=match(dict(opts,sameDay=False,requirePair=True),events,now,pub)
   if not result and c.get("fixtureDay"):
    item.setdefault("unresolvedCandidates",[]).append(dict(candidateIndex=idx,reason="no_unique_event",seconds=c["seconds"],quotation=c["quotation"]))
    continue
   if not result:
    item.setdefault("unresolvedCandidates",[]).append(dict(candidateIndex=idx,reason="no_unique_event",seconds=c["seconds"]))
    canonical={x["team"]["displayName"] for sport,event,_ in events if not candidate_constraint or sport in candidate_constraint for comp in event.get("competitions",[]) for x in comp.get("competitors",[]) if x.get("team",{}).get("displayName") and norm(c.get("alias")) in team_aliases(x["team"])}
    if len(canonical)==1:c["alias"]=next(iter(canonical))
    calls.append(dict(reported_call(ep,c,path.stem,version),_candidateIndex=idx))
    continue
   # A successfully matched repeat resolves the equivalent unresolved declaration.
   item["unresolvedCandidates"]=[x for x in item.get("unresolvedCandidates",[]) if candidate_key(x)!=ck]
   seen.add(ck)
   sport,event,team,opp,start,url=result
   minute,second=divmod(c["seconds"],60)
   market=c["market"];line=c["line"];direction=c["direction"]
   if market in ("puck line","run line") and sport!=("NHL" if market=="puck line" else "MLB"):
    calls.append(dict(reported_call(ep,c,path.stem,version),_candidateIndex=idx));continue
   if market=="spreads" and sport in ("NHL","MLB"):
    if abs(line)!=1.5:
     calls.append(dict(reported_call(ep,c,path.stem,version),_candidateIndex=idx));continue
    market="puck line" if sport=="NHL" else "run line"
   recovered_total=market=="totals" and line is None and c.get("spokenPair")
   if recovered_total:
    line=opening_total(events,sport,event,c,summary_cache,deadline)
    if line is None:
     item.setdefault("unresolvedCandidates",[]).append(dict(candidateIndex=idx,reason="opening_total_unconfirmed",seconds=c["seconds"],quotation=c["quotation"]))
     continue
   if market=="totals":team,opp=sorted((team,opp))
   if market=="first-half team total":
    if sport!="NBA" and sport!="NCAAB":
     calls.append(dict(reported_call(ep,c,path.stem,version),_candidateIndex=idx));continue
    selection=f"{team} first-half team total {direction.title()} {line:g}"
   elif market in ("totals","team total"):selection=f"{team} {'vs '+opp+' ' if market=='totals' else 'team total '}{direction.title()} {line:g}"
   elif market=="same-game teaser":selection=f"{team} {line:+g} & {direction.title()} {c['teaserTotal']:g} (same-game teaser)"
   elif market=="side":selection=f"{team} — side"
   elif market=="moneyline":selection=f"{team} moneyline"
   elif market=="first-half moneyline":selection=f"{team} first-half moneyline"
   else:selection=f"{team} {line:+g}"
   key=hashlib.sha256((f"{ep['source']}|{sport}|{event}|{team}|{market}|{direction}|{line}"+(f"|{c['teaserTotal']}" if market=="same-game teaser" else "")).encode()).hexdigest()[:20]
   # Match legacy abbreviations against the exact independently matched event.
   aliases={}
   for sp,e,_ in events:
    if sp!=sport or str(e.get("id"))!=event:continue
    for comp in e.get("competitions",[]):
     for x in comp.get("competitors",[]):
      t=x.get("team",{});full=t.get("displayName")
      if full:
       for field in ("displayName","shortDisplayName","name","abbreviation","location"):
        if t.get(field):aliases[norm(t[field])]=full
   call={"id":"AUTO-"+key,"selection":selection,"source":ep["source"],"date":ep["date"],"episodeGuid":guid,"sport":sport,"market":market,"team":team,"opponent":opp,"line":line,"direction":direction,"gameDate":start.astimezone(ET).date().isoformat(),"startTime":start.isoformat(),"quotedPrice":c["quotedPrice"],"reportedUnits":c["reportedUnits"],"quotedBookmaker":None,"handicapper":ep.get("personality"),"type":"Reported podcast selection" if ep.get("sourcePlatform")=="Podcast" or ep.get("source") in SOURCES else "Reported public selection","reason":None,"timestamp":f"{minute:02}:{second:02}","sourceUrl":ep["sourceUrl"],"supportingQuotation":" ".join(c["quotation"].split()[:20]),"scheduleUrl":url,"eventId":event,"transcriptId":path.stem,"transcriptVersion":version,"evidenceStatus":"Explicit transcript declaration; independent schedule match","provenance":str(ep.get("model") or "Transcript")+"; no inferred price, stake, speaker or reasoning"}
   if market=="spreads" and call.get("reportedUnits") is None:
    for _,raw in transcript_rows:
     stated=re.fullmatch(r"("+TEAM+r"),?\s+("+SIGN+r")\s*("+NUM+r")\s+for\s+("+NUM+r")\s+units?[.!]?",spoken(raw),re.I)
     if not stated:continue
     name,sign,n,units=stated.groups()
     signed=float(n)*(1 if sign.lower() in ("plus","+") else -1)
     if aliases.get(norm(name))==team and signed==line:
      call["reportedUnits"]=float(units);break
   if c.get("conversationalEvidence"):
    call["provenance"]+="; explicit conversational recommendation, not proof of a wager"
   if c.get("contestCardEvidence"):
    call["provenance"]+="; final published contest selection, not a reported personal wager"
    call["type"]="Published contest selection"
   if c.get("boomerPredictionEvidence"):
    call["provenance"]+="; matchup-header spread and explicit spoken prediction; speaker and wager unverified"
    call["type"]="Podcast matchup prediction"
   if ep.get("registeredSource") is True and ep.get("sourcePlatform")=="Podcast":
    speaker=c.get("recapSpeaker") or verified_podcast_speaker(ep,c["seconds"])
    if speaker:
     call["handicapper"]=speaker;call["provenance"]+="; named publisher speaker verified"
    else:
     # The original episode and explicit event/market are verified. Publish at
     # show level, without claiming any named host made the selection.
     call["handicapper"]=None
     call["provenance"]+="; podcast-level selection, speaker not independently identified"
   if ep.get("model")=="publisher recap":
    call["timestamp"]=None
    call["handicapper"]=c.get("recapSpeaker")
    call["provenance"]="Official publisher recap; named selection and independent event match; no inferred odds or audio timestamp"
    if ep.get("youtubeVideoId"):call["provenance"]="Public YouTube description; explicit selection and independent event match; no inferred speaker or timestamp"
   if recovered_total:
    call["selection"]+=" (opening total)"
    call["provenance"]+="; ESPN opening total recovered (not handicapper-quoted)"
   if call.get("handicapper"):
    call["id"]="AUTO-"+hashlib.sha256(f"{key}|{call['handicapper']}".encode()).hexdigest()[:20]
   duplicate=False
   for old in data.get("history",[])+data.get("pendingPicks",[]):
    canonical=dict(old,team=aliases.get(norm(old.get("team","")),old.get("team")),opponent=aliases.get(norm(old.get("opponent","")),old.get("opponent")))
    # Existing spread records include historical puck/run lines.
    if market in ("puck line","run line") and str(canonical.get("market","")).lower() in ("spread","spreads"):canonical["market"]=market
    if semantic(canonical)==semantic(call) or (semantic(canonical)[:-1]==semantic(call)[:-1] and not canonical.get("handicapper") and canonical.get("episodeGuid")==guid):
     duplicate=True
     if reconcile(old,ep,call):
      changed=True;item.setdefault("reconciledIds",[]).append(old["id"])
     item.setdefault("candidateDispositions",[]).append(dict(c,disposition="already_published",selectionIds=[old["id"]]))
     break
   if not duplicate:calls.append(dict(call,_candidateIndex=idx))
   else:item.setdefault("existingMatches",0);item["existingMatches"]+=1
  # A repeated unresolved quote can describe the very same selection as a
  # schedule-matched quote. Prefer the complete record, without collapsing
  # different markets, alternatives, prices, or identified speakers.
  resolved_calls=[c for c in calls if c.get("eventId")]+[c for c in data.get("history",[])+data.get("pendingPicks",[]) if c.get("eventId") and c.get("episodeGuid")==guid]
  def same_declaration(a,b):
   return (a.get("episodeGuid")==b.get("episodeGuid") and a.get("handicapper")==b.get("handicapper")
    and norm(a.get("team") or a.get("player"))==norm(b.get("team") or b.get("player"))
    and a.get("market")==b.get("market") and a.get("line")==b.get("line") and a.get("direction")==b.get("direction")
    and (a.get("market")!="same-game teaser" or a.get("selection")==b.get("selection"))
    and all(a.get(k) is None or b.get(k) is None or a.get(k)==b.get(k) for k in ("quotedPrice","reportedUnits")))
  retained=[]
  for c in calls:
   matches=[x for x in resolved_calls if not c.get("eventId") and same_declaration(c,x)]
   if len({x["id"] for x in matches})==1 and matches:
    match_call=matches[0]
    for k in ("quotedPrice","reportedUnits"):
     if "_candidateIndex" in match_call and match_call.get(k) is None:match_call[k]=c.get(k)
    item.setdefault("candidateDispositions",[]).append(dict(candidates[c["_candidateIndex"]],candidateIndex=c["_candidateIndex"],disposition="duplicate_declaration",selectionIds=[match_call["id"]]))
   else:retained.append(c)
  calls=retained
  # A side without a line is redundant only for this speaker and this matchup.
  for c in list(calls):
   if c["market"]!="side" or not c.get("eventId"):continue
   stronger=[x for x in calls+data.get("pendingPicks",[]) if x.get("episodeGuid")==guid and x.get("eventId")==c["eventId"] and x.get("team")==c["team"] and x.get("handicapper")==c.get("handicapper") and x.get("market") in ("moneyline","spreads","puck line","run line")]
   if stronger:
    calls.remove(c)
    item.setdefault("candidateDispositions",[]).append(dict(candidateIndex=c["_candidateIndex"],disposition="duplicate_declaration",selectionIds=[stronger[0]["id"]]))
  # Raw commentary is evidence, not a bet title. Preserve the candidate for
  # review, but never persist a prediction-market fragment or malformed target.
  for call in list(calls):
   target=call.get("player") or call.get("team") or ""
   opp=call.get("opponent") or ""
   c=candidates[call["_candidateIndex"]]
   invalid=not target or norm(target) in {"them","they","it","those","this"} or call.get("market")=="prediction market"
   if not call.get("eventId"):
    invalid=invalid or (not call.get("player") and malformed_target(target)) or len(target.split())>7 or len(opp.split())>7 or re.search(r"\b(?:facing off|on the road|give me|against the spread)\b",target+" "+opp,re.I)
    if call.get("market")=="side":invalid=True
   invalid=invalid or (call.get("market")=="side" and re.search(r"\b(?:first touchdown|anytime touchdown|player prop)\b",c.get("context","")+" "+c.get("quotation",""),re.I))
   if invalid:
    calls.remove(call)
    item.setdefault("candidateDispositions",[]).append(dict(c,candidateIndex=call["_candidateIndex"],disposition="unresolved",reason="malformed_or_unsupported_market"))
  # Respect explicit database withholding; do not stage it as published again.
  for call in list(calls):
   if call["id"] not in withheld_ids:continue
   calls.remove(call)
   idx=call["_candidateIndex"]
   item.setdefault("candidateDispositions",[]).append(dict(candidates[idx],candidateIndex=idx,disposition="withheld_existing",selectionIds=[call["id"]]))
  # Group only identical selections; distinct lines and named speakers remain independent.
  groups={}
  for call in calls:
   k=(semantic(call),call.get("handicapper"))
   groups.setdefault(k,[]).append(call)
  calls=[]
  for group in groups.values():
   group.sort(key=lambda x:(x.get("quotedPrice") is None,x.get("reportedUnits") is None))
   calls.append(group[0])
   for repeat in group[1:]:
    idx=repeat["_candidateIndex"]
    item.setdefault("candidateDispositions",[]).append(dict(candidates[idx],candidateIndex=idx,disposition="duplicate_declaration",selectionIds=[group[0]["id"]]))
   item["duplicateCandidateCount"]=item.get("duplicateCandidateCount",0)+len(group)-1
  # Keep internal candidate indexes out of production records.
  for call in calls:
   idx=call.pop("_candidateIndex")
   item.setdefault("candidateDispositions",[]).append(dict(candidates[idx],candidateIndex=idx,disposition="published_reported" if not call.get("eventId") else "verified",selectionIds=[call["id"]]))
  verification_completed=dt.datetime.now(UTC).isoformat()
  p.record_stage(item,"independent_verification",now.isoformat(),"completed" if item.get("evaluationComplete") else "partial",verification_completed,int((time.monotonic()-verification_started)*1000),verifiedSelectionCount=sum(bool(c.get("eventId")) for c in calls),reportedSelectionCount=sum(not c.get("eventId") for c in calls),unresolvedCount=sum(len(item.get(k,[])) for k in ("unresolvedCandidates","conflictingCandidates","unresolved")),scheduleErrorCount=len(item.get("scheduleErrors",[])))
  publication_started=time.monotonic()
  upgraded=False
  for call in list(calls):
   if not call.get("eventId"):continue
   previous=[x for x in data.get("pendingPicks",[]) if x.get("episodeGuid")==guid and x["id"].startswith("REP-") and not x.get("eventId") and x.get("market")==call.get("market") and x.get("line")==call.get("line") and x.get("direction")==call.get("direction") and x.get("handicapper")==call.get("handicapper") and x.get("timestamp")==call.get("timestamp") and x.get("supportingQuotation")==call.get("supportingQuotation")]
   if len(previous)!=1:continue
   old=previous[0]
   for key in ("eventId","sport","team","opponent","selection","gameDate","startTime","scheduleUrl","evidenceStatus"):old[key]=call.get(key)
   if call.get("player"):old["player"]=call["player"]
   old["recoveredMatch"]=True
   old["verificationStatus"]="explicit_transcript_schedule_match"
   calls.remove(call);upgraded=True
  published=merge(data,ep,calls,now) or upgraded
  publication_duration=int((time.monotonic()-publication_started)*1000)
  if published:
   changed=True;item["autoPrepared"]=len(calls);new_count+=len(calls)
   ids={p.get("id") for p in data.get("history",[])+data.get("pendingPicks",[])}
   item["autoVerifiedIds"]=sorted(set(item["autoVerifiedIds"])|{c["id"] for c in calls if c["id"] in ids})
  item["linkedSelectionCount"]=linked_count(data,guid)
  # Capture unsuccessful declarations as well; lead windows are not selection counts.
  duplicates={x.get("candidateIndex") for x in item.get("candidateDispositions",[]) if x.get("disposition")=="duplicate_declaration"}
  item["unresolvedCandidates"]=[x for x in item.get("unresolvedCandidates",[]) if x.get("candidateIndex") not in duplicates]
  for group,label in (("rejectedCandidates","conditional_or_withdrawn"),("unresolvedCandidates","unresolved"),("conflictingCandidates","unresolved")):
   for c in item.get(group,[]):
    idx=c.get("candidateIndex",c.get("_candidateIndex"))
    if idx is not None:
     reason=c.get("reason","conflicting_or_unsupported_market")
     item.setdefault("candidateDispositions",[]).append(dict(candidates[idx],candidateIndex=idx,disposition="temporarily_blocked" if reason=="independent_schedule_unavailable" else label,reason=reason))
  dispositions={x["candidateIndex"]:x for x in item.get("candidateDispositions",[]) if "candidateIndex" in x}
  for idx,c in enumerate(candidates):
   dispositions.setdefault(idx,dict(c,candidateIndex=idx,disposition="unresolved",reason="no independent unique verification"))
  item["candidateDispositions"]=list(dispositions.values())
  item["candidateOutcomeCounts"]={d:sum(x.get("disposition")==d for x in dispositions.values()) for d in {x.get("disposition") for x in dispositions.values()}}
  # Only schedule failures that actually blocked a candidate warrant retry.
  if item.get("scheduleErrors") and not any(c.get("disposition")=="temporarily_blocked" for c in dispositions.values()):
   item["unrelatedScheduleErrors"]=item.pop("scheduleErrors")
  if (item["deferredPublication"] or item["linkedSelectionCount"]) and not any(item.get(k) for k in ("unresolvedCandidates","conflictingCandidates","unresolved","scheduleErrors")):
   item["state"]="announced_card_reviewed";item["reviewedAt"]=now.isoformat()
  if item.get("unresolvedCandidates") or item.get("conflictingCandidates") or item.get("unresolved") or item.get("scheduleErrors"):
   reason="source_deferred" if item["deferredPublication"] else "unresolved_evidence" if item.get("unresolvedCandidates") or item.get("conflictingCandidates") or item.get("scheduleErrors") else "coverage_or_context_review_pending"
   retry_review(item,prior,now,reason)
  else:item["recoveryStatus"]="classified"
  completed_at=dt.datetime.now(UTC).isoformat()
  p.record_stage(item,"contextual_review",item["lastReviewAttempt"],"completed" if item.get("evaluationComplete") else "partial",completed_at,int((time.monotonic()-review_started)*1000),candidateCount=len(candidates),unresolvedCount=sum(len(item.get(k,[])) for k in ("unresolvedCandidates","conflictingCandidates","unresolved")),scheduleErrorCount=len(item.get("scheduleErrors",[])))
  if ep.get("retainedEvidence"):
   # Do not replace the prior full transcript review with a partial one.
   recovered={c["quotation"] for c in item["candidateDispositions"] if c.get("disposition") in ("verified","already_published") and c.get("quotation")}
   before=len(prior.get("unresolvedCandidates",[]))
   prior["unresolvedCandidates"]=[u for u in prior.get("unresolvedCandidates",[]) if u.get("quotation") not in recovered]
   resolved=before-len(prior["unresolvedCandidates"])
   if resolved:
    counts=prior.setdefault("candidateOutcomeCounts",{})
    counts["unresolved"]=max(0,counts.get("unresolved",0)-resolved)
    counts["verified"]=counts.get("verified",0)+resolved
   prior.update(autoVerifiedIds=item["autoVerifiedIds"],linkedSelectionCount=item["linkedSelectionCount"],reviewedAt=completed_at)
   if not item.get("scheduleErrors"):prior["fixtureReview"]=1
   if not prior["unresolvedCandidates"] and recovered:
    prior.pop("retryReason",None)
    prior["recoveryStatus"]="classified"
   queue[guid]=prior
  publication_status="staged" if published else "no_new_selection" if item["linkedSelectionCount"] else "no_verified_selection"
  p.record_stage(item,"selection_publication",item["lastReviewAttempt"],publication_status,completed_at,publication_duration,verifiedSelectionCount=item["linkedSelectionCount"],snapshotChanged=published)
 classify_lead_windows(episodes,queue)
 reconciled=reconcile_reviewed(data,episodes,queue)
 if changed or reconciled:write_snapshot(root,data)
 queue_write(queue_path,queue)
 ids={p.get("id") for p in data.get("history",[])+data.get("pendingPicks",[])}
 remaining=sum(1 for _,ep in episodes if registered_episode(ep) and completed(ep) and ep.get("guid") and ep.get("date") and review_window(ep["date"],now) and needs_review(queue.get(ep["guid"],{}),ep.get("transcribedAt"),ids,now,ep.get("registeredSource") is True and ep.get("sourcePlatform")=="Podcast"))
 pending_review=sum(1 for _,ep in episodes if registered_episode(ep) and completed(ep) and ep.get("guid") and ep.get("date") and review_window(ep["date"],now) and (queue.get(ep["guid"],{}).get("state") in ("full_review_required","announced_card_reviewed_unresolved") or queue.get(ep["guid"],{}).get("unresolvedCandidates") or queue.get(ep["guid"],{}).get("conflictingCandidates") or queue.get(ep["guid"],{}).get("unresolved")))
 print("RECOVERY",json.dumps({"status":"partial" if remaining or pending_review else "eligible_pass_complete","remainingEligibleEpisodes":remaining,"pendingReviewEpisodes":pending_review,"evaluated":evaluated,"newVerified":new_count,"reconciled":reconciled,"temporaryBlocked":sum(x.get("recoveryStatus")=="temporarily_blocked" for x in queue.values()),"retryExhausted":sum(x.get("recoveryStatus")=="blocked_retry_exhausted" for x in queue.values())}),flush=True)
 print("Immediate publication snapshot changed:",changed,"; complete episodes queued for review:",len(queue),"; evaluated:",evaluated,"; candidates:",candidate_count,"; new verified:",new_count,"; unresolved:",sum(len(x.get("unresolvedCandidates",[]))+len(x.get("conflictingCandidates",[])) for x in queue.values()),flush=True)
if __name__=="__main__":main(*sys.argv[1:])










