"""Immediate conservative transcript publisher. No AI, odds requests or paid service.
Verified subsets publish independently; unsupported and ambiguous language stays private."""
import datetime as dt, hashlib, json, pathlib, re, sys, urllib.parse, urllib.request
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/Detroit")
UTC=dt.timezone.utc
LEAGUES={"NFL":"football/nfl","NCAAF":"football/college-football","NBA":"basketball/nba","NCAAB":"basketball/mens-college-basketball","NHL":"hockey/nhl","MLB":"baseball/mlb"}
SOURCES={"The Daily Juice","Sharp or Square","Kickoff with Boomer and Valenti"}
def norm(s):return re.sub(r"[^a-z0-9]","",str(s).lower())
def iso(s):return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
def completed(ep):
 return ep.get("complete") is True or ("complete" not in ep and ep.get("status")=="machine_transcript_unreviewed" and bool(ep.get("segments")) and bool(ep.get("transcribedAt")))
def normalize_episode(ep):
 ep=dict(ep)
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
  if buf and sp!=speaker:buf=""
  if not buf:start=seg.get("start",0)
  speaker=sp
  if m:raw=raw[m.end():]
  buf=(buf+" "+raw).strip()
  while True:
   m=re.search(r"[.!?](?=\s|$)",buf)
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
WORDS={w:i for i,w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS={w:10*i for i,w in enumerate("zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()) if i>=2}
def spoken(s):
 s=s.replace("’","'").replace("−","-")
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
TAIL=r"(?=\s*(?:$|[.,;!?]|\bat\b|\bhere\b|\btonight\b|\btoday\b|\bagainst\b|\bup against\b|\bon the road\b|\bin\b|\bfor\b|\bto beat\b|\bbecause\b|\bpoints?\b|\bas well\b|\bto cover\b|\bon (?:Sunday|Monday|Thursday|Friday|Saturday|Tuesday|Wednesday)\b|\band the (?:over|under)\b|\(-|\(\+))"
RECAP_FRAME=re.compile(r"^(?:(?:so|now|okay)[, ]+)?(?:here (?:are|were)|let's recap|recapping|looking back at|a recap of).{0,100}\b(?:yesterday|last (?:week|night|game))\b",re.I)
# Recommendations need not contain the words "official pick". Still require an
# explicit market and original line; broad opinions remain private review leads.
CONVERSATIONAL_CUE=re.compile(r"^(?:(?:so|but|and|again)[, ]+)*(?:i(?:'m| am) going to (?:take|play|lay|bet)|we(?:'re| are) going to (?:take|play|lay|bet)|i want to (?:play|bet|take)|we(?:'re| are) good to (?:play|bet|take)|i like|i love|we like|we love)\s+(?:the\s+)?",re.I)
TOTAL_FIRST_CUE=re.compile(r"^(?:(?:so|and|but)[, ]+)*(?:we(?:'re| are) going|i(?:'m| am) playing|i(?:'m| am) taking|i want to play)\s+(?:the\s+)?(over|under)\s+",re.I)
TAKE_AGAINST_CUE=re.compile(r"^i(?:'m| am) going to go against the[, ]+quote[, ]+professional money here and take\s+(?:the\s+)?",re.I)
RECOMMENDATION_BLOCK=re.compile(r"\b(?:not (?:a bet|a play|playing|betting|taking)|pass(?:ing)? on|stay away|too expensive|too much|not going to|no bet|would have|in the contest|contest lines|recap|last season)\b",re.I)
def conversational_declarations(episode,rows):
 # Run only in forward-looking betting episodes. Reaction-only and season
 # futures discussions are not current recommendations.
 title=episode.get("title","")
 if re.search(r"\b(?:reactions?|recap|midseason awards)\b",title,re.I):return []
 if not re.search(r"\b(?:bets?|picks?|betting|predictions)\b",title,re.I):return []
 out=[]
 for i,(stamp,original) in enumerate(rows):
  raw=original.strip().replace("’","'")
  if BLOCK.search(raw) or RECOMMENDATION_BLOCK.search(raw):continue
  if i>0 and RECAP_FRAME.search(rows[i-1][1].strip()):continue
  if i+1<len(rows) and (CONDITIONAL.search(rows[i+1][1].strip()) or RECOMMENDATION_BLOCK.search(rows[i+1][1].strip())):continue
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
 if ep.get("source")!="Kickoff with Boomer and Valenti" or not re.search(r"\bWeek\s+\d+\b",ep.get("title",""),re.I) or not re.search(r"\bpicks\b",ep.get("title",""),re.I):return []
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

def declarations(episode):
 if not completed(episode):return []
 found=[]
 rows=list(sentences(episode.get("segments",[])))
 for i,(stamp,original) in enumerate(rows):
  raw=original.strip().replace("’","'")
  cue=CUE.match(raw)
  if not cue or BLOCK.search(raw):continue
  if i>0 and RECAP_FRAME.search(rows[i-1][1].strip()):continue
  if i+1<len(rows) and CONDITIONAL.search(rows[i+1][1].strip()):continue
  context=" ".join(x[1] for x in rows[max(0,i-3):i+3])[:1500]
  body=spoken(raw[cue.end():]).strip()
  body=re.sub(r"^(?:the\s+)","",body,flags=re.I)
  if re.search(r"\b(?:laying|lay)\s*$",cue[0],re.I):
   body=re.sub(r"^the\s+(?=\d)","",body,flags=re.I)
   if re.match(r"\d",body):body="laying "+body
  body=re.sub(r"\bhere(?=\s+at\s+(?:plus|minus|[+-]))","",body,flags=re.I)
  body=re.sub(r"\s+"," ",body).strip()
  # An explicit signed line or direction is mandatory; don't infer puck line sign.
  candidates=[]
  for market,pat in [
   ("team total",rf"^({TEAM})\s+team total\s+(over|under)\s+({NUM}){TAIL}"),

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
   elif market!="moneyline":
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
 if episode.get("source")=="The Daily Juice":
  found.extend(closing_declarations(episode,rows))
  found.extend(weekend_card_declarations(episode))
 if episode.get("source")=="Sharp or Square":
  found.extend(contest_card_declarations(episode))
 if episode.get("source")=="Kickoff with Boomer and Valenti":
  found.extend(boomer_declarations(episode))
 if episode.get("source") in SOURCES:
  found.extend(conversational_declarations(episode,rows))
 return found
# Explicit current-day closing card; do not treat analysis, ads, or historical recaps as cards.
REPEATED_CARD_FRAME=re.compile(r"\bonce again[, ]+we(?:\'re| are) (?:going and playing|playing|taking)\b",re.I)
CARD_FRAME=re.compile(r"\b(?:once again[, ]+we(?:\'re| are) (?:going and playing|playing|taking)|our plays(?: for (?:us|today|tonight))?|plays for us(?: coming up here)?(?: today| tonight)?|our picks for (?:today|tonight))\b",re.I)
CARD_END=re.compile(r"\b(?:my name is|you guys can follow|every morning|sign up|promo code|i will talk|i'll talk|you can follow|i like road dogs|we will talk|it is the daily juice)\b",re.I)
CARD_PREFIX=re.compile(r"^(?:(?:and|so|once again|on a (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)|today|for today|coming up here)[, :]+|(?:we(?:'re| are) (?:taking|going with|going|playing|dropping)|we (?:have|got)|we've got|i(?:'m| am) (?:taking|playing)|the)\s+)+",re.I)
# The publisher sometimes punctuates a single closing card as separate fragments.
# Recover explicit full-game lines from the original speech, not inferred bets.
WEEKEND_CARD_FRAME=re.compile(r"\b(?:plays for today|(?:the|our) plays for today|so we(?:'re| are) playing today|our (?:three|four|five|\d+) college football (?:games|plays|bets) are|for our polymarket pick of the day today)\b",re.I)
WEEKEND_CARD_STOP=re.compile(r"\b(?:i will talk|i'll talk|we will talk|my name is|you guys can follow|that takes us|a reminder that|a reminder|sign up|promo code|for our discord)\b",re.I)
CARD_SKIP=re.compile(r"\b(?:hedge|futures?|last season|last week|not a play|sorry|rather|correction|i guess|if|maybe|would|could|first half|second half|quarter|period|teas(?:er|ing|e)|parlay|alternate)\b",re.I)
WEEKEND_PREFIX=re.compile(r"^(?:(?:on a (?:Saturday|Sunday)|today|and|so|the|we(?:'re| are) (?:going with|going|playing|taking)|for today)[, ]+)+",re.I)
# A final contest card is a published prediction, not proof of a personal wager.
# Only use forward-looking final-bets episodes and explicit signed spreads.
CONTEST_FRAME=re.compile(r"\b(?:our final five|our picks are going to be)\b",re.I)
CONTEST_END=re.compile(r"\b(?:give me your biggest bets|that's our show|that is our show|we will be back|we'll be back|those are our final five|our instant reactions)\b",re.I)
CONTEST_PREFIX=re.compile(r"^(?:(?:and|then|the|again)[, ]+|(?:i think we(?:'re| are) doing|i guess we(?:'re| are) doing|we(?:'re| are) (?:on|doing|going to go with|going with)|we will go with)\s+)+",re.I)
def contest_card_declarations(ep):
 if ep.get("source")!="Sharp or Square" or not re.search(r"\bFINAL NFL\b.*\bBets\b",ep.get("title",""),re.I):return []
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
 # Narrow initial expansion to explicitly framed forward-looking Daily Juice cards.
 if ep.get("source")!="The Daily Juice" or not re.search(r"\b(?:Saturday|Sunday)\b",ep.get("title",""),re.I):return []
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
 frames=[m for m in WEEKEND_CARD_FRAME.finditer(text) if stamp(m.start())>=end*.6]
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
  if not raw or BLOCK.search(raw) or CARD_SKIP.search(raw):continue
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
  if BLOCK.search(raw):break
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
# Contextual second pass over complete transcripts. An explicit announcement
# is required; the broader lead detector is not itself evidence of a selection.
CONTEXT_REVIEW_REVISION=1
CONTEXT_CARD=re.compile(r"\b(?:once again[, ]+(?:the )?plays for today|(?:the|our) plays for today|plays for today|our picks for today)\b",re.I)
CONTEXT_CUE=re.compile(r"^(?:(?:so|and|but|now|again)[, ]+)*(?:let's go with|let's take|i(?:'m| am) going to (?:go ahead and )?(?:play|take)|we(?:'re| are) going to (?:go ahead and )?(?:play|take|go)|we(?:'re| are) going|we can go)\s+(?:the\s+)?",re.I)
CONTEXT_END=re.compile(r"\b(?:my name is|i will talk|i'll talk|you guys can follow|a reminder|sign up|promo code|the daily juice podcast is being brought|for our discord)\b",re.I)
CONTEXT_UNSUPPORTED=re.compile(r"\b(?:hedge|futures?|same.game|first.half|second.half|quarter|period|teas(?:er|ed|ing|e)|parlay|player prop|rebounds?|assists?|touchdown pass|passing yards|rushing yards|receiving yards|shots on goal|regulation|alternate)\b",re.I)
CONTEXT_PREFIX=re.compile(r"^(?:(?:and|so|the)[, ]+|(?:we(?:'re| are) going(?: to go)?(?: with)?|we(?:'re| are) playing)\s+(?:the\s+)?)+",re.I)
def context_body(raw,stamp,context):
 # Keep literal evidence; normalize only market grammar and spoken numbers.
 if not raw or len(raw)>420 or BLOCK.search(raw) or RECOMMENDATION_BLOCK.search(raw) or CONTEXT_UNSUPPORTED.search(raw):return []
 if re.search(r"\b(?:sorry|rather|correction|not a bet|not a play|scratch that|take that back|not betting|don't bet|last season)\b",raw,re.I):return []
 body=spoken(CONTEXT_PREFIX.sub("",raw.strip(" ,.;:"))).strip()
 body=re.sub(r"\b(?:catching|getting)\s+(?=\d)","plus ",body,flags=re.I)
 body=re.sub(r"\b(?:lay in|layin)\s+(?=\d)","laying ",body,flags=re.I)
 body=re.sub(r"\bare going\s+(?=(?:over|under)\b)","",body,flags=re.I)
 # Totals declared direction-first, including a repeated direction/line.
 # Do not infer a total from one team, a score, or an unnamed matchup.
 sep=r"(?:\s*,\s*|\s+(?:and|versus|vs\.?|against|in|at)\s+)"
 prefix=re.match(rf"^(over|under)\s+({NUM})\s+(?:for\s+)?({TEAM}){sep}({TEAM})(?=\s*(?:$|[.!?]|at\s+(?:minus|plus|[+-])|tonight\b|today\b|in the (?:NFL|NHL|NBA|MLB)\b|for our\b))",body,re.I)
 repeated=re.match(rf"^(over|under)\s+({TEAM}){sep}({TEAM})\s*\.?\s+(over|under)\s+({NUM}){TAIL}",body,re.I)
 pair_repeat=re.match(rf"^({TEAM}){sep}({TEAM})\s+(over|under)\s+({NUM}){TAIL}",body,re.I)
 if prefix:
  direction,line,a,b=prefix.groups();body=f"{a} vs {b} {direction} {line}"+body[prefix.end():]
 elif repeated:
  direction,a,b,direction2,line=repeated.groups()
  if direction.lower()!=direction2.lower():return []
  body=f"{a} vs {b} {direction} {line}"+body[repeated.end():]
 elif pair_repeat:
  a,b,direction,line=pair_repeat.groups();body=f"{a} vs {b} {direction} {line}"+body[pair_repeat.end():]
 parsed=declarations({"complete":True,"segments":[{"start":stamp,"text":"Give me "+body.rstrip(".")+"."}]})
 result=[]
 for c in parsed:
  if c["market"] not in ("spreads","totals","moneyline"):continue
  if c["market"]=="totals" and not c.get("opponentAlias"):continue
  # An explicit price/stake from the same clause may be retained. Do not
  # associate a number from another sentence with the selection.
  c.update(quotation=raw[:240],context=context[:1500],contextualEvidence=True)
  result.append(c)
 return result
def contextual_declarations(ep):
 if not completed(ep) or ep.get("source") not in SOURCES:return []
 title=ep.get("title","")
 if not re.search(r"\b(?:bets?|picks?|betting|predictions)\b",title,re.I) or re.search(r"\b(?:reactions?|recap|midseason awards)\b",title,re.I):return []
 # Do not infer the speaker of an anonymous two-host prediction. The dedicated
 # matchup/contest parsers handle those separately.
 if ep.get("source")=="Kickoff with Boomer and Valenti":return []
 rows=list(sentences(ep.get("segments",[])))
 out=[]
 for i,(stamp,raw) in enumerate(rows):
  cue=CONTEXT_CUE.match(raw)
  if not cue or BLOCK.search(raw) or CONTEXT_UNSUPPORTED.search(raw):continue
  if i and RECAP_FRAME.search(rows[i-1][1].strip()):continue
  if i+1<len(rows) and (CONDITIONAL.search(rows[i+1][1].strip()) or RECOMMENDATION_BLOCK.search(rows[i+1][1].strip())):continue
  # The original clause (not a fabricated "Give me" prefix) is the evidence.
  nearby=" ".join(s for _,s in rows[max(0,i-3):i+3])
  for c in context_body(raw[cue.end():],stamp,nearby):
   c["quotation"]=raw[:240];out.append(c)
 # Daily Juice is a single-presenter card, even when automated diarization
 # introduces different speaker numbers. Rejoin its closing recap only.
 if ep.get("source")!="The Daily Juice":return out
 pieces=[];offsets=[];n=0
 for seg in ep.get("segments",[]):
  raw=re.sub(r"^Speaker\s+\d+:\s*","",str(seg.get("text","")),flags=re.I).strip().replace("’","'")
  if raw:offsets.append((n,float(seg.get("start",0))));pieces.append(raw);n+=len(raw)+1
 if not offsets:return out
 joined=" ".join(pieces)
 def timestamp(pos):return max(0,int(next((s for off,s in reversed(offsets) if off<=pos),0)))
 frames=[m for m in CONTEXT_CARD.finditer(joined) if timestamp(m.start())>=offsets[-1][1]*.55]
 if not frames:return out
 frame=frames[-1];start=frame.end();card=joined[start:start+900]
 stop=CONTEXT_END.search(card)
 if stop:card=card[:stop.start()]
 # Mixed teasers/partial markets need a separate market-aware reviewer. A
 # segment cannot be silently transformed into a standalone full-game wager.
 if CONTEXT_UNSUPPORTED.search(card) or re.search(r"\b(?:sorry|rather|correction|scratch that|take that back)\b",card,re.I):return out
 for m in re.finditer(r"[^,;]+?(?:[.!?](?=\s|$)|(?=[,;])|$)",card):
  raw=m.group(0).strip(" ,;.")
  if not raw:continue
  out.extend(context_body(raw,timestamp(start+m.start()),card))
 return out

def contextual_receipt(ep,leads,candidates):
 # A receipt records attempted review, not a claim of complete coverage.
 # Every unmatched window remains open for later improvements or review.
 seconds=[c["seconds"] for c in candidates if c.get("contextualEvidence")]
 windows=[]
 for lead in leads:
  lo=lead.get("startSeconds");hi=lead.get("endSeconds")
  if hi is None:
   segs=ep.get("segments",[])
   hi=segs[lead["endIndex"]].get("start") if segs else None
  hits=sum(1 for s in seconds if lo is not None and hi is not None and lo<=s<=hi+5)
  windows.append({"startIndex":lead["startIndex"],"endIndex":lead["endIndex"],"contextualCandidates":hits,"status":"candidate_requires_verification" if hits else "context_review_open"})
 return {"revision":CONTEXT_REVIEW_REVISION,"status":"partial_context_review","windows":windows,"candidate_count":len(seconds)}

def review_window(day,now):
 today=now.astimezone(ET).date()
 return (today-dt.timedelta(days=59)).isoformat()<=day<=today.isoformat()
def scoreboard_url(sport,day):
 params={"dates":day.strftime("%Y%m%d"),"limit":500}
 if sport=="NCAAF":params["groups"]=80
 elif sport=="NCAAB":params["groups"]=50
 return "https://site.api.espn.com/apis/site/v2/sports/"+LEAGUES[sport]+"/scoreboard?"+urllib.parse.urlencode(params)
def checked_schedule_payload(payload):
 # A successful HTTP request is not proof of a complete schedule.
 if not isinstance(payload,dict) or not isinstance(payload.get("events"),list):
  raise ValueError("schedule_response_missing_events")
 rows=payload["events"]
 if len(rows)>=500:raise ValueError("schedule_response_at_limit")
 if any(not isinstance(e,dict) or not e.get("id") or not isinstance(e.get("competitions"),list) or not e["competitions"] for e in rows):
  raise ValueError("schedule_event_identity_missing")
 return rows

def schedule_identity(event):
 # Ignore score/status updates, but never silently accept inconsistent event
 # time or participants when the same event appears on adjacent dates.
 result=[]
 for c in event.get("competitions",[]):
  start=iso(c.get("date") or event["date"])
  if start.tzinfo is None:raise ValueError("schedule_time_missing_timezone")
  teams=c.get("competitors",[])
  if len(teams)!=2:raise ValueError("schedule_participants_incomplete")
  names=tuple(sorted(norm(x["team"].get("displayName") or "") for x in teams))
  if not all(names) or names[0]==names[1]:raise ValueError("schedule_participants_invalid")
  result.append((start.astimezone(UTC).isoformat(),names))
 return tuple(sorted(result))

def schedule(sport,day):
 url=scoreboard_url(sport,day)
 req=urllib.request.Request(url,headers={"User-Agent":"SignalResearch/1.0"})
 with urllib.request.urlopen(req,timeout=12) as res:
  raw=res.read(12*1024*1024+1)
  if len(raw)>12*1024*1024:raise ValueError("schedule too large")
 return checked_schedule_payload(json.loads(raw)),url
def team_aliases(team):
 names={norm(team.get(k,"")) for k in ("displayName","shortDisplayName","name","abbreviation","location")}-{""}
 full=norm(team.get("displayName",""))
 for actual,nickname in (("jacksonvillejaguars","jags"),("tennesseevolunteers","vols"),("tampabaybuccaneers","bucs"),("floridastateseminoles","noles"),("newenglandpatriots","pats"),("northcarolinatarheels","unc"),("northcarolinastatewolfpack","ncstate")):
  if full==actual:names.add(nickname)
 if full=="sanfrancisco49ers":names.add("niners")
 if full=="cincinnatibengals":names.add("cincy")
 if full=="lasvegasraiders":names.add("vegas")
 if full=="montrealcanadiens":names.update(("habs","canadians"))
 if full=="philadelphia76ers":names.update(("sixers","philly"))
 if full in ("philadelphiaflyers","philadelphiaeagles","philadelphiaphillies"):names.add("philly")
 if full=="losangeleschargers":names.add("bolts")
 if full=="arizonacardinals":names.add("cards")
 if full=="indianapoliscolts":names.add("indy")
 if full=="newyorkgiants":names.add("newyorkfootballgiants")
 if full=="pittsburghpanthers":names.update(("pitt","pit"))
 if full=="illinoisfightingillini":names.add("illini")
 if full in ("northcarolinastatewolfpack","ncstatewolfpack"):names.update(("ncstate","northcarolinastate","wolfpack"))
 return names
def title_sports(title):
 patterns={"NFL":r"\bNFL\b|(?:Monday|Thursday|Sunday) Night Football","NCAAF":r"\b(?:NCAAF|CFB|college football|NCAA football|Army vs Navy)\b","NBA":r"\bNBA\b","NCAAB":r"\b(?:NCAAB|college basketball|NCAA basketball)\b","NHL":r"\bNHL\b","MLB":r"\bMLB\b|World Series"}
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
 # "against the professional money" is not a matchup opponent.
 quote=re.sub(r"\bgo against the[, ]+quote[, ]+professional money here and take\b","take",quote,flags=re.I)
 m=re.search(r"\b(?:up against|against|versus|vs\.?)\s+(?:the\s+)?(.+)",quote,re.I)
 if not m:return True
 fragment=m[1].strip()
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
MATCHUP_REVISION=1
WEEKDAYS=("monday","tuesday","wednesday","thursday","friday","saturday","sunday")
def declared_days(c,published):
 quote=c.get("quotation","")
 day=published.astimezone(ET).date()
 days=set()
 for m in re.finditer(r"\b(?:on|for|coming up on)\s+(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b",quote,re.I):
  days.add(day+dt.timedelta(days=(WEEKDAYS.index(m[1].lower())-day.weekday())%7))
 if re.search(r"\btomorrow\b",quote,re.I):days.add(day+dt.timedelta(days=1))
 if re.search(r"\b(?:today|tonight)\b",quote,re.I):days.add(day)
 # Do not use episode titles or distant context to choose the game date.
 return days

def day_hint(c,published):
 days=declared_days(c,published)
 return next(iter(days)) if len(days)==1 else None

def verified_alias(candidate):
 alias=candidate.get("alias","")
 # Remove a transcription filler only when the original declaration proves
 # exactly where it came from. Never fuzzy-match a number or opponent.
 if re.match(r"^it\s+",alias,re.I) and re.search(r"\b(?:lay|take|play)\s+it\s+"+re.escape(alias[3:])+r"\b",candidate.get("quotation",""),re.I):
  return alias[3:]
 return alias

def match(candidate,events,now,published,audit=None):
 counts={}
 def count(reason):counts[reason]=counts.get(reason,0)+1
 def finish(result,reason):
  if audit is not None:
   audit.update({"revision":MATCHUP_REVISION,"status":"verified" if result else "unresolved","reason":reason,"rejection_counts":counts})
   if result:
    sport,event,team,opponent,start,url=result
    audit.update({"provider":"ESPN scoreboard","sport":sport,"event_id":event,"game_date_et":start.astimezone(ET).date().isoformat(),"start_time":start.isoformat(),"team":team,"opponent":opponent,"schedule_url":url})
  return result
 if published.tzinfo is None:return finish(None,"publication_time_missing_timezone")
 stated=declared_days(candidate,published)
 if len(stated)>1:return finish(None,"conflicting_declared_game_dates")
 if candidate.get("targetDay") and stated and candidate["targetDay"] not in stated:return finish(None,"conflicting_declared_game_dates")
 effective_target=candidate.get("targetDay") or (next(iter(stated)) if stated else None)
 matches=[]
 alias=verified_alias(candidate)
 for sport,e,url in events:
  if candidate.get("sportConstraint") and sport not in candidate["sportConstraint"]:continue
  for comp in e.get("competitions",[]):
   try:
    start=iso(comp.get("date") or e["date"])
    teams=comp["competitors"]
    if len(teams)!=2 or not e.get("id"):count("invalid_event_identity");continue
    for i,x in enumerate(teams):
     team=x["team"];other=teams[1-i]["team"]
     if norm(alias) not in team_aliases(team) and not fuzzy_alias(dict(candidate,alias=alias),team,sport):continue
     if not start.tzinfo:count("missing_event_timezone");continue
     if not published<start<=published+dt.timedelta(days=8):count("outside_pregame_window");continue
     date=start.astimezone(ET).date()
     if effective_target and date!=effective_target:count("wrong_declared_date");continue
     if candidate.get("latestDay") and date>candidate["latestDay"]:count("outside_source_game_window");continue
     if candidate.get("sameDay") and date!=published.astimezone(ET).date():count("wrong_eastern_day");continue
     status=comp.get("status",e.get("status",{})).get("type",{})
     name=str(status.get("name","")).upper()
     if status.get("state") not in ("pre","in","post") or any(s in name for s in ("CANCEL","POSTPON","SUSPEND","ABANDON","DELAY","FORFEIT")):
      count("event_not_eligible");continue
     if candidate.get("opponentAlias") and norm(candidate["opponentAlias"]) not in team_aliases(other):count("explicit_opponent_mismatch");continue
     if not opponent_compatible(candidate,other):count("quoted_opponent_mismatch");continue
     if candidate.get("requirePair") and not candidate.get("opponentAlias"):
      if not alias_in_text(other,candidate.get("pairContext",""),3):count("missing_pair_context");continue
     if candidate.get("cardEvidence") and not candidate.get("opponentAlias"):
      if not alias_in_text(other,candidate.get("cardContext",""),3):count("missing_card_opponent");continue
     if candidate.get("requireContext") and not candidate.get("sportConstraint") and not candidate.get("opponentAlias"):
      if norm(alias)!=norm(team.get("displayName","")) and not alias_in_text(other,candidate.get("pairContext",candidate.get("context","")),3):
       count("missing_cross_league_context");continue
     if not team.get("displayName") or not other.get("displayName") or norm(team["displayName"])==norm(other["displayName"]):
      count("invalid_event_identity");continue
     matches.append((sport,str(e["id"]),team["displayName"],other["displayName"],start,url))
   except (KeyError,TypeError,ValueError,AttributeError):count("invalid_event_identity");continue
 if len(matches)==1:return finish(matches[0],"unique_independent_match")
 if len(matches)>1:return finish(None,"ambiguous_event_identity")
 if not counts:return finish(None,"team_not_found_in_eligible_leagues")
 return finish(None,next(iter(counts)) if len(counts)==1 else "no_unique_context_supported_event")
def semantic(p):
 market=str(p.get("market","")).lower()
 market={"spread":"spreads","total":"totals","h2h":"moneyline"}.get(market,market)
 team,opp=norm(p.get("team","")),norm(p.get("opponent",""))
 if market=="totals":team,opp=sorted((team,opp))
 return (p.get("source"),p.get("gameDate") or p.get("date"),p.get("sport"),team,opp,market,p.get("direction"),p.get("line"))
CONFLICT_REVISION=1
def matchup_market(p):
 k=semantic(p)
 return (k[0],k[1],k[2],tuple(sorted(k[3:5])),k[5])
def collision(a,b):
 # Independent sources may disagree. Team totals are distinct by team.
 ka,kb=semantic(a),semantic(b)
 if matchup_market(a)!=matchup_market(b):return None
 if ka[5]=="team total" and ka[3]!=kb[3]:return None
 if ka==kb:return "repeat"
 if a.get("handicapper") and b.get("handicapper") and a["handicapper"]!=b["handicapper"]:return None
 return "conflict"
def reconcile_calls(calls,prior):
 accepted=[];conflicts=[];repeats=[]
 for c in calls:
  same=next((x for x in prior if collision(c,x)=="repeat"),None)
  if same:
   repeats.append({"selectionId":same["id"],"candidateId":c["id"],"timestamp":c.get("timestamp"),"reason":"repeat_existing_selection"});continue
  opposing=next((x for x in prior if collision(c,x)=="conflict"),None)
  if opposing:
   conflicts.append(dict(c,reason="changed_line_or_side_existing_selection",existingSelectionId=opposing["id"]));continue
  peers=[x for x in calls if x is not c and collision(c,x)=="conflict"]
  if peers:
   conflicts.append(dict(c,reason="conflicting_unattributed_episode_declarations"));continue
  if any(collision(c,x)=="repeat" for x in accepted):continue
  accepted.append(c)
 return accepted,conflicts,repeats
def equivalent(a,b):
 ka,kb=semantic(a),semantic(b)
 if ka==kb:return True
 # Compare stable event identity when present, preserving side and market.
 if not a.get("eventId") or a.get("eventId")!=b.get("eventId"):return False
 return ka[:3]==kb[:3] and ka[3:]==kb[3:]
def merge(data,episode,calls,now):
 source=episode["source"];day=episode["date"];guid=episode["guid"]
 if source not in SOURCES or not review_window(day,now):return False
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
 new={"source":source,"date":day,"guid":guid,"publishedAt":episode["publishedAt"],"title":episode["title"],"url":episode["sourceUrl"],"status":"Explicit declarations published · full episode review pending","summary":"Explicit, schedule-matched selections. Additional or ambiguous selections remain under review.","calls":unique}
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
def main(root,transcript_root,queue_path):
 root=pathlib.Path(root);queue_path=pathlib.Path(queue_path);now=dt.datetime.now(UTC)
 data=json.loads((root/"data.json").read_text(encoding="utf-8"))
 queue=json.loads(queue_path.read_text(encoding="utf-8")) if queue_path.exists() else {}
 changed=False;cache={};evaluated=0;new_count=0;candidate_count=0
 paths=list(pathlib.Path(transcript_root).glob("*.json"))
 episodes=[(path,normalize_episode(json.loads(path.read_text(encoding="utf-8")))) for path in paths]
 for path,ep in sorted(episodes,key=lambda pair:pair[1].get("publishedAt",""),reverse=True):
  guid=ep.get("guid")
  if not guid or ep.get("source") not in SOURCES or not completed(ep) or not ep.get("date"):continue
  # Keep every complete episode in the queue for contextual review, including zero matches.
  version=ep.get("transcribedAt")
  active=review_window(ep["date"],now)
  if not active:
   if guid in queue:queue[guid]["activeBackfill"]=False
   continue
  prior=queue.get(guid,{})
  existing_ids={p.get("id") for p in data.get("history",[])+data.get("pendingPicks",[])}
  due=prior.get("retryAfter")
  retry_due=bool(prior.get("unresolvedCandidates") and due and iso(due)<=now)
  # Re-evaluate only episodes affected by the newly supported repeated-card phrase.
  repeated_card=ep["source"]=="The Daily Juice" and any(REPEATED_CARD_FRAME.search(raw) for _,raw in sentences(ep.get("segments",[])))
  conversational=conversational_declarations(ep,list(sentences(ep.get("segments",[]))))
  conversational_due=bool(conversational) and prior.get("conversationalRevision")!=1
  weekend_card=weekend_card_declarations(ep)
  weekend_due=bool(weekend_card) and prior.get("weekendCardRevision")!=1
  contest_card=contest_card_declarations(ep)
  contest_due=bool(contest_card) and prior.get("contestCardRevision")!=1
  boomer=boomer_declarations(ep)
  boomer_due=bool(boomer) and prior.get("boomerPredictionRevision")!=2
  contextual=contextual_declarations(ep)
  contextual_due=bool(contextual) and prior.get("contextReviewRevision")!=CONTEXT_REVIEW_REVISION
  matchup_due=bool(prior.get("unresolvedCandidates") or prior.get("scheduleErrors")) and prior.get("matchupRevision")!=MATCHUP_REVISION
  conflict_due=bool(prior.get("conflictingCandidates") or prior.get("unresolvedCandidates")) and prior.get("conflictRevision")!=CONFLICT_REVISION
  parser_due=(repeated_card and prior.get("repeatedCardRevision")!=1) or conversational_due or weekend_due or contest_due or boomer_due or contextual_due or matchup_due or conflict_due
  if not contextual_due and prior.get("transcriptVersion")==version and prior.get("contextReviewRevision")!=CONTEXT_REVIEW_REVISION:
   prior["contextReviewRevision"]=CONTEXT_REVIEW_REVISION
   prior["contextualReview"]=contextual_receipt(ep,review_leads(ep),contextual)
  if prior.get("candidateVersion")==9 and prior.get("transcriptVersion")==version and prior.get("evaluationComplete") and not retry_due and not parser_due and set(prior.get("autoVerifiedIds",[]))<=existing_ids:
   prior["activeBackfill"]=True
   continue
  evaluated+=1
  item={"source":ep["source"],"date":ep["date"],"title":ep["title"],"transcriptId":path.stem,"transcriptVersion":version,"state":"full_review_required","autoPrepared":0,"reviewedAt":None}
  item["candidateVersion"]=9
  item["matchupRevision"]=MATCHUP_REVISION
  item["conflictRevision"]=CONFLICT_REVISION
  item["matchupVerification"]={"verified":0,"unresolved":0,"reasons":{},"receipts":[]}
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
  item["contextReviewRevision"]=CONTEXT_REVIEW_REVISION
  item["contextualReview"]=contextual_receipt(ep,item["reviewLeads"],contextual)
  item["declarations"]=declarations(ep)+contextual
  item["explicitCandidates"]=len(item["declarations"])
  queue[guid]=item
  candidates=item["declarations"]
  item["explicitCandidates"]=len(candidates)
  candidate_count+=len(candidates)
  if not candidates:
   item["evaluationComplete"]=True;continue
  if ep["source"]=="Kickoff with Boomer and Valenti" and not re.search(r"\b(?:picks|best bets|predictions)\b",ep.get("title",""),re.I):
   item["blocker"]="Dedicated picks episode required";item["evaluationComplete"]=True;continue
  # Search all relevant leagues, so an ambiguous team name never silently selects a sport.
  # NFL-specific episode titles constrain to NFL only when the title contains no other league.
  sports=list(LEAGUES)
  title=ep.get("title","")
  title_hint=title_sports(title)
  constraint=sorted(title_hint) if len(title_hint)==1 else []
  if ep["source"]!="The Daily Juice" and title_hint=={"NFL"}:constraint=["NFL"]
  if ep["source"]!="The Daily Juice" and constraint:
   sports=sorted(set(constraint)|{s for c in candidates for s in title_sports(c.get("quotation",""))})
  preview=ep["source"]=="The Daily Juice" and bool(re.search(r"\b(?:Thanksgiving|Black Friday|preview)\b",title,re.I))
  events=[];failures=[];event_keys={};coverage={}
  for sport in sports:
   days=(4 if preview else 1) if ep["source"]=="The Daily Juice" else 8
   # A local evening event may be indexed under the following UTC date.
   # match() still requires the exact Eastern day and unique event.
   if ep["source"]=="The Daily Juice":
    pub=iso(ep["publishedAt"])
    stated=[day_hint(c,pub) for c in candidates]
    days=max([days]+[(d-pub.astimezone(ET).date()).days+1 for d in stated if d is not None])
   days+=1
   for offset in range(days):
    day=dt.date.fromisoformat(ep["date"])+dt.timedelta(days=offset)
    key=(sport,day)
    try:
     if key not in cache:cache[key]=schedule(sport,day)
     rows,url=cache[key]
     coverage[sport]=coverage.get(sport,0)+len(rows)
     for e in rows:
      event_key=(sport,str(e.get("id")))
      fingerprint=schedule_identity(e)
      if event_key in event_keys:
       if event_keys[event_key]!=fingerprint:raise ValueError("conflicting_schedule_event_identity")
       continue
      event_keys[event_key]=fingerprint;events.append((sport,e,url))
    except Exception as ex:
     failures.append({"sport":sport,"date":day.isoformat(),"error":str(ex)[:160]})
  item["scheduleCoverage"]=coverage
  if failures:
   item["scheduleErrors"]=failures
   item["blocker"]="Independent schedule coverage incomplete"
   print("Schedule coverage incomplete",ep["source"],ep["date"],json.dumps(failures),flush=True)
   continue
  calls=[]
  item["evaluationComplete"]=True
  seen=set()
  transcript_rows=list(sentences(ep.get("segments",[])))
  for c in candidates:
   resolved=next((x for x in item["reviewResolutions"] if x.get("alias")==c["alias"] and x.get("seconds")==c["seconds"] and x.get("market")==c["market"] and x.get("line")==c["line"] and x.get("quotation")==c["quotation"]),None)
   if resolved or any(same_evidence_record(c,x,path.stem,version) for x in data.get("history",[])+data.get("pendingPicks",[])):
    item["existingMatches"]=item.get("existingMatches",0)+1
    continue
   reject=candidate_rejection(c)
   if reject:
    item.setdefault("rejectedCandidates",[]).append(dict(c,reason=reject));continue
   ck=candidate_key(c)
   # Deduplicate only identical declarations after resolution; a second
   # declaration with stronger context must have a chance to match.
   local=" ".join(s for stamp,s in transcript_rows if c["seconds"]-75<=stamp<=c["seconds"]+12)
   pair_context=local+" "+c.get("context","")
   alias_words=re.escape(c["alias"])
   if c.get("cardEvidence"):
    for idx,(stamp,sentence) in enumerate(transcript_rows):
     if re.search(r"\b"+alias_words+r"\b",sentence,re.I):
      pair_context+=" "+" ".join(s for _,s in transcript_rows[max(0,idx-1):idx+2])
   explicit=title_sports(c.get("quotation",""))
   candidate_constraint=sorted(explicit) if len(explicit)==1 else (constraint if ep["source"]!="The Daily Juice" else [])
   pub=iso(ep["publishedAt"])
   target=day_hint(c,pub)
   # Candidate-specific league can override a misleading episode title.
   # City-only names require a real opponent mention even with a league hint.
   opts=dict(c,cardContext=pair_context,pairContext=pair_context,localContext=local,context=c.get("context",""),sameDay=ep["source"]=="The Daily Juice",sportConstraint=candidate_constraint,requireContext=True,allowFuzzy=True,targetDay=target)
   if c.get("conversationalEvidence") or c.get("weekendCardEvidence") or c.get("contestCardEvidence") or c.get("contextualEvidence"):
    opts.update(requirePair=True,allowFuzzy=False)
   if c.get("contestCardEvidence"):
    opts.update(sportConstraint=["NFL"],latestDay=pub.astimezone(ET).date()+dt.timedelta(days=1))
   if c.get("boomerPredictionEvidence"):
    opts.update(sportConstraint=["NFL"],requirePair=True,allowFuzzy=False,latestDay=pub.astimezone(ET).date()+dt.timedelta(days=4))
   if c.get("weekendCardEvidence") and not explicit and len(title_hint)==1:
    opts["sportConstraint"]=sorted(title_hint)
   if ep["source"]=="The Daily Juice" and target and target!=pub.astimezone(ET).date():
    opts.update(sameDay=False,requirePair=True)
   verification={}
   result=match(opts,events,now,pub,verification)
   if not result and preview and not target and not declared_days(c,pub) and re.search(r"\b(?:Thanksgiving|Black Friday|Thursday|Friday|tomorrow)\b",local,re.I):
    result=match(dict(opts,sameDay=False,requirePair=True),events,now,pub,verification)
   report=item["matchupVerification"]
   report["verified" if result else "unresolved"]+=1
   reason=verification["reason"]
   report["reasons"][reason]=report["reasons"].get(reason,0)+1
   report["receipts"].append(dict(verification,seconds=c["seconds"],market=c["market"],line=c["line"],direction=c["direction"]))
   if not result:
    if ck not in seen:
     item.setdefault("unresolvedCandidates",[]).append(dict(c,reason=reason,verification=verification))
     seen.add(ck)
    else:item["duplicateCandidateCount"]=item.get("duplicateCandidateCount",0)+1
    continue
   # A successfully matched repeat resolves the equivalent unresolved declaration.
   item["unresolvedCandidates"]=[x for x in item.get("unresolvedCandidates",[]) if candidate_key(x)!=ck]
   seen.add(ck)
   sport,event,team,opp,start,url=result
   minute,second=divmod(c["seconds"],60)
   market=c["market"];line=c["line"];direction=c["direction"]
   if market in ("puck line","run line") and sport!=("NHL" if market=="puck line" else "MLB"):
    item.setdefault("unresolvedCandidates",[]).append(c);continue
   if market=="spreads" and sport in ("NHL","MLB"):
    if abs(line)!=1.5:
     item.setdefault("unresolvedCandidates",[]).append(c);continue
    market="puck line" if sport=="NHL" else "run line"
   if market=="totals":team,opp=sorted((team,opp))
   if market in ("totals","team total"):selection=f"{team} {'vs '+opp+' ' if market=='totals' else 'team total '}{direction.title()} {line:g}"
   elif market=="moneyline":selection=f"{team} moneyline"
   else:selection=f"{team} {line:+g}"
   key=hashlib.sha256(f"{ep['source']}|{sport}|{event}|{team}|{market}|{direction}|{line}".encode()).hexdigest()[:20]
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
   call={"id":"AUTO-"+key,"selection":selection,"source":ep["source"],"date":ep["date"],"episodeGuid":guid,"sport":sport,"market":market,"team":team,"opponent":opp,"line":line,"direction":direction,"gameDate":start.astimezone(ET).date().isoformat(),"startTime":start.isoformat(),"quotedPrice":c["quotedPrice"],"reportedUnits":c["reportedUnits"],"quotedBookmaker":None,"handicapper":None,"type":"Reported podcast selection","reason":None,"timestamp":f"{minute:02}:{second:02}","sourceUrl":ep["sourceUrl"],"supportingQuotation":" ".join(c["quotation"].split()[:20]),"scheduleUrl":url,"eventId":event,"transcriptId":path.stem,"transcriptVersion":version,"evidenceStatus":"Explicit transcript declaration; independent schedule match","provenance":str(ep.get("model") or "Transcript")+"; no inferred price, stake, speaker or reasoning"}
   if c.get("conversationalEvidence"):
    call["provenance"]+="; explicit conversational recommendation, not proof of a wager"
   if c.get("contestCardEvidence"):
    call["provenance"]+="; final published contest selection, not a reported personal wager"
    call["type"]="Published contest selection"
   if c.get("boomerPredictionEvidence"):
    call["provenance"]+="; matchup-header spread and explicit spoken prediction; speaker and wager unverified"
    call["type"]="Podcast matchup prediction"
   if c.get("contextualEvidence"):
    call["provenance"]+="; contextual second pass, explicit original market and independently matched event"
   canonical_prior=[]
   for old in data.get("history",[])+data.get("pendingPicks",[]):
    canonical=dict(old,team=aliases.get(norm(old.get("team","")),old.get("team")),opponent=aliases.get(norm(old.get("opponent","")),old.get("opponent")))
    if market in ("puck line","run line") and str(canonical.get("market","")).lower() in ("spread","spreads"):canonical["market"]=market
    canonical_prior.append(canonical)
   checked,conflicts,repeats=reconcile_calls([call],canonical_prior)
   calls.extend(checked)
   item.setdefault("conflictingCandidates",[]).extend(conflicts)
   item.setdefault("repeatLinks",[]).extend(repeats)
   item["existingMatches"]=item.get("existingMatches",0)+len(repeats)
  calls,conflicts,repeats=reconcile_calls(calls,[])
  item.setdefault("conflictingCandidates",[]).extend(conflicts)
  # Preserve known links across retries only while the original selection exists.
  previous_links=[x for x in prior.get("repeatLinks",[]) if x.get("selectionId") in existing_ids]
  item["repeatLinks"]=list({(x["selectionId"],x.get("timestamp")):x for x in previous_links+item.get("repeatLinks",[])}.values())
  if item.get("unresolvedCandidates") or item.get("conflictingCandidates"):item["retryAfter"]=(now+dt.timedelta(hours=24)).isoformat()
  if merge(data,ep,calls,now):
   changed=True;item["autoPrepared"]=len(calls);new_count+=len(calls)
   ids={p.get("id") for p in data.get("history",[])+data.get("pendingPicks",[])}
   item["autoVerifiedIds"]=[c["id"] for c in calls if c["id"] in ids]
 queue_path.parent.mkdir(parents=True,exist_ok=True)
 queue_path.write_text(json.dumps(queue,indent=2)+"\n",encoding="utf-8")
 if changed:write_snapshot(root,data)
 print("Immediate publication snapshot changed:",changed,"; complete episodes queued for review:",len(queue),"; evaluated:",evaluated,"; candidates:",candidate_count,"; new verified:",new_count,"; unresolved:",sum(len(x.get("unresolvedCandidates",[]))+len(x.get("conflictingCandidates",[])) for x in queue.values()),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
