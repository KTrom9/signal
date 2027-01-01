import unittest,importlib.util
from unittest.mock import patch
from pathlib import Path
def module(name,file):
 spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(file));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
g=module("grade","score-candidates.py")
p=module("podcast","transcribe-podcasts.py")
class PipelineTests(unittest.TestCase):
 def setUp(self):
  self.pick={"id":"a","gameDate":"2026-12-15","sport":"NBA","team":"AAA","opponent":"BBB","market":"spreads","line":-3}
  self.event={"id":"e","date":"2026-12-16T01:00:00Z","competitions":[{"status":{"type":{"completed":True,"state":"post","name":"STATUS_FINAL"}},"competitors":[{"team":{"abbreviation":"AAA"},"score":"100"},{"team":{"abbreviation":"BBB"},"score":"97"}]}]}
 def test_teaser_two_leg_grading(self):
  pick=dict(self.pick,market="same-game teaser",line=-2.5,direction="under",selection="AAA -2.5 & Under 197.5 (same-game teaser)")
  self.assertEqual(g.settle(pick,[self.event])["result"],"Win")
  self.assertEqual(g.settle(dict(pick,selection="AAA -2.5 & Under 196.5 (same-game teaser)"),[self.event])["result"],"Loss")
 def test_push(self):self.assertEqual(g.settle(self.pick,[self.event])["result"],"Push")
 def test_win_loss(self):
  self.assertEqual(g.settle(dict(self.pick,line=-2),[self.event])["result"],"Win")
  self.assertEqual(g.settle(dict(self.pick,line=-4),[self.event])["result"],"Loss")
 def test_inprogress(self):
  self.event["competitions"][0]["status"]["type"]["completed"]=False
  self.assertIsNone(g.settle(self.pick,[self.event]))
 def test_wrong_date_team_and_duplicate(self):
  self.assertIsNone(g.settle(dict(self.pick,gameDate="2026-12-14"),[self.event]))
  self.assertIsNone(g.settle(dict(self.pick,team="CCC"),[self.event]))
  self.assertIsNone(g.settle(self.pick,[self.event,self.event]))
 def test_total_and_market_guard(self):
  self.assertEqual(g.settle(dict(self.pick,market="Team total",direction="over",line=99),[self.event])["result"],"Win")
  self.assertIsNone(g.settle(dict(self.pick,market="First-half team total"),[self.event]))
 def test_all_sources(self):self.assertEqual(len(p.FEEDS),3)
 def test_release_window_priority(self):
  now=p.dt.datetime(2026,12,15,19,0,tzinfo=p.UTC)
  def row(src,date,stamp,priority=0):
   return {"source":src,"date":date,"publishedAt":stamp,"priority":priority}
  old=row("Kickoff with Boomer and Valenti","2026-12-11","2026-12-11T15:01:00+00:00")
  juice=row("The Daily Juice","2026-12-15","2026-12-15T06:31:00+00:00")
  sharp=row("Sharp or Square","2026-12-15","2026-12-15T18:12:00+00:00")
  self.assertIs(p.choose_next([old,juice,sharp],{"lastAttempt":{}},now,lambda r:False),sharp)
  newer=dict(sharp,source="New feed",registeredSource=True,publishedAt="2026-12-15T18:13:00+00:00")
  self.assertIs(p.choose_next([old,juice,sharp,newer],{"lastAttempt":{}},now,lambda r:False),newer)
  self.assertIs(p.choose_next([old,juice],{"lastAttempt":{}},now,lambda r:False),juice)
 def test_dedicated_backlog_before_discussion(self):
  now=p.dt.datetime(2026,12,15,19,0,tzinfo=p.UTC)
  self.assertTrue(p.dedicated_picks_title("NFL Week 10 Picks: Lions-Patriots"))
  self.assertTrue(p.dedicated_picks_title("Picks and Preview for Week 8"))
  self.assertFalse(p.dedicated_picks_title("Midseason Awards & Super Bowl Picks"))
  dedicated={"source":"Kickoff with Boomer and Valenti","date":"2026-12-10","publishedAt":"2026-12-10T15:00:00+00:00","priority":0}
  discussion=dict(dedicated,date="2026-12-11",publishedAt="2026-12-11T15:00:00+00:00",priority=1)
  fresh=dict(discussion,date="2026-12-15",publishedAt="2026-12-15T15:00:00+00:00")
  state={"lastAttempt":{}}
  self.assertIs(p.choose_next([discussion,dedicated],state,now,lambda r:False),dedicated)
  self.assertIs(p.choose_next([discussion,dedicated,fresh],state,now,lambda r:False),fresh)
 def test_publisher_word_segments(self):
  raw=b'{"segments":[{"speaker":0,"words":[{"start":1,"end":2,"text":"Hello"},{"start":2,"end":3,"text":"world"}]}]}'
  self.assertEqual(p.published_segments(raw),[{"start":1,"end":3,"text":"Hello world","speaker":0}])
 def test_vtt_segments(self):
  raw=b"WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nExample transcript\n\n00:00:04.000 --> 00:00:06.000\nNext segment\n"
  self.assertEqual(len(p.published_segments(raw)),2)
 def test_reject_nontranscript(self):
  self.assertEqual(p.published_segments(b"<html>Not found</html>"),[])

 q=module("immediate","publish-transcript.py")
 def test_immediate_explicit_only(self):
  ep={"model":"publisher transcript","complete":True,"segments":[{"start":12,"text":"Speaker 1: My pick is the Buffalo Bills minus 2.5 (-110)."},{"start":16,"text":"Speaker 1: That is the official selection."},{"start":18,"text":"Speaker 2: I might bet the Jets minus 3."},{"start":25,"text":"Speaker 1: Last week I bet the Bills minus 2.5."},{"start":30,"text":"Speaker 1: I took the Bears plus 3 if the weather improves."}]}
  self.assertEqual([(x["alias"],x["line"],x["quotedPrice"]) for x in self.q.declarations(ep)],[("Buffalo Bills",-2.5,-110)])
  self.assertEqual(self.q.declarations(dict(ep,complete=False)),[])
  self.assertEqual(len(self.q.declarations(dict(ep,model="faster-whisper"))),1)
  self.assertEqual(self.q.declarations({"model":"publisher transcript","complete":True,"segments":[{"start":1,"text":"My pick is the Bills minus 3. Only if the quarterback plays."}]}),[])
 def test_immediate_unique_match(self):
  now=self.q.iso("2026-12-15T20:00:00Z")
  e={"id":"1","competitions":[{"date":"2026-12-20T18:00:00Z","status":{"type":{"state":"pre"}},"competitors":[{"team":{"displayName":"Buffalo Bills","name":"Bills"}},{"team":{"displayName":"Chicago Bears","name":"Bears"}}]}]}
  events=[("NFL",e,"https://example.invalid")]
  c={"alias":"Buffalo Bills","line":-2.5}
  self.assertEqual(self.q.match(c,events,now,now)[2:4],("Buffalo Bills","Chicago Bears"))
  self.assertIsNone(self.q.match(c,events+events,now,now))
 def test_immediate_merge_preserves_records(self):
  now=self.q.iso("2026-12-15T20:00:00Z")
  prior={"source":"Sharp or Square","date":"2026-12-14","url":"https://example.invalid/old","calls":[{"selection":"old"}]}
  d={"episodes":[prior],"history":[{"id":"historical"}],"pendingPicks":[{"id":"pending"}]}
  ep={"source":"Sharp or Square","date":"2026-12-15","guid":"new","publishedAt":"2026-12-15T18:00:00Z","title":"NFL preview","sourceUrl":"https://example.invalid/new"}
  c={"id":"new-pick","source":"Sharp or Square","date":"2026-12-15","team":"Buffalo Bills","opponent":"Chicago Bears","market":"spreads","line":-2.5}
  self.assertTrue(self.q.merge(d,ep,[c,c],now))
  self.assertEqual(len(d["pendingPicks"]),2)
  self.assertEqual(d["history"],[{"id":"historical"}])
  self.assertEqual(d["episodeArchive"],[prior])
  self.assertFalse(self.q.merge(d,ep,[c],now))

 def test_registered_source_uses_generic_extractor_and_duplicate_guard(self):
  now=self.q.iso("2026-12-17T00:00:00Z")
  ep={"source":"Lucy Burdge","sourcePlatform":"X","registeredSource":True,"personality":"Lucy Burdge","date":"2026-12-16","guid":"x-status:2133233218803351898","publishedAt":"2026-12-16T16:10:07Z","title":"Wednesday Bets","sourceUrl":"https://x.com/LucilleBurdge/status/2133233218803351898"}
  declaration={"id":"stable-pick","source":"Lucy Burdge","date":ep["date"],"episodeGuid":ep["guid"],"sport":"NFL","market":"spreads","team":"Bills","opponent":"Jets","line":-2.5,"handicapper":"Lucy Burdge"}
  data={"episodes":[],"history":[],"pendingPicks":[]}
  self.assertTrue(self.q.registered_episode(ep))
  self.assertTrue(self.q.merge(data,ep,[declaration,declaration],now))
  self.assertEqual(len(data["pendingPicks"]),1)
  self.assertEqual(data["pendingPicks"][0]["handicapper"],"Lucy Burdge")
  self.assertFalse(self.q.merge(data,ep,[declaration],now))
  self.assertFalse(self.q.registered_episode(dict(ep,registeredSource=False)))

 def test_registered_explicit_sports_list_extracts_only_announced_lines(self):
  ep={"source":"Lucy Burdge","sourcePlatform":"X","registeredSource":True,"date":"2026-12-16","guid":"x-status:2133233218803351898","publishedAt":"2026-12-16T16:10:07Z","title":"Wednesday Bets","complete":True,"segments":[
   {"start":9.63,"text":"So time is of the essence because I'm melting here. I'm melting three NBA bets for today"},
   {"start":15.03,"text":"And they are all from draft Kings as I'm partnered with"},
   {"start":18.43,"text":"draft Kings the grizzlies"},
   {"start":20.99,"text":"plus two and a half the pelicans plus six and a half and the pistons the Detroit Pistons minus five and"},
   {"start":27.41,"text":"And half stay dry out there guys"},
  ]}
  rows=self.q.announced_list_declarations(ep)
  self.assertEqual([(x["alias"].lower(),x["market"],x["line"],x["explicitSport"]) for x in rows],[
   ("grizzlies","spreads",2.5,"NBA"),
   ("pelicans","spreads",6.5,"NBA"),
   ("detroit pistons","spreads",-5.5,"NBA"),
  ])
  self.assertTrue(all(x["announcedListEvidence"] for x in rows))

 def test_bounded_recovery_cutoff_and_historical_retention(self):
  now=p.dt.datetime(2026,12,15,19,0,tzinfo=p.UTC)
  old={"source":"The Daily Juice","date":"2026-12-08","publishedAt":"2026-12-08T06:00:00+00:00"}
  edge=dict(old,date="2026-12-09",publishedAt="2026-12-09T06:00:00+00:00")
  self.assertFalse(p.in_window(old,now))
  self.assertTrue(p.in_window(edge,now))
  self.assertIs(p.choose_next([old,edge],{"lastAttempt":{}},now,lambda r:False),edge)
  self.assertEqual(len([old,edge]),2)
  self.assertFalse(self.q.review_window(old["date"],now))
  self.assertTrue(self.q.review_window(edge["date"],now))
 def test_conversational_review_leads_not_auto_picks(self):
  ep={"complete":True,"model":"publisher transcript","segments":[{"start":0,"end":2,"text":"We talked about last week."},{"start":2,"end":4,"text":"Give me"},{"start":4,"end":6,"text":"Utah State plus six."},{"start":6,"end":8,"text":"I'll lay it with the Vols."},{"start":8,"end":10,"text":"Our plays for today."}]}
  self.assertTrue(self.q.review_leads(ep))
  self.assertEqual(self.q.declarations(ep)[0]["line"],6)
  self.assertEqual(self.q.review_leads(dict(ep,complete=False)),[])
 def test_natural_markets(self):
  ep={"complete":True,"model":"faster-whisper","segments":[{"start":1,"text":"Give me the Bills minus two and a half."},{"start":3,"text":"I'm taking the Bears moneyline."},{"start":5,"text":"I'm playing Jaguars team total over 21.5."},{"start":8,"text":"I'll take Edmonton versus Montreal under six."},{"start":10,"text":"Give me the Jets plus three if the quarterback plays."}]}
  rows=self.q.declarations(ep)
  self.assertEqual([(x["market"],x["line"]) for x in rows],[("spreads",-2.5),("moneyline",None),("team total",21.5),("totals",6)])
  self.assertEqual(rows[-1]["direction"],"under")
 def test_alternate_line_note_does_not_withdraw_explicit_pick(self):
  ep={"complete":True,"segments":[
   {"start":1,"text":"Give me the Chargers at plus 11 here."},
   {"start":2,"text":"If it's 10.5, buy it to 11 just in case."}]}
  self.assertEqual([(x["alias"],x["line"]) for x in self.q.declarations(ep)],[("Chargers",11)])
  ep["segments"][1]["text"]="Only if the quarterback plays."
  self.assertEqual(self.q.declarations(ep),[])
 def test_same_execution_settlement(self):
  c=g.settle(self.pick,[self.event])
  d={"history":[],"pendingPicks":[self.pick],"episodes":[]}
  g.apply_settlements(d,{"a":c})
  self.assertEqual(d["history"][0]["result"],"Push")
  self.assertEqual(d["pendingPicks"],[])
  g.apply_settlements(d,{"a":c})
  self.assertEqual(len(d["history"]),1)
 def test_real_private_transcripts(self):
  import json
  root=Path(".signal-private/transcripts")
  if not root.exists():self.skipTest("private transcript checkout unavailable")
  ep=json.loads((root/"04231d6427da9454d157d7d8.json").read_text())
  rows=self.q.declarations(ep)
  self.assertTrue(any(x["alias"].lower() in ("new orleans","saints") and x["line"]==5.5 for x in rows))
  self.assertTrue(any(x["alias"].lower()=="raiders" and x["line"]==-3 for x in rows))
  ep=json.loads((root/"94fb6e0b328801f3bea210d1.json").read_text())
  self.assertTrue(any(x["alias"].lower() in ("jags","jaguars") and x["market"]=="team total" and x["line"]==21.5 for x in self.q.declarations(ep)))
 def test_nickname_completed_match(self):
  now=self.q.iso("2026-12-15T20:00:00Z")
  e={"id":"old","competitions":[{"date":"2026-12-13T18:00:00Z","status":{"type":{"state":"post"}},"competitors":[{"team":{"displayName":"Jacksonville Jaguars","name":"Jaguars"}},{"team":{"displayName":"Buffalo Bills","name":"Bills"}}]}]}
  pub=self.q.iso("2026-12-13T12:00:00Z")
  event=self.q.match({"alias":"Jags","sameDay":True},[("NFL",e,"https://example.invalid")],now,pub)
  self.assertEqual(event[1:3],("old","Jacksonville Jaguars"))
  self.assertIsNone(self.q.match({"alias":"Jags","sameDay":True},[("NFL",e,"https://example.invalid")],now,self.q.iso("2026-12-12T12:00:00Z")))
 def test_seed_integrity(self):
  import tempfile,json
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   (root/"data.json").write_text('{"history":[]}')
   (root/"index.html").write_text('const SEED={"history":[]}; let d=SEED')
   d={"history":[{"id":"verified"}]}
   self.q.write_snapshot(root,d)
   self.assertEqual(json.loads((root/"data.json").read_text()),d)
   self.assertEqual(json.loads((root/"index.html").read_text().split("const SEED=")[1].split("; let d=SEED")[0]),d)
 def test_schedule_uses_single_day_scoreboard(self):
  from unittest.mock import patch
  from io import BytesIO
  day=self.q.dt.date(2026,12,13)
  with patch.object(self.q.urllib.request,"urlopen",return_value=BytesIO(b'{"events":[]}')) as get:
   rows,url=self.q.schedule("NFL",day)
   self.assertEqual(rows,[])
   self.assertIn("dates=20261213&",url)
   self.assertNotIn("groups=",url)
   self.assertIn("groups=50",self.q.scoreboard_url("NCAAB",day))
   self.assertIn("groups=80",self.q.scoreboard_url("NCAAF",day))
   self.assertEqual(g.scoreboard_url("NCAAF","2026-12-13"),self.q.scoreboard_url("NCAAF",day))
   self.assertEqual(g.scoreboard_url("NFL","2026-12-13"),url)
   self.assertEqual(get.call_args.args[0].full_url,url)
 def test_cross_sport_wrong_opponent_rejected(self):
  pub=self.q.iso("2026-11-15T12:00:00Z")
  now=self.q.iso("2026-12-15T20:00:00Z")
  e={"id":"wrong","competitions":[{"date":"2026-11-15T18:00:00Z","status":{"type":{"state":"post"}},"competitors":[{"team":{"displayName":"Idaho State Bengals","name":"Bengals"}},{"team":{"displayName":"Seattle U Redhawks","name":"Redhawks"}}]}]}
  c={"alias":"Bengals","sameDay":True,"quotation":"We're going with the Bengals minus three and a half against the Steelers.","sportConstraint":list(self.q.title_sports("NFL Week 10 Picks"))}
  self.assertIsNone(self.q.match(c,[("NCAAB",e,"https://example.invalid")],now,pub))
  self.assertIsNone(self.q.match(dict(c,sportConstraint=[]),[("NCAAB",e,"https://example.invalid")],now,pub))
  e["id"]="correct"
  e["competitions"][0]["competitors"]=[{"team":{"displayName":"Cincinnati Bengals","name":"Bengals"}},{"team":{"displayName":"Pittsburgh Steelers","name":"Steelers"}}]
  self.assertEqual(self.q.match(c,[("NFL",e,"https://example.invalid")],now,pub)[2],"Cincinnati Bengals")
 def test_fractional_line_not_truncated(self):
  ep={"complete":True,"segments":[{"start":1,"text":"Give me the Bengals minus three and a half on Sunday night football against the Steelers."},{"start":4,"text":"I'm laying the three with the Chargers at minus 110."},{"start":8,"text":"I'm taking the Seahawks at minus 6.5 and the under 51.5."}]}
  rows=self.q.declarations(ep)
  self.assertEqual([(x["alias"],x["market"],x["line"]) for x in rows],[("Bengals","spreads",-3.5),("Chargers","spreads",-3),("Seahawks","spreads",-6.5),("Seahawks","totals",51.5)])
 def test_legacy_transcript(self):
  ep={"status":"machine_transcript_unreviewed","transcribedAt":"2026-12-15T18:00:00Z","publishedAt":"2026-12-11T15:01:00Z","segments":[{"start":1,"text":"Give me the Bills plus three."}]}
  self.assertTrue(self.q.completed(ep))
  self.assertEqual(self.q.normalize_episode(ep)["date"],"2026-12-11")
  self.assertEqual(len(self.q.declarations(ep)),1)
  self.assertFalse(self.q.completed(dict(ep,complete=False)))
  self.assertFalse(self.q.completed(dict(ep,status="machine_transcript_partial")))
 def test_partial_transcript_reviews_stable_segments_before_audio_finishes(self):
  ep={"status":"machine_transcript_partial","complete":False,"nextOffset":90,"transcribedAt":"v1","segments":[{"start":10,"end":15,"text":"Give me the Bills plus three."},{"start":78,"end":88,"text":"I am thinking about the Chiefs"}]}
  self.assertTrue(self.q.reviewable(ep))
  normalized=self.q.normalize_episode(ep)
  self.assertEqual([x["text"] for x in normalized["segments"]],["Give me the Bills plus three."])
  self.assertEqual(self.q.declarations(normalized)[0]["line"],3)
  self.assertFalse(self.q.completed(normalized))
 def test_no_fractional_prefix_or_pronoun(self):
  ep={"complete":True,"segments":[{"start":1,"text":"Give me the Bills minus 3.5 unrelated words."},{"start":5,"text":"I will bet them at plus 2.5 as well."}]}
  self.assertEqual(self.q.declarations(ep),[])
 def test_explicit_final_recap_with_mixed_markets(self):
  ep={"source":"The Daily Juice","title":"Friday Top 3 Sports Betting Picks","complete":True,"segments":[{"start":0,"text":"Welcome. Alpha vs Beta. Gamma vs Delta. Epsilon vs Zeta."},{"start":85,"text":"Once again, what we're playing for here today, Alpha first half team total over 55.5 at minus 110, Gamma and the Delta over 6, and Epsilon and Zeta under 42.5 at minus 110."},{"start":100,"text":"Goodbye."}]}
  candidates=self.q.declarations(ep)
  self.assertEqual(self.q.announced_count(ep["title"]),3)
  self.assertEqual([(c["market"],c["line"]) for c in candidates],[("first-half team total",55.5),("totals",6),("totals",42.5)])
  # A recap with no current declaration must not create selections.
  ep["segments"][1]["text"]="Yesterday we played Alpha first half team total over 55.5."
  self.assertFalse(self.q.declarations(ep))
 def test_incomplete_announced_count_does_not_retry(self):
  q=self.q;now=q.iso("2026-12-18T11:06:00Z")
  item={"date":"2026-12-18","candidateVersion":q.RECOVERY_VERSION,"transcriptVersion":"v","expectedAnnouncedCount":3,"linkedSelectionCount":0,"evaluationComplete":True}
  q.retry_review(item,{},now,"no_explicit_declarations")
  self.assertNotIn("retryAfter",item)
  self.assertFalse(q.needs_review(item,"v",set(),now+q.dt.timedelta(minutes=31)))
 def test_first_half_team_total_uses_period_scores(self):
  competitor=self.event["competitions"][0]["competitors"][0]
  competitor["linescores"]=[{"value":28,"period":1},{"value":30,"period":2},{"value":10,"period":3},{"value":32,"period":4}]
  pick=dict(self.pick,market="first-half team total",direction="over",line=58.5)
  self.assertEqual(g.settle(pick,[self.event])["result"],"Loss")
  self.assertEqual(g.settle(pick,[self.event])["observed"],58)
  competitor.pop("linescores")
  self.assertIsNone(g.settle(pick,[self.event]))
 def test_closing_card_current_not_historical(self):
  ep={"source":"The Daily Juice","complete":True,"segments":[{"start":1,"text":"Last week we lost three games."},{"start":10,"text":"Today we discuss Boston against New York."},{"start":80,"text":"Our plays for today, Boston minus two against New York, Dallas plus three and a half against Chicago."},{"start":95,"text":"My name is Matt."}]}
  rows=[x for x in self.q.declarations(ep) if x.get("cardEvidence")]
  self.assertEqual([(x["alias"],x["line"]) for x in rows],[("Boston",-2),("Dallas",3.5)])
  self.assertTrue(all("Give me" not in x["quotation"] for x in rows))
  ep["segments"][2]["text"]="Our plays for today if the weather improves, Boston minus two against New York."
  self.assertEqual([x for x in self.q.declarations(ep) if x.get("cardEvidence")],[])
 def test_unsupported_closing_card_market_does_not_hide_later_spread(self):
  ep={"source":"The Daily Juice","title":"Chargers vs 49ers Predictions","complete":True,"segments":[
   {"start":1,"text":"The Chargers face the San Francisco 49ers tonight."},
   {"start":80,"text":"Our plays for today."},
   {"start":81,"text":"We're going the puck line for the Devils at home against the Toronto Maple Leafs."},
   {"start":82,"text":"We're going the Chargers Niners first half over 24.5."},
   {"start":83,"text":"Chargers plus 11 on the game."},
   {"start":84,"text":"And Justin Herbert going over 225 passing yards."},
   {"start":90,"text":"My name is Matt."}]}
  rows=[x for x in self.q.declarations(ep) if x.get("cardEvidence")]
  self.assertEqual([(x["alias"],x["market"],x["line"]) for x in rows],[("Chargers","spreads",11),("Justin Herbert","player prop",225)])
 def test_boomer_matchup_predictions(self):
  ep={"source":"Kickoff with Boomer and Valenti","title":"NFL Week 10 Picks","complete":True,"segments":[{"start":10,"text":"Lions lay in two and a half against the Pats. I'll take the Lions. Give me the Lions."},{"start":90,"text":"Chiefs lay in three and a half at Atlanta. Give me Atlanta."},{"start":150,"text":"Bills laying seven and a half against the Jets. I'll take the Bills. I'll take the jets."},{"start":200,"text":"Seattle lay in six and a half at the Raiders. I'll take Seattle if the quarterback plays."}]}
  rows=self.q.boomer_declarations(ep)
  self.assertEqual([(c["alias"],c["opponentAlias"],c["line"]) for c in rows],[("Lions","Pats",-2.5),("Atlanta","Chiefs",3.5)])
  self.assertTrue(all(c["reportedUnits"] is None and c["quotedPrice"] is None for c in rows))
  ep["title"]="NFL Week 10 Reactions"
  self.assertFalse(self.q.boomer_declarations(ep))
 def test_final_contest_card_recovers_named_lines(self):
  ep={"source":"Sharp or Square","title":"FINAL NFL WEEK 9 Bets","complete":True,"segments":[{"start":0,"text":"Welcome."},{"start":80,"text":"Our final five, it's going to be the New York Jets plus 10.5 against the Kansas City Chiefs. Las Vegas Raiders plus 10.5 against the San Francisco 49ers. Carolina minus 8.5. I'm sorry, Seattle minus 8.5. And I guess we're doing the Bucs plus 6.5 against the Chicago Bears. That's our show."},{"start":100,"text":"Goodbye."}]}
  rows=self.q.contest_card_declarations(ep)
  self.assertEqual([(x["alias"],x["line"]) for x in rows],[("New York Jets",10.5),("Las Vegas Raiders",10.5),("Bucs",6.5)])
  self.assertTrue(all(x["reportedUnits"] is None and x["quotedPrice"] is None for x in rows))
 def test_contest_card_is_not_reaction_or_hypothesis(self):
  ep={"source":"Sharp or Square","title":"FINAL NFL WEEK 8 Bets","complete":True,"segments":[{"start":0,"text":"Welcome."},{"start":80,"text":"Our final five are going. I think we're doing Minnesota plus three and a half. Baltimore plus three and a half. Miami plus seven and a half if the quarterback plays. Give me your biggest bets now."},{"start":100,"text":"Goodbye."}]}
  self.assertEqual([(x["alias"],x["line"]) for x in self.q.contest_card_declarations(ep)],[("Minnesota",3.5),("Baltimore",3.5)])
  ep["title"]="NFL Week 8 Reactions"
  self.assertFalse(self.q.contest_card_declarations(ep))
 def test_weekend_card_recovers_spoken_lines(self):
  ep={"source":"The Daily Juice","title":"Saturday College Football Best Bets","complete":True,"segments":[{"start":0,"text":"Welcome."},{"start":80,"text":"Plays for today on a Saturday. We're going Iowa minus two and a half at home. Georgia on the road at Ole Miss laying three and a half. Ohio State at home against Oregon. laying seven and a half, and Missouri at home against Texas, catching three, Missouri plus three."},{"start":100,"text":"I will talk to you guys later."}]}
  rows=self.q.weekend_card_declarations(ep)
  self.assertIn(("Iowa",-2.5),[(c["alias"],c["line"]) for c in rows])
  self.assertIn(("Georgia",-3.5),[(c["alias"],c["line"]) for c in rows])
  self.assertIn(("Ohio State",-7.5),[(c["alias"],c["line"]) for c in rows])
  self.assertIn(("Missouri",3),[(c["alias"],c["line"]) for c in rows])
 def test_weekend_card_with_mixed_markets(self):
  ep={"source":"The Daily Juice","title":"Saturday Best Bets","complete":True,"segments":[{"start":0,"text":"Welcome."},{"start":80,"text":"For our Polymarket pick of the day today, we're going with the under 46.5 for USC and UCLA. Missouri on the money line as a hedge. Nevada plus 5.5 at minus 110. Ohio State Michigan first half under 17.5."},{"start":100,"text":"I will talk to you tomorrow."}]}
  rows=self.q.weekend_card_declarations(ep)
  self.assertEqual([(c["alias"],c["market"],c["line"]) for c in rows],[("USC","totals",46.5),("Nevada","spreads",5.5)])
  self.assertEqual(rows[0]["opponentAlias"],"UCLA")
  self.assertEqual(rows[1]["quotedPrice"],-110)
 def test_weekend_card_does_not_promote_teaser_or_tentative(self):
  ep={"source":"The Daily Juice","title":"Sunday Best Bets","complete":True,"segments":[{"start":0,"text":"Welcome."},{"start":80,"text":"Plays for today. Bears minus two and a half for a teaser."},{"start":100,"text":"I will talk to you."}]}
  self.assertFalse(self.q.weekend_card_declarations(ep))
  ep["segments"][1]["text"]="Plays for today. Iowa minus two if the quarterback plays. Georgia plus three."
  rows=self.q.weekend_card_declarations(ep)
  self.assertEqual([(c["alias"],c["line"]) for c in rows],[("Georgia",3)])
 def test_conversational_recommendations(self):
  ep={"source":"The Daily Juice","title":"Sunday Best Bets","complete":True,"segments":[{"start":10,"text":"I'm going to take the Broncos laying 2.5 against the Panthers."},{"start":20,"text":"We're going over 51 and a half for San Francisco and Vegas over 51 and a half at minus 110."},{"start":30,"text":"I like the Lions minus three against Chicago."},{"start":40,"text":"I want to play the Jets plus three against Kansas City."}]}
  rows=[c for c in self.q.declarations(ep) if c.get("conversationalEvidence")]
  self.assertEqual([(x["alias"],x["market"],x["line"]) for x in rows],[("Broncos","spreads",-2.5),("San Francisco","totals",51.5),("Lions","spreads",-3),("Jets","spreads",3)])
  self.assertEqual(rows[1]["opponentAlias"],"Vegas")
  self.assertEqual(rows[1]["quotedPrice"],-110)
 def test_conversational_exclusions(self):
  ep={"source":"The Daily Juice","title":"Sunday Best Bets","complete":True,"segments":[{"start":10,"text":"I like the Lions minus three if the quarterback plays."},{"start":20,"text":"I like the Jets plus three. But I'm not betting it."},{"start":30,"text":"I love the Bears."},{"start":40,"text":"We're going over 51.5 for San Francisco and Vegas over 52.5."},{"start":50,"text":"I want to play the Broncos in a teaser."}]}
  self.assertFalse([c for c in self.q.declarations(ep) if c.get("conversationalEvidence")])
  ep["title"]="Sunday Reactions"
  ep["segments"]=[{"start":10,"text":"I like the Lions minus three against Chicago."}]
  self.assertFalse([c for c in self.q.declarations(ep) if c.get("conversationalEvidence")])
 def test_registered_podcasts_use_explicit_conversational_selections(self):
  ep={"source":"Registered Podcast","registeredSource":True,"sourcePlatform":"Podcast","title":"NFL Picks","complete":True,"segments":[{"start":10,"text":"I like the Lions minus three against Chicago."}]}
  rows=self.q.declarations(ep)
  self.assertEqual([(x["alias"],x["line"]) for x in rows],[("Lions",-3)])
  self.assertTrue(rows[0]["conversationalEvidence"])
  ep["segments"]=[{"start":10,"text":"I like the Lions minus three if the quarterback plays."}]
  self.assertFalse(self.q.declarations(ep))
  ep["registeredSource"]=False
  ep["segments"]=[{"start":10,"text":"I like the Lions minus three against Chicago."}]
  self.assertFalse(self.q.declarations(ep))
 def test_conversational_original_quote_and_repeat(self):
  raw="I'm going to go against the, quote, professional money here and take the Broncos laying 2.5 against the Panthers."
  ep={"source":"The Daily Juice","title":"Sunday Best Bets","complete":True,"segments":[{"start":12,"text":raw}]}
  rows=self.q.declarations(ep)
  self.assertEqual(len(rows),1)
  self.assertEqual(rows[0]["quotation"],raw)
  self.assertEqual(rows[0]["line"],-2.5)
 def test_repeated_current_card_and_safety(self):
  ep={"source":"The Daily Juice","complete":True,"segments":[{"start":0,"text":"Welcome to the show."},{"start":30,"text":"Today BYU plays Central Florida."},{"start":100,"text":"Once again we are going and playing BYU minus the seven, UCLA minus 14 and a half, South Carolina minus two and a half."},{"start":110,"text":"My name is Matt."}]}
  rows=[x for x in self.q.declarations(ep) if x.get("cardEvidence")]
  self.assertEqual([(x["alias"],x["line"]) for x in rows],[("BYU",-7),("UCLA",-14.5),("South Carolina",-2.5)])
  for raw in ["Once again we are going and playing BYU minus the seven if the weather improves.","Once again we are going and playing BYU minus the seven last week."]:
   ep["segments"][2]["text"]=raw
   self.assertFalse([x for x in self.q.declarations(ep) if x.get("cardEvidence")])
  ep["segments"][2]["text"]="Once again we are going and playing BYU minus the seven."
  for name in ("Sharp or Square","Kickoff with Boomer and Valenti","VSiN Daily Morning Bets","Tony’s Picks","New registered source"):
   ep.update(source=name,registeredSource=True,sourcePlatform="Podcast")
   self.assertEqual([(x["alias"],x["line"]) for x in self.q.declarations(ep) if x.get("cardEvidence")],[("BYU",-7)])
 def test_card_requires_opponent_context(self):
  pub=self.q.iso("2026-12-13T12:00:00Z")
  e={"id":"1","competitions":[{"date":"2026-12-13T18:00:00Z","status":{"type":{"state":"post"}},"competitors":[{"team":{"displayName":"Buffalo Bills","name":"Bills"}},{"team":{"displayName":"Chicago Bears","name":"Bears"}}]}]}
  c={"alias":"Bills","cardEvidence":True,"sportConstraint":["NFL"],"sameDay":True}
  self.assertIsNone(self.q.match(c,[("NFL",e,"url")],pub,pub))
  self.assertIsNotNone(self.q.match(dict(c,cardContext="Buffalo Bills against Chicago Bears"),[("NFL",e,"url")],pub,pub))
 def test_context_corroborated_fuzzy_alias(self):
  pub=self.q.iso("2026-11-12T18:00:00Z")
  e={"id":"1","competitions":[{"date":"2026-11-15T18:00:00Z","status":{"type":{"state":"post"}},"competitors":[{"team":{"displayName":"Detroit Lions","name":"Lions"}},{"team":{"displayName":"Chicago Bears","name":"Bears"}}]}]}
  c={"alias":"lines","allowFuzzy":True,"sportConstraint":["NFL"],"localContext":"I came down to the Lions."}
  self.assertIsNotNone(self.q.match(c,[("NFL",e,"url")],pub,pub))
  self.assertIsNone(self.q.match(dict(c,localContext="Give me the lines."),[("NFL",e,"url")],pub,pub))
  self.assertIsNone(self.q.match(dict(c,sportConstraint=[]),[("NFL",e,"url")],pub,pub))
 def test_candidate_rejections(self):
  self.assertEqual(self.q.candidate_rejection({"alias":"Jags","quotation":"I am NOT laying seven and a half."}),"conflicting_or_withdrawn_declaration")
  self.assertEqual(self.q.candidate_rejection({"alias":"under in the SEC championship game"}),"malformed_team_or_market")
  self.assertIsNone(self.q.candidate_rejection({"alias":"Boston Celtics","quotation":"Give me the Celtics plus two."}))
 def test_forward_date_requires_matchup(self):
  pub=self.q.iso("2026-11-25T04:42:48Z")
  self.assertEqual(self.q.day_hint({"quotation":"Packers plus two and a half on Wednesday."},pub).isoformat(),"2026-11-25")
  e={"id":"1","competitions":[{"date":"2026-11-25T23:00:00Z","status":{"type":{"state":"post"}},"competitors":[{"team":{"displayName":"Green Bay Packers","name":"Packers"}},{"team":{"displayName":"Chicago Bears","name":"Bears"}}]}]}
  c={"alias":"Packers","sportConstraint":["NFL"],"requirePair":True,"targetDay":self.q.day_hint({"quotation":"Packers plus two and a half on Wednesday."},pub)}
  self.assertIsNone(self.q.match(c,[("NFL",e,"url")],pub,pub))
  self.assertIsNotNone(self.q.match(dict(c,pairContext="Packers against Bears"),[("NFL",e,"url")],pub,pub))
 def test_same_evidence_dedup(self):
  c={"seconds":120,"market":"spreads","line":2.5,"direction":None,"quotation":"Give me the Packers plus two and a half."}
  old={"transcriptId":"episode","transcriptVersion":"v","timestamp":"02:00","market":"spreads","line":2.5,"direction":None,"supportingQuotation":c["quotation"]}
  self.assertTrue(self.q.same_evidence_record(c,old,"episode","v"))
  self.assertFalse(self.q.same_evidence_record(dict(c,line=3),old,"episode","v"))
  self.assertFalse(self.q.same_evidence_record(c,old,"different","v"))
 def test_following_utc_day_keeps_eastern_date(self):
  self.assertEqual(g.next_scoreboard_day("2026-11-25"),"2026-11-26")
  self.assertEqual(g.settle(self.pick,[self.event])["result"],"Push")
  self.assertIsNone(g.settle(dict(self.pick,gameDate="2026-12-16"),[self.event]))

 def test_discovery_combines_primary_and_supplemental_feeds(self):
  now=p.dt.datetime(2026,12,16,18,0,tzinfo=p.UTC)
  primary="https://example.invalid/primary"
  alternate="https://example.invalid/alternate"
  calls=[]
  def fetch(source,url,now,validators):
   calls.append(url)
   if url==primary:return [{"id":"shared"}],{"etag":"p1"}
   return [{"id":"shared"},{"id":"supplemental"}],{"etag":"a1"}
  rows,url,errors,validators=p.discover_feed("The Daily Juice",primary,now,{"The Daily Juice":[alternate]},fetch=fetch)
  self.assertEqual({r["id"] for r in rows},{"shared","supplemental"})
  self.assertEqual(len(rows),2)
  self.assertEqual(calls,[primary,alternate])
  self.assertEqual(errors,[])
  self.assertEqual(validators[primary],{"etag":"p1"})
  self.assertEqual(validators[alternate],{"etag":"a1"})

 def test_discovery_checks_alternate_when_primary_unchanged(self):
  now=p.dt.datetime(2026,12,16,18,0,tzinfo=p.UTC)
  primary="https://example.invalid/primary"
  alternate="https://example.invalid/alternate"
  def fetch(source,url,now,validators):
   if url==primary:return None,{"etag":"p1"}
   return [{"id":"new-episode"}],{"etag":"a2"}
  rows,url,errors,validators=p.discover_feed("The Daily Juice",primary,now,{"The Daily Juice":[alternate]},fetch=fetch)
  self.assertEqual(rows,[{"id":"new-episode"}])
  self.assertEqual(errors,[])

 def test_discovery_uses_alternate_after_primary_failure(self):
  now=p.dt.datetime(2026,12,16,18,0,tzinfo=p.UTC)
  def fetch(source,url,now,validators):
   if url.endswith("primary"):raise OSError("temporarily unavailable")
   return [{"id":"episode"}],{"etag":"v1"}
  rows,url,errors,validators=p.discover_feed("The Daily Juice","https://example.invalid/primary",now,{"The Daily Juice":["https://example.invalid/alternate"]},fetch=fetch)
  self.assertEqual(rows,[{"id":"episode"}]);self.assertTrue(url.endswith("alternate"));self.assertEqual(len(errors),1);self.assertEqual(validators["https://example.invalid/alternate"],{"etag":"v1"})
 def test_read_feed_uses_conditional_headers_and_reuses_cached_feed_on_304(self):
  now=p.dt.datetime(2026,12,16,18,0,tzinfo=p.UTC)
  url="https://example.invalid/feed"
  validators={"etag":'"v1"',"lastModified":"Tue, 15 Dec 2026 18:00:00 GMT"}
  error=p.urllib.error.HTTPError(url,304,"Not Modified",{},None)
  with patch.object(p.urllib.request,"urlopen",side_effect=error) as request:
   rows,updated=p.read_feed("The Daily Juice",url,now,validators)
  sent=request.call_args.args[0]
  self.assertIsNone(rows);self.assertEqual(updated,validators)
  self.assertEqual(sent.get_header("If-none-match"),validators["etag"])
  self.assertEqual(sent.get_header("If-modified-since"),validators["lastModified"])
 def test_read_feed_captures_validators_from_successful_response(self):
  now=p.dt.datetime(2026,12,16,18,0,tzinfo=p.UTC)
  url="https://example.invalid/feed"
  body=b"<rss><channel><item><title>Fresh episode</title><pubDate>Wed, 16 Dec 2026 10:00:00 GMT</pubDate><guid>episode-guid</guid></item></channel></rss>"
  class Response:
   headers={"ETag":'"v2"',"Last-Modified":"Wed, 16 Dec 2026 10:00:00 GMT"}
   def __enter__(self):return self
   def __exit__(self,*args):return None
   def geturl(self):return url
   def read(self,limit):return body
  with patch.object(p.urllib.request,"urlopen",return_value=Response()):
   rows,validators=p.read_feed("The Daily Juice",url,now,{"etag":'"v1"'})
  self.assertEqual(rows[0]["guid"],"episode-guid")
  self.assertEqual(validators,{"etag":'"v2"',"lastModified":"Wed, 16 Dec 2026 10:00:00 GMT"})
 def test_unchanged_feed_preserves_inventory_and_marks_source_healthy(self):
  import tempfile,json
  now=p.dt.datetime(2026,12,16,18,0,tzinfo=p.UTC)
  url="https://example.invalid/feed"
  with tempfile.TemporaryDirectory() as tmp:
   state_path=Path(tmp)/"inventory.json"
   previous={"episodes":{"episode":{"id":"episode","source":"The Daily Juice","date":"2026-12-16","eligible":False}},"sources":{"The Daily Juice":{"validators":{url:{"etag":'"v1"'}}}},"lastAttempt":{}}
   state_path.write_text(json.dumps(previous))
   with patch.object(p,"STATE",state_path),patch.object(p,"FEEDS",{"The Daily Juice":url}),patch.object(p,"feed_alternates",return_value={}),patch.object(p,"discover_feed",return_value=(None,url,[],{url:{"etag":'"v1"'}})):
    self.assertIsNone(p.discover(now))
   updated=json.loads(state_path.read_text())
  self.assertIn("episode",updated["episodes"])
  self.assertEqual(updated["sources"]["The Daily Juice"]["status"],"ok")
  self.assertTrue(updated["sources"]["The Daily Juice"]["unchanged"])
  self.assertEqual(updated["sources"]["The Daily Juice"]["discovered"],0)
  self.assertEqual(updated["sources"]["The Daily Juice"]["processingStages"]["feed_discovery"]["status"],"not_modified")
 def test_discovery_persists_first_seen_and_latest_check_timestamps(self):
  import tempfile,json
  first=p.dt.datetime(2026,12,16,18,0,tzinfo=p.UTC)
  row={"id":"episode","source":"The Daily Juice","date":"2026-12-16","publishedAt":"2026-12-16T17:55:00+00:00","eligible":False}
  result=([row],"https://example.invalid/feed",[],{})
  with tempfile.TemporaryDirectory() as tmp:
   state_path=Path(tmp)/"inventory.json"
   with patch.object(p,"STATE",state_path),patch.object(p,"FEEDS",{"The Daily Juice":"https://example.invalid/feed"}),patch.object(p,"feed_alternates",return_value={}),patch.object(p,"discover_feed",return_value=result):
    p.discover(first)
    p.discover(first+p.dt.timedelta(hours=1))
   updated=json.loads(state_path.read_text())
  episode=updated["episodes"]["episode"]
  self.assertEqual(episode["firstDiscoveredAt"],first.isoformat())
  self.assertEqual(episode["lastDiscoveredAt"],first.isoformat())
  self.assertEqual(episode["discoveryLagSeconds"],300)
  self.assertEqual(episode["processingStages"]["feed_discovery"]["status"],"indexed")
  self.assertEqual(updated["sources"]["The Daily Juice"]["checkedAt"],(first+p.dt.timedelta(hours=1)).isoformat())
  self.assertEqual(updated["sources"]["The Daily Juice"]["newEpisodeCount"],0)
 def test_registered_metadata_only_feed_uses_official_transcript(self):
  from unittest.mock import patch
  now=p.dt.datetime(2026,12,16,18,tzinfo=p.UTC)
  raw=b"""<rss><channel><item xmlns:podcast=\"https://podcastindex.org/namespace/1.0\"><title>Publisher conversation</title><link>https://example.invalid/episode</link><guid>stable-guid</guid><pubDate>Wed, 16 Dec 2026 17:00:00 GMT</pubDate><enclosure url=\"https://audio.example.invalid/episode.mp3\"/><podcast:transcript url=\"https://omny.fm/transcript\" type=\"text/vtt\"/></item></channel></rss>"""
  class Response:
   headers={}
   def __enter__(self):return self
   def __exit__(self,*args):return None
   def geturl(self):return "https://example.invalid/feed"
   def read(self,limit):return raw
  with patch.dict(p.REGISTERED,{"Metadata Show":{"metadata_only":True,"personalities":["Verified Host"]}}),patch.object(p.urllib.request,"urlopen",return_value=Response()):
   rows,_=p.read_feed("Metadata Show","https://example.invalid/feed",now)
  self.assertEqual(len(rows),1)
  row=rows[0]
  self.assertTrue(row["eligible"]);self.assertTrue(row["publisherOnly"])
  self.assertTrue(row["metadataOnly"]);self.assertTrue(row["publisherTranscriptEligible"])
  self.assertNotIn("retrievalBlocker",row)
 def test_publisher_retry_recovers_and_exhausts_with_one_reassessment(self):
  import tempfile
  from unittest.mock import patch
  now=p.dt.datetime(2026,12,16,18,tzinfo=p.UTC)
  row={"id":"episode","guid":"guid","source":"Metadata Show","date":"2026-12-16","publishedAt":now.isoformat(),"eligible":True,"publisherOnly":True,"publisherTranscriptEligible":True,"transcriptLinks":[{"url":"https://omny.fm/transcript"}]}
  segments=[{"start":i*2,"end":i*2+1,"text":"Transcript sentence"} for i in range(3)]
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);state_path=root/"inventory.json";state={"episodes":{"episode":dict(row)}}
   calls=[]
   def fetch(_):
    calls.append(1)
    return None if len(calls)==1 else ("https://omny.fm/transcript",segments)
   with patch.object(p,"ROOT",root),patch.object(p,"STATE",state_path):
    p.batch_publisher(state,now,fetch,max_items=1)
    failed=state["episodes"]["episode"]
    self.assertEqual(failed["publisherAttempts"],1)
    self.assertTrue(failed["publisherRetryAfter"])
    p.batch_publisher(state,now+p.dt.timedelta(minutes=15),fetch,max_items=1)
    self.assertTrue(p.complete(state["episodes"]["episode"]))
    self.assertEqual(state["episodes"]["episode"]["publisherAttempts"],0)
   self.assertEqual(len(calls),2)

  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);state_path=root/"inventory.json";state={"episodes":{"episode":dict(row)}};calls=[]
   def unavailable(_):calls.append(1);return None
   with patch.object(p,"ROOT",root),patch.object(p,"STATE",state_path):
    for attempt in range(4):
     p.batch_publisher(state,now+p.dt.timedelta(minutes=31*attempt),unavailable,max_items=1)
    blocked=state["episodes"]["episode"]
    self.assertTrue(blocked["publisherBlocked"]);self.assertTrue(blocked["publisherReassessmentAfter"])
    p.batch_publisher(state,now+p.dt.timedelta(days=2),unavailable,max_items=1)
    self.assertEqual(blocked["publisherAttempts"],5)
    self.assertEqual(blocked["publisherReassessments"],1)
    p.batch_publisher(state,now+p.dt.timedelta(days=4),unavailable,max_items=1)
   self.assertEqual(len(calls),5)
 def test_publisher_transcript_does_not_require_audio_eligibility(self):
  import tempfile
  now=p.dt.datetime(2026,12,16,18,tzinfo=p.UTC)
  row={"id":"episode","guid":"guid","source":"Bet The Board","date":"2026-12-16","publishedAt":now.isoformat(),"audioUrl":"","eligible":False,"publisherOnly":True,"publisherTranscriptEligible":True,"transcriptLinks":[{"url":"https://omny.fm/transcript"}]}
  segments=[{"start":0,"end":1,"text":"Public publisher transcript"}]
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);state_path=root/"inventory.json";state={"episodes":{"episode":dict(row)}};calls=[]
   def fetch(_):
    calls.append(1)
    return ("https://omny.fm/transcript",segments)
   with patch.object(p,"ROOT",root),patch.object(p,"STATE",state_path):
    saved=p.batch_publisher(state,now,fetch,max_items=1)
    self.assertEqual(saved,1)
    self.assertTrue(p.complete(state["episodes"]["episode"]))
   self.assertEqual(len(calls),1)
 def test_named_pick_and_deferred_recommendations(self):
  ep={"source":"The Daily Juice","title":"Top 3 Bets for Today","complete":True,"segments":[
   {"start":1,"text":"Today's NHL matchup is the Sharks and Golden Knights."},
   {"start":3,"text":"Vegas and San Jose over six and a half here for our pick of the day."},
   {"start":10,"text":"Three other bets will be posted on the Discord channel."}]}
  c=self.q.declarations(ep)
  self.assertEqual([(x["alias"],x["opponentAlias"],x["line"],x["market"]) for x in c],[("Vegas","San Jose",6.5,"totals")])
  self.assertTrue(self.q.deferred_publication(ep))
  for phrase in ("Vegas and San Jose over six and a half if the goalie starts for our pick of the day.","Vegas and San Jose over six and a half might be for our pick of the day."):
   self.assertEqual(self.q.declarations(dict(ep,segments=[{"start":1,"text":phrase}])),[])
 def test_recap_uses_nearby_matchup_for_abbreviated_host_pick(self):
  import tempfile,json
  now=self.q.iso("2026-12-19T18:00:00Z")
  class Clock(self.q.dt.datetime):
   @classmethod
   def now(cls,tz=None):return now
  ep={"source":"Sports Gambling Podcast","date":"2026-12-19","guid":"g","publishedAt":"2026-12-19T17:00:00Z","title":"Sports Gambling Podcast LIVE","sourceUrl":"https://example.invalid/episode","model":"publisher recap","transcribedAt":"v","registeredSource":True,"sourcePlatform":"Podcast","registeredHosts":["Sean Green","Ryan Kramer"],"complete":True,"segments":[{"start":0,"text":"Sean Green backs the Browns +3 against the Giants."},{"start":9,"text":"Ryan Kramer lays the 3 with New York."}]}
  event={"id":"nfl-game","competitions":[{"date":"2026-12-21T18:00:00Z","status":{"type":{"state":"pre"}},"competitors":[{"team":{"displayName":"Cleveland Browns","name":"Browns","location":"Cleveland"}},{"team":{"displayName":"New York Giants","name":"Giants","location":"New York"}}]}]}
  def schedule(sport,day):return ([event],"https://example.invalid/scoreboard") if sport=="NFL" else ([], "https://example.invalid/scoreboard")
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);transcripts=root/"transcripts";transcripts.mkdir()
   (transcripts/"episode.json").write_text(json.dumps(ep))
   data={"history":[],"pendingPicks":[],"episodes":[]}
   (root/"data.json").write_text(json.dumps(data));(root/"index.html").write_text("const SEED="+json.dumps(data)+"; let d=SEED")
   with patch.object(self.q.dt,"datetime",Clock),patch.object(self.q,"schedule",schedule):
    self.q.main(root,transcripts,root/"queue.json")
   published=json.loads((root/"data.json").read_text())["pendingPicks"]
   self.assertEqual({x["handicapper"] for x in published},{"Sean Green","Ryan Kramer"})
   self.assertEqual({x["team"] for x in published},{"Cleveland Browns","New York Giants"})
 def test_recovery_terminal_and_bounded_retry(self):
  now=self.q.iso("2026-12-16T18:00:00Z")
  item={"date":"2026-12-16","state":"full_review_complete","explicitCandidates":0,"linkedSelectionCount":0,"candidateVersion":self.q.RECOVERY_VERSION,"transcriptVersion":"v","evaluationComplete":True}
  self.q.retry_review(item,{},now,"no_explicit_declarations")
  self.assertNotIn("retryAfter",item)
  self.assertFalse(self.q.needs_review(item,"v",set(),now+self.q.dt.timedelta(minutes=31)))
  item["scheduleErrors"]=[{"error":"offline"}]
  self.q.retry_review(item,{},now,"schedule_unavailable")
  self.assertEqual(self.q.iso(item["retryAfter"]),now)
  terminal=dict(item,reviewAttempts=3)
  item.pop("retryAfter")
  self.q.retry_review(item,terminal,now,"still_pending")
  self.assertEqual(item["recoveryStatus"],"blocked_retry_exhausted")
  self.assertNotIn("retryAfter",item)
  self.assertEqual(self.q.iso(item["blockedReassessmentAfter"]),now)
  item["date"]="2026-12-01";item.pop("retryAfter",None)
  self.q.retry_review(item,terminal,now,"historical_limit")
  self.assertEqual(item["recoveryStatus"],"blocked_retry_exhausted")
  self.assertNotIn("retryAfter",item)
 def test_exhausted_review_gets_one_bounded_reassessment(self):
  now=self.q.iso("2026-12-16T18:00:00Z")
  blocked={"candidateVersion":self.q.RECOVERY_VERSION,"transcriptVersion":"v","evaluationComplete":True,"scheduleErrors":[{"error":"offline"}],"reviewAttempts":self.q.MAX_RETRIES,"recoveryStatus":"blocked_retry_exhausted","blockedReassessmentAfter":(now+self.q.dt.timedelta(hours=24)).isoformat(),"blockedReassessmentCount":0}
  self.assertTrue(self.q.needs_review(blocked,"v",set(),now+self.q.dt.timedelta(hours=25)))
  reassessed=dict(blocked,blockedReassessmentCount=1)
  self.q.retry_review(reassessed,blocked,now+self.q.dt.timedelta(hours=25),"still_pending")
  self.assertEqual(reassessed["recoveryStatus"],"blocked_retry_exhausted")
  self.assertNotIn("blockedReassessmentAfter",reassessed)
  self.assertFalse(self.q.needs_review(reassessed,"v",set(),now+self.q.dt.timedelta(days=3)))
 def test_reconcile_only_exact_source_date_url(self):
  ep={"source":"The Daily Juice","date":"2026-12-16","guid":"g","sourceUrl":"https://example.invalid/episode"}
  old={"source":ep["source"],"date":ep["date"],"sourceUrl":ep["sourceUrl"]}
  self.assertFalse(self.q.reconcile(dict(old,sourceUrl="https://example.invalid/other"),ep))
  self.assertTrue(self.q.reconcile(old,ep))
  self.assertEqual(old["episodeGuid"],"g")
  self.assertFalse(self.q.reconcile(old,dict(ep,guid="other")))
 def test_reconcile_verified_legacy_mirror_only_when_unique(self):
  ep={"source":"The Daily Juice","date":"2026-12-16","guid":"g","title":"Top 3 Bets for Wednesday NHL Predictions","sourceUrl":"https://publisher.test/top-3-bets-for-wednesday-nhl-predictions"}
  old={"id":"legacy","source":ep["source"],"date":ep["date"],"sourceUrl":"https://aggregator.test/top-3-bets-for-wednesday-nhl-predictions-1"}
  d={"history":[old]}
  q={"g":{"candidateVersion":self.q.RECOVERY_VERSION,"evaluationComplete":True,"source":ep["source"],"date":ep["date"],"candidateDispositions":[{"disposition":"already_published","selectionIds":["legacy"]}]}}
  self.assertEqual(self.q.reconcile_reviewed(d,[(None,ep),(None,dict(ep,guid="another"))],q),0)
  self.assertEqual(self.q.reconcile_reviewed(d,[(None,ep)],q),1)
  self.assertEqual(old["episodeGuid"],"g")
  self.assertEqual(self.q.reconcile_reviewed(d,[(None,ep)],q),0)
 def test_context_pair_and_opponent_after_line(self):
  team={"displayName":"Denver Broncos","name":"Broncos"}
  opponent={"displayName":"Carolina Panthers","name":"Panthers"}
  c={"quotation":"I'm going against the professional money and take the Broncos laying 2.5 against the Panthers."}
  self.assertTrue(self.q.opponent_compatible(c,opponent))
  self.assertFalse(self.q.opponent_compatible(c,{"displayName":"Miami Dolphins","name":"Dolphins"}))
  self.assertTrue(self.q.contextual_pair({"matchupWindows":["The Broncos face the Panthers."]},team,opponent))
  self.assertFalse(self.q.contextual_pair({"matchupWindows":["Broncos discussion","Panthers discussion"]},team,opponent))
 def test_large_backlog_and_checkpoint(self):
  import tempfile,json,io
  from contextlib import redirect_stdout
  from unittest.mock import patch
  now=self.q.iso("2026-12-16T18:00:00Z")
  class Clock(self.q.dt.datetime):
   @classmethod
   def now(cls,tz=None):return now
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);t=root/"transcripts";t.mkdir()
   data={"history":[],"pendingPicks":[],"episodes":[]}
   (root/"data.json").write_text(json.dumps(data))
   (root/"index.html").write_text("const SEED="+json.dumps(data)+"; let d=SEED")
   for i in range(20):
    ep={"source":"The Daily Juice","title":"Podcast","date":"2026-12-16","guid":str(i),"publishedAt":"2026-12-16T06:00:00Z","transcribedAt":"v","sourceUrl":"https://example.invalid/episode/"+str(i),"complete":True,"segments":[{"start":1,"text":"Welcome to the show."}]}
    (t/(str(i)+".json")).write_text(json.dumps(ep))
   q=root/"queue.json"
   output=io.StringIO()
   with patch.object(self.q.dt,"datetime",Clock):
    with redirect_stdout(output):self.q.main(root,t,q)
    self.assertEqual(len(json.loads(q.read_text())),20)
    self.assertIn('"status": "eligible_pass_complete"',output.getvalue())
    self.assertIn('"pendingReviewEpisodes": 0',output.getvalue())
    with patch.object(self.q,"declarations",side_effect=AssertionError("completed review repeated")):
     self.q.main(root,t,q)
 def test_episode_review_retries_and_publishes_verified_subset(self):
  import tempfile,json
  from unittest.mock import patch
  now=self.q.iso("2026-12-16T18:00:00Z")
  ep={"source":"The Daily Juice","title":"Top 3 Bets for Wednesday","date":"2026-12-16","guid":"g","publishedAt":"2026-12-16T06:00:00Z","transcribedAt":"2026-12-16T07:00:00Z","sourceUrl":"https://example.invalid/episode","complete":True,"segments":[
   {"start":1,"text":"In the NHL, Sharks face Golden Knights."},
   {"start":3,"text":"Vegas and San Jose over six and a half here for our pick of the day."},
   {"start":10,"text":"Three other bets will be posted on the Discord channel."}]}
  event={"id":"e","date":"2026-12-17T02:00:00Z","competitions":[{"status":{"type":{"state":"pre"}},"competitors":[{"team":{"displayName":"Vegas Golden Knights","location":"Vegas","name":"Golden Knights"}},{"team":{"displayName":"San Jose Sharks","location":"San Jose","name":"Sharks"}}]}]}
  def schedule(sport,day):
   if sport!="NHL":raise RuntimeError("unrelated league outage")
   return ([event],"https://example.invalid/scoreboard")
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);t=root/"transcripts";t.mkdir();(t/"episode.json").write_text(json.dumps(ep))
   data={"history":[],"pendingPicks":[],"episodes":[]};(root/"data.json").write_text(json.dumps(data))
   (root/"index.html").write_text("const SEED="+json.dumps(data)+"; let d=SEED")
   q=root/"queue.json";q.write_text(json.dumps({"g":{"state":"full_review_required","candidateVersion":9,"evaluationComplete":True,"transcriptVersion":ep["transcribedAt"]}}))
   class Clock(self.q.dt.datetime):
    @classmethod
    def now(cls,tz=None):return now
   with patch.object(self.q.dt,"datetime",Clock),patch.object(self.q,"schedule",schedule):
    self.q.main(root,t,q)
    self.assertEqual(len(json.loads((root/"data.json").read_text())["pendingPicks"]),1)
   row=json.loads(q.read_text())["g"]
   self.assertEqual(row["linkedSelectionCount"],1);self.assertTrue(row["deferredPublication"]);self.assertNotIn("retryAfter",row)
   self.q.main(root,t,q)
   self.assertEqual(len(json.loads((root/"data.json").read_text())["pendingPicks"]),1)

 def test_daily_juice_mixed_card_preserves_explicit_prop_and_verified_spread(self):
  import tempfile,json
  from unittest.mock import patch
  now=self.q.iso("2026-12-18T18:00:00Z")
  ep={"source":"The Daily Juice","title":"Chargers vs 49ers Predictions | Thursday Night Football Picks & NFL Player Props","date":"2026-12-17","guid":"daily-juice-acceptance","publishedAt":"2026-12-17T07:18:57Z","transcribedAt":"2026-12-17T11:33:41Z","sourceUrl":"https://example.invalid/chargers-49ers","complete":True,"segments":[
   {"start":1,"text":"The Chargers face the San Francisco 49ers tonight."},
   {"start":500,"text":"Give me the Chargers at plus 11 here."},
   {"start":508,"text":"If it's 10.5, buy it to 11 just in case."},
   {"start":819,"text":"So, plays for today."},
   {"start":820,"text":"We're going the puck line for the Devils in the NHL at home against the Toronto Maple Leafs."},
   {"start":827,"text":"We're going the Chargers Niners first half over 24.5."},
   {"start":830,"text":"Chargers plus 11 on the game."},
   {"start":836,"text":"And Justin Herbert going over 225 passing yards."},
   {"start":864,"text":"My name is Matt."}]}
  event={"id":"chargers-49ers","date":"2026-12-18T01:15:00Z","competitions":[{"status":{"type":{"state":"pre"}},"competitors":[{"team":{"displayName":"Los Angeles Chargers","name":"Chargers"}},{"team":{"displayName":"San Francisco 49ers","name":"49ers"}}]}]}
  def schedule(sport,day):
   return ([event] if sport=="NFL" else [],"https://example.invalid/schedule")
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);transcripts=root/"transcripts";transcripts.mkdir()
   (transcripts/"daily-juice-acceptance.json").write_text(json.dumps(ep))
   data={"history":[],"pendingPicks":[],"episodes":[]}
   (root/"data.json").write_text(json.dumps(data))
   (root/"index.html").write_text("const SEED="+json.dumps(data)+"; let d=SEED")
   queue=root/"queue.json"
   class Clock(self.q.dt.datetime):
    @classmethod
    def now(cls,tz=None):return now
   with patch.object(self.q.dt,"datetime",Clock),patch.object(self.q,"schedule",schedule):
    self.q.main(root,transcripts,queue)
    picks=json.loads((root/"data.json").read_text())["pendingPicks"]
    self.assertEqual(len(picks),2)
    self.assertEqual((picks[0]["team"],picks[0]["opponent"],picks[0]["market"],picks[0]["line"]),("Los Angeles Chargers","San Francisco 49ers","spreads",11))
    self.assertIsNone(picks[0]["quotedPrice"])
    review=json.loads(queue.read_text())["daily-juice-acceptance"]
    self.assertEqual(review["linkedSelectionCount"],2)
    self.assertTrue(any(x.get("player")=="Justin Herbert" and x.get("line")==225 for x in picks))
    self.assertGreaterEqual(review["duplicateCandidateCount"],1)
    self.q.main(root,transcripts,queue)
    self.assertEqual(len(json.loads((root/"data.json").read_text())["pendingPicks"]),2)

