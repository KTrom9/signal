create table public.qualification_pilot_approvals (
 selection_key text primary key check(selection_key ~ '^[a-f0-9]{64}$'),
 evidence_id text not null references public.qualification_evidence(evidence_id),
 source_key text not null, person_name text not null, owner_approved_at timestamptz not null,
 approval_note text not null, revoked_at timestamptz,
 foreign key(source_key,person_name) references public.qualification_publication_approvals(source_key,person_name)
);
alter table public.qualification_pilot_approvals enable row level security;
revoke all on public.qualification_pilot_approvals from public, anon, authenticated, service_role;
grant select on public.qualification_pilot_approvals to service_role;
comment on table public.qualification_pilot_approvals is 'Exact immutable evidence and selection exceptions for owner-approved limited production pilots; not general source approval.';
CREATE OR REPLACE FUNCTION public.signal_publish_qualified_written(dry_run boolean DEFAULT true, batch_limit integer DEFAULT 50)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare r record; a public.qualification_publication_approvals%rowtype; c jsonb; g jsonb;
 pid text; eid text; ep text; person text; outcome text; expected text;
 line_value numeric; points numeric; other_points numeric;
 pubtime timestamptz; eventtime timestamptz; game_day date; now_at timestamptz:=now();
 n_candidates int:=0; n_eligible int:=0; n_held int:=0; n_conflict int:=0;
 n_ready int:=0; n_inserted int:=0; n_already int:=0; n_graded int:=0; n_rejected int:=0;
