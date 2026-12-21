CREATE OR REPLACE FUNCTION public.signal_ingest_batch(batch jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare v jsonb; ep public.episodes%rowtype; pr public.episode_processing%rowtype;
c public.extraction_candidates%rowtype; cue public.candidate_cues%rowtype;
s public.selections%rowtype; old public.selections%rowtype; ev public.events%rowtype;
g public.graded_results%rowtype; audit public.selection_ingest%rowtype;
n_new int:=0; n_settled int:=0; affected int;
begin
perform pg_catalog.pg_advisory_xact_lock(471062815);
for v in select value from jsonb_array_elements(coalesce(batch->'episodes','[]'::jsonb)) loop
 ep:=jsonb_populate_record(null::public.episodes,v);
 insert into public.episodes select ep.* on conflict(id) do update set published=public.episodes.published or excluded.published;
end loop;
for v in select value from jsonb_array_elements(coalesce(batch->'processing','[]'::jsonb)) loop
 pr:=jsonb_populate_record(null::public.episode_processing,v);
 insert into public.episode_processing select pr.* on conflict(episode_id) do update set
 transcript_status=case when public.episode_processing.transcript_status='transcribed' then 'transcribed' else excluded.transcript_status end,
 transcript_id=coalesce(excluded.transcript_id,public.episode_processing.transcript_id),
 transcript_version=coalesce(excluded.transcript_version,public.episode_processing.transcript_version),
 private_ref=coalesce(excluded.private_ref,public.episode_processing.private_ref),
 review_status=case when public.episode_processing.reviewed_at is not null then public.episode_processing.review_status else coalesce(excluded.review_status,public.episode_processing.review_status) end,
 unresolved_count=case when public.episode_processing.reviewed_at is not null then public.episode_processing.unresolved_count else coalesce(excluded.unresolved_count,public.episode_processing.unresolved_count) end,
 audio_url=coalesce(excluded.audio_url,public.episode_processing.audio_url),eligible=excluded.eligible,priority=excluded.priority,
 last_attempt=coalesce(excluded.last_attempt,public.episode_processing.last_attempt),source_revision=excluded.source_revision
 where coalesce(excluded.transcript_version,'')>=coalesce(public.episode_processing.transcript_version,'') or public.episode_processing.transcript_version is null;
end loop;
for v in select value from jsonb_array_elements(coalesce(batch->'candidates','[]'::jsonb)) loop
 c:=jsonb_populate_record(null::public.extraction_candidates,v);
 insert into public.extraction_candidates select c.* on conflict(episode_id,candidate_key) do nothing;
end loop;
for v in select value from jsonb_array_elements(coalesce(batch->'cues','[]'::jsonb)) loop
 cue:=jsonb_populate_record(null::public.candidate_cues,v);
 insert into public.candidate_cues select cue.* on conflict do nothing;
end loop;
for v in select value from jsonb_array_elements(coalesce(batch->'picks','[]'::jsonb)) loop
 s:=jsonb_populate_record(null::public.selections,v->'selection');
 g:=jsonb_populate_record(null::public.graded_results,v->'result');
 if s.id is null or g.selection_id is distinct from s.id then raise exception 'Invalid stable selection ID'; end if;
 select * into old from public.selections where id=s.id for update;
 if not found then
  -- Separate capture from game verification. A sourced report is published
  -- even when an event, market, odds or line cannot yet be resolved.
  if s.publication_status is distinct from 'published' or s.episode_id is null or nullif(s.selection,'') is null
     or nullif(s.supporting_quotation,'') is null
  then raise exception 'Missing source evidence or selection identity'; end if;
  if s.event_id is not null then
   ev:=jsonb_populate_record(null::public.events,v->'event');
   if ev.id is distinct from s.event_id then raise exception 'Event identity mismatch'; end if;
   insert into public.events select ev.* on conflict(id) do nothing;
  end if;
  if s.handicapper_id is not null then
   insert into public.handicappers(id,name) values(s.handicapper_id,s.handicapper_id) on conflict do nothing;
   insert into public.source_handicappers(source_id,handicapper_id) values(s.source_id,s.handicapper_id) on conflict do nothing;
  end if;
  insert into public.selections select s.*;
  audit:=jsonb_populate_record(null::public.selection_ingest,v->'audit');
  insert into public.selection_ingest select audit.* on conflict(selection_id) do nothing;
  n_new:=n_new+1;
 elsif old.event_id is null and s.event_id is not null and old.id like 'REP-%'
  and old.verification_status='reported_unverified' and s.verification_status='explicit_transcript_schedule_match'
  and old.publication_status='published' and old.episode_id=s.episode_id and old.source_id=s.source_id
  and old.handicapper_id is not distinct from s.handicapper_id and old.market=s.market
  and old.quoted_line is not distinct from s.quoted_line and old.direction is not distinct from s.direction
  and old.supporting_quotation=s.supporting_quotation and old.episode_timestamp is not distinct from s.episode_timestamp
  and (old.sport is null or old.sport=s.sport) and g.result='pending'
  and (v#>>'{audit,original_record,recoveredMatch}')='true' then
  perform 1 from public.graded_results where selection_id=s.id and result='pending' for update;
  if not found then continue; end if;
  ev:=jsonb_populate_record(null::public.events,v->'event');
  if ev.id is distinct from s.event_id or ev.sport is distinct from s.sport or ev.game_date is distinct from s.game_date or s.schedule_url is null then
   raise exception 'Recovered event mismatch';
  end if;
  insert into public.events select ev.* on conflict(id) do nothing;
  update public.selections set event_id=s.event_id,sport=s.sport,team=s.team,opponent=s.opponent,
   game_date=s.game_date,start_time=s.start_time,schedule_url=s.schedule_url,selection=s.selection,
   verification_status=s.verification_status,evidence_status=s.evidence_status,source_revision=s.source_revision,source_as_of=s.source_as_of
   where id=old.id;
  continue;
 else
  if old.source_id is distinct from s.source_id or old.sport is distinct from s.sport or lower(old.market) is distinct from lower(s.market) or old.quoted_line is distinct from s.quoted_line then
   raise exception 'Existing stable selection differs';
  end if;
  if old.publication_status is distinct from 'published' then continue; end if;
 end if;
 if g.result <> 'pending' and (g.verification_url is null or g.settled_date is null) then raise exception 'Missing settlement verification'; end if;
 if g.result <> 'pending' and s.event_id is not null and old.id is not null and old.event_id is null then
  ev:=jsonb_populate_record(null::public.events,v->'event');
  if ev.id is distinct from s.event_id or ev.sport is distinct from s.sport then raise exception 'Settlement event mismatch'; end if;
  ev.verification_url:=coalesce(ev.verification_url,g.verification_url);
  insert into public.events select ev.* on conflict(id) do nothing;
  update public.selections set event_id=ev.id where id=s.id and event_id is null;
 end if;
 insert into public.graded_results select g.* on conflict(selection_id) do update set
 result=excluded.result,score=excluded.score,opponent_score=excluded.opponent_score,observed=excluded.observed,settled_date=excluded.settled_date,verification_url=excluded.verification_url,
 actual_units=excluded.actual_units,simulated_units=excluded.simulated_units,simulation_basis=excluded.simulation_basis,source_revision=excluded.source_revision,source_as_of=excluded.source_as_of
 where public.graded_results.result='pending' and excluded.result in ('win','loss','push','void');
 get diagnostics affected=row_count;
 if affected>0 and g.result<>'pending' then n_settled:=n_settled+1; end if;
end loop;
return jsonb_build_object('inserted',n_new,'settled',n_settled);
end; $function$

;