class RegisteredPodcastTests(unittest.TestCase):
 def test_registered_feed_config_and_metadata(self):
  old=dict(p.FEEDS);prior=dict(p.REGISTERED)
  try:
   p.configure_registered([{"display_name":"Test Show","feed_url":"https://example.invalid/feed","config":{"personalities":["Test Host"]}},{"display_name":"Bad","feed_url":"http://example.invalid"}])
   self.assertIn("Test Show",p.FEEDS);self.assertNotIn("Bad",p.FEEDS)
   self.assertTrue(p.relevant_metadata("NFL Best Bets",""))
   self.assertFalse(p.relevant_metadata("Casino slots","sports betting discussion"))
   self.assertFalse(p.relevant_metadata("Interview about investing",""))
  finally:
   p.FEEDS.clear();p.FEEDS.update(old);p.REGISTERED.clear();p.REGISTERED.update(prior)
 def test_authoritative_registry_removes_disabled_builtin_feeds(self):
  old=dict(p.FEEDS);prior=dict(p.REGISTERED)
  try:
   p.configure_registered([{"display_name":"Active Show","feed_url":"https://example.invalid/active.rss","config":{"personalities":["Active Host"]}}],authoritative=True)
   self.assertEqual(p.FEEDS,{"Active Show":"https://example.invalid/active.rss"})
   self.assertEqual(p.REGISTERED,{"Active Show":{"personalities":["Active Host"]}})
  finally:
   p.FEEDS.clear();p.FEEDS.update(old);p.REGISTERED.clear();p.REGISTERED.update(prior)
 def test_registered_show_replays_and_publishes_without_inventing_speaker(self):
  import tempfile,json
  from unittest.mock import patch
  q=module("publisher_registered_replay","publish-transcript.py")
  now=q.iso("2026-12-16T18:00:00Z")
  class Clock(q.dt.datetime):
   @classmethod
   def now(cls,tz=None):return now
  ep={"source":"Test Podcast","registeredSource":True,"sourcePlatform":"Podcast","registeredHosts":["Test Host"],"title":"College football betting preview","date":"2026-12-16","guid":"new-show","publishedAt":"2026-12-16T06:00:00Z","transcribedAt":"2026-12-16T07:00:00Z","sourceUrl":"https://example.invalid/episode","model":"publisher transcript","complete":True,"segments":[{"start":1,"end":5,"text":"Texas State faces Western Michigan."},{"start":6,"end":9,"text":"I bet Texas State minus 8."},{"start":15,"end":18,"text":"I might play Western Michigan plus 13 if the quarterback sits."}]}
  event={"id":"event","date":"2026-12-19T19:00:00Z","competitions":[{"status":{"type":{"state":"pre"}},"competitors":[{"team":{"displayName":"Texas State Bobcats","location":"Texas State","name":"Bobcats"}},{"team":{"displayName":"Western Michigan Broncos","location":"Western Michigan","name":"Broncos"}}]}]}
  self.assertEqual(len(q.declarations(ep)),1)
  self.assertEqual(q.declarations(dict(ep,title="Game recap")),[])
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);t=root/"transcripts";t.mkdir();(t/"episode.json").write_text(json.dumps(ep))
   data={"history":[],"pendingPicks":[],"episodes":[]};(root/"data.json").write_text(json.dumps(data));(root/"index.html").write_text("const SEED="+json.dumps(data)+"; let d=SEED")
   queue=root/"queue.json";queue.write_text(json.dumps({"new-show":{"candidateVersion":q.RECOVERY_VERSION,"transcriptVersion":ep["transcribedAt"],"evaluationComplete":True}}))
   with patch.object(q.dt,"datetime",Clock),patch.object(q,"schedule",lambda sport,day:([event],"https://example.invalid/schedule")):
    q.main(root,t,queue)
    calls=json.loads((root/"data.json").read_text())["pendingPicks"]
    self.assertEqual(len(calls),1);self.assertIsNone(calls[0]["handicapper"]);self.assertEqual(calls[0]["line"],-8)
    stages=json.loads(queue.read_text())["new-show"]["processingStages"]
    self.assertEqual(stages["contextual_review"]["status"],"completed")
    self.assertEqual(stages["selection_extraction"]["status"],"completed")
    self.assertEqual(stages["independent_verification"]["status"],"completed")
    self.assertEqual(stages["selection_publication"]["status"],"staged")
    q.main(root,t,queue)
    self.assertEqual(len(json.loads((root/"data.json").read_text())["pendingPicks"]),1)
 def test_attribution_requires_named_publisher_speaker(self):
  q=module("publisher_registered","publish-transcript.py")
  ep={"model":"publisher transcript","registeredHosts":["Test Host"],"segments":[{"start":0,"end":20,"speaker":"Test Host"}]}
  self.assertEqual(q.verified_podcast_speaker(ep,10),"Test Host")
  self.assertIsNone(q.verified_podcast_speaker(dict(ep,model="machine"),10))
  self.assertIsNone(q.verified_podcast_speaker(dict(ep,segments=[{"start":0,"end":20,"speaker":"Speaker 1"}]),10))
 def test_bounded_audio_and_labelled_publisher_intro(self):
  import xml.etree.ElementTree as ET
  p=module("bounded_podcast","transcribe-podcasts.py")
  row=ET.fromstring('<item xmlns:i="urn:itunes"><i:duration>00:18:00</i:duration></item>')
  row=ET.fromstring('<item xmlns:i="urn:itunes"><i:duration>01:18:00</i:duration></item>')
  episode={"title":"NFL Discussion","audioUrl":"https://example.invalid/audio.mp3"}
  p.configure_registered_episode(episode,{"metadata_only":True},row)
  self.assertTrue(episode["eligible"]);self.assertFalse(episode["publisherOnly"])
  q=module("numbered_publisher","publish-transcript.py")
  ep={"model":"publisher transcript","registeredHosts":["Test Host"],"registeredSpeakerAliases":{"T":"Test Host"},"segments":[{"start":40,"end":42,"text":"Speaker 2: I'm your"},{"start":42,"end":44,"text":"Speaker 2: host tonight, T, and welcome."},{"start":200.5,"end":202,"text":"Speaker 2: My pick."}]}
  self.assertEqual(q.verified_podcast_speaker(ep,200),"Test Host")
  self.assertIsNone(q.verified_podcast_speaker(dict(ep,model="machine"),200))