begin
 if dry_run is null or batch_limit is null or batch_limit not between 1 and 250 then raise exception 'Invalid publication mode or batch limit'; end if;
 perform pg_catalog.pg_advisory_xact_lock(471062815);
 for r in
  with latest as (
   select distinct on (source_key,publication_key) * from public.qualification_evidence
   where evidence_kind='written_card' order by source_key,publication_key,first_seen_at desc,evidence_id desc
  ), expanded as (
   select l.*,x.c from latest l cross join lateral jsonb_array_elements(l.evidence->'candidates') x(c)
   where l.review_status<>'rejected'
  ), conflicts as (
   select x.c->>'personMarketKey' as k from expanded x
   where x.c->>'personMarketKey' is not null group by 1 having count(distinct x.c->>'personSelectionKey')>1
  )
  select e.*, exists(select 1 from conflicts f where f.k=e.c->>'personMarketKey') as cross_conflict
  from expanded e order by e.published_at asc nulls last,e.evidence_id,e.c->>'id'
 loop
  n_candidates:=n_candidates+1;c:=r.c;g:=c->'provisionalGrade';person:=c->>'verifiedSpeaker';
  if c->>'matchStatus' is distinct from 'independently_matched' or c->>'publicationFormat' is distinct from 'written_named_card'
   or c->>'attributionStatus' is distinct from 'publisher_card_and_profile' or c->>'identityProfileMatched' is distinct from 'true'
   or c->>'publicationStatus' is distinct from 'held_for_source_qualification' or coalesce(person,'')=''
   or coalesce(c->>'personSelectionKey','') !~ '^[a-f0-9]{64}$' or coalesce(c->>'personMarketKey','') !~ '^[a-f0-9]{64}$'
   or c->>'market' is distinct from 'spreads' or c->>'eventId' is null or c->>'sport' is null
   or coalesce(c->>'team','')='' or coalesce(c->>'opponent','')='' or c->>'team'=c->>'opponent'
   or jsonb_typeof(c->'line') is distinct from 'number' or coalesce(c->>'evidenceExcerpt','')=''
   or c->>'sourceId' is distinct from r.source_key or c->>'publicationUrl' is distinct from r.publication_url
   or c->>'publicationId' is null or coalesce(c->>'scheduleUrl','') not like 'https://site.api.espn.com/%'
   or c->>'publishedAt' is null or c->>'startTime' is null or c->>'gameDate' is null
  then n_rejected:=n_rejected+1;continue;end if;
  if r.cross_conflict or c->>'conflictReview' is distinct from 'no_conflict_detected' then n_conflict:=n_conflict+1;continue;end if;
  pubtime:=(c->>'publishedAt')::timestamptz;eventtime:=(c->>'startTime')::timestamptz;game_day:=(c->>'gameDate')::date;
  line_value:=(c->>'line')::numeric;
  if pubtime is distinct from r.published_at or pubtime>=eventtime or pubtime>now_at
   or game_day is distinct from (eventtime at time zone 'America/Detroit')::date
   or abs(line_value)>100 or (c->>'sport') not in ('NFL','NCAAF','NBA','NCAAB','NHL','MLB')
  then n_rejected:=n_rejected+1;continue;end if;
  points:=null;other_points:=null;outcome:='pending';
  if g is not null and jsonb_typeof(g)='object' then
   if jsonb_typeof(g->'score') is distinct from 'number' or jsonb_typeof(g->'opponentScore') is distinct from 'number'
    or coalesce(g->>'scoreUrl','') !~ '^https://([a-zA-Z0-9-]+\.)*espn\.com/' or eventtime>now_at
   then n_rejected:=n_rejected+1;continue;end if;
   points:=(g->>'score')::numeric;other_points:=(g->>'opponentScore')::numeric;
   expected:=case when points+line_value>other_points then 'win' when points+line_value<other_points then 'loss' else 'push' end;
   if points<0 or other_points<0 or points>=10000 or other_points>=10000 or lower(g->>'result') is distinct from expected
   then n_rejected:=n_rejected+1;continue;end if;outcome:=expected;
  end if;
  n_eligible:=n_eligible+1;
  select * into a from public.qualification_publication_approvals where source_key=r.source_key and person_name=person;
  if not found or not (
   (a.enabled and a.identity_verified and a.free_access and a.public_losses and a.pregame_evidence and a.commercial_independent and a.qa_approved and a.owner_approved_at is not null and a.owner_approved_at<=now_at)
   or (a.identity_verified and a.free_access and a.pregame_evidence and a.qa_approved and outcome in ('win','loss','push')
       and exists(select 1 from public.qualification_pilot_approvals pa where pa.selection_key=c->>'personSelectionKey' and pa.evidence_id=r.evidence_id and pa.source_key=r.source_key and pa.person_name=person and pa.owner_approved_at<=now_at and pa.revoked_at is null))
  )
   or coalesce(r.publication_url,'') not like a.approved_origin||'/%'
  then n_held:=n_held+1;continue;end if;
  pid:='qualified:'||(c->>'personSelectionKey');eid:=(c->>'sport')||':'||(c->>'eventId');
  ep:='written:'||r.source_key||':'||(c->>'publicationId');
  if exists(select 1 from public.selections s where s.id=pid) then n_already:=n_already+1;continue;end if;
  if exists(select 1 from public.selections s where s.handicapper_id=person and s.event_id=eid and lower(s.market) in ('spread','spreads')) then n_conflict:=n_conflict+1;continue;end if;
  if exists(select 1 from public.events e where e.id=eid and (e.sport is distinct from c->>'sport' or e.game_date is distinct from game_day or e.start_time is distinct from eventtime or (e.teams is not null and not (e.teams @> array[c->>'team',c->>'opponent'])))) then n_conflict:=n_conflict+1;continue;end if;
  n_ready:=n_ready+1;
  if dry_run or n_inserted>=batch_limit then continue;end if;
  insert into public.sources(id,name,sport,url,status,note,enabled) values(a.source_id,a.source_id,'Multi-sport',a.source_url,'Qualified written selections','Publisher named predictions; not confirmed personal wagers',true) on conflict(id) do nothing;
  if not exists(select 1 from public.sources s where s.id=a.source_id and s.enabled and s.url=a.source_url) then raise exception 'Source identity or enabled state mismatch';end if;
  insert into public.handicappers(id,name) values(person,person) on conflict(id) do nothing;
  if not exists(select 1 from public.handicappers h where h.id=person and h.name=person) then raise exception 'Person identity mismatch';end if;
  insert into public.source_handicappers(source_id,handicapper_id) values(a.source_id,person) on conflict do nothing;
  insert into public.episodes(id,guid,source_id,title,published_at,episode_date,url,published)
   values(ep,ep,a.source_id,r.evidence->>'title',pubtime,(pubtime at time zone 'America/Detroit')::date,r.publication_url,true) on conflict(id) do nothing;
  if not exists(select 1 from public.episodes e where e.id=ep and e.source_id=a.source_id and e.url=r.publication_url and e.published_at=pubtime and e.published) then raise exception 'Publication identity mismatch';end if;
  insert into public.events(id,sport,game_date,start_time,teams,verification_url)
   values(eid,c->>'sport',game_day,eventtime,array[c->>'team',c->>'opponent'],c->>'scheduleUrl') on conflict(id) do update set teams=excluded.teams where public.events.teams is null and public.events.sport=excluded.sport and public.events.game_date=excluded.game_date and public.events.start_time=excluded.start_time;
  if not exists(select 1 from public.events e where e.id=eid and e.sport=c->>'sport' and e.game_date=game_day and e.start_time=eventtime and e.teams @> array[c->>'team',c->>'opponent']) then raise exception 'Existing event identity mismatch';end if;
  insert into public.selections(id,source_id,handicapper_id,episode_id,event_id,sport,market,selection,team,opponent,selection_date,game_date,start_time,quoted_line,source_url,schedule_url,supporting_quotation,evidence_status,verification_status,publication_status,source_revision,source_as_of,provenance)
   values(pid,a.source_id,person,ep,eid,c->>'sport','spreads',(c->>'team')||' '||case when line_value>0 then '+' else '' end||line_value::text,c->>'team',c->>'opponent',(pubtime at time zone 'America/Detroit')::date,game_day,eventtime,line_value,r.publication_url,c->>'scheduleUrl',c->>'evidenceExcerpt','Publisher named prediction; independent schedule match; wager not confirmed','named_written_card_schedule_match','published',r.source_revision,now_at,'Public written selection; odds and stake unreported');
  insert into public.graded_results(selection_id,result,score,opponent_score,settled_date,verification_url,actual_units,simulated_units,simulation_basis,source_revision,source_as_of)
   values(pid,outcome,points,other_points,case when outcome<>'pending' then game_day end,case when outcome<>'pending' then g->>'scoreUrl' end,null,
   case outcome when 'win' then 100.0/110 when 'loss' then -1 when 'push' then 0 end,case when outcome<>'pending' then '1 unit risk at -110 (simulation only)' end,r.source_revision,now_at);
  insert into public.selection_ingest(selection_id,original_record,source_revision,source_as_of)
   values(pid,jsonb_build_object('qualificationEvidenceId',r.evidence_id,'candidate',c,'approvalSource',a.source_key),r.source_revision,now_at);
  n_inserted:=n_inserted+1;if outcome<>'pending' then n_graded:=n_graded+1;end if;
 end loop;
 return jsonb_build_object('dryRun',dry_run,'candidates',n_candidates,'structurallyEligible',n_eligible,'heldForApproval',n_held,'rejectedOrUnresolved',n_rejected,'conflicts',n_conflict,'ready',n_ready,'alreadyPublished',n_already,'inserted',n_inserted,'graded',n_graded,'batchLimit',batch_limit);
end;$function$;
revoke all on function public.signal_publish_qualified_written(boolean,integer) from public, anon, authenticated;
grant execute on function public.signal_publish_qualified_written(boolean,integer) to service_role;