class SharedSelectionQualityTests(unittest.TestCase):
 def setUp(self):self.q=module("quality","publish-transcript.py")
 def test_moneyline_aliases_preserve_original_evidence(self):
  for quote,expected in [("Give me Green Bay I'll write moneyline.","Green Bay"),("Give me Lafayette here moneyline.","Lafayette")]:
   ep={"complete":True,"segments":[{"start":10,"text":quote}]}
   candidates=self.q.declarations(ep)
   self.assertTrue(candidates)
   for c in candidates:
    actual=self.q.contextual_team_candidate(c,[(10,quote)])
    self.assertEqual(actual["alias"],expected)
    self.assertEqual(actual["quotation"],c["quotation"])
    self.assertIsNone(actual["line"])
 def test_asr_alias_requires_local_corroboration(self):
  for alias in ("C&L","Cnall"):
   c={"alias":alias,"market":"moneyline","seconds":10,"quotation":f"Give me {alias} moneyline."}
   self.assertEqual(self.q.contextual_team_candidate(c,[])["alias"],alias)
   actual=self.q.contextual_team_candidate(c,[(0,"DePaul faces the team coached by Shaheen Hallway.")])
   self.assertEqual((actual["alias"],actual["opponentAlias"],actual["explicitSport"]),("Seton Hall","DePaul","NCAAB"))
 def test_unidentified_target_stays_private(self):
  for target in ("them out right","ash","dicks","this bunch in Holy Cross","fact you're still","a KC"):
   self.assertTrue(self.q.malformed_target(target),target)
  for target in ("Green Bay","Lafayette","Holy Cross","Kansas City","Ducks"):
   self.assertFalse(self.q.malformed_target(target),target)
 def test_pronoun_moneyline_requires_explicit_preceding_side(self):
  c={"alias":"them out right","market":"moneyline","seconds":10,"quotation":"Give me them out right moneyline."}
  self.assertEqual(self.q.contextual_team_candidate(c,[(0,"Bears versus Lions.")])["alias"],"them")
  self.assertEqual(self.q.contextual_team_candidate(c,[(0,"I like the Bears.")])["alias"],"Bears")
 def test_compound_recap_preserves_both_speakers_and_props(self):
  ep={"complete":True,"model":"publisher recap","registeredHosts":["Sean Green","Ryan Kramer"],"segments":[{"start":0,"text":"Sean Green likes Jared Goff over 257.5 passing yards, while Ryan Kramer backs Isaiah Likely over 52.5 receiving yards."}]}
  result=self.q.discussion_declarations(ep,self.q.declarations(ep))
  self.assertEqual([(x["recapSpeaker"],x["player"],x["line"]) for x in result],[("Sean Green","Jared Goff",257.5),("Ryan Kramer","Isaiah Likely",52.5)])
 def test_unique_full_player_schedule_match_without_team_in_recap(self):
  pub=self.q.iso("2026-12-31T12:00:00Z")
  event={"id":"1","date":"2026-12-31T20:00:00Z","competitions":[{"status":{"type":{"state":"post"}},"competitors":[{"team":{"id":"1","displayName":"Baltimore Ravens"},"leaders":[{"leaders":[{"athlete":{"displayName":"Isaiah Likely"}}]}]},{"team":{"id":"2","displayName":"Pittsburgh Steelers"}}]}]}
  c={"player":"Isaiah Likely","alias":"Isaiah Likely","market":"player prop","line":52.5,"direction":"over","propMetric":"receiving yards","quotation":"Ryan Kramer backs Isaiah Likely over 52.5 receiving yards."}
  result=self.q.prop_match(c,[("NFL",event,"https://example.com")],[(0,c["quotation"])],pub)
  self.assertEqual((result["eventId"],result["team"],result["player"]),("1","Baltimore Ravens","Isaiah Likely"))
  self.assertIsNone(self.q.prop_match(c,[("NFL",event,"x"),("NFL",dict(event,id="2"),"y")],[(0,c["quotation"])],pub))
 def test_explicit_today_moneyline_ignores_other_dates(self):
  pub=self.q.iso("2026-12-31T12:00:00Z")
  self.assertEqual(str(self.q.day_hint({"quotation":"Give me Green Bay moneyline tonight."},pub)),"2026-12-31")
  self.assertIsNone(self.q.day_hint({"quotation":"Give me Green Bay moneyline."},pub))

if __name__=="__main__":unittest.main()









