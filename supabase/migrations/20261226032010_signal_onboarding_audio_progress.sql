CREATE OR REPLACE FUNCTION public.signal_onboarding_reconcile()
 RETURNS integer
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare
 j public.signal_source_onboarding%rowtype;
 n integer; done integer; bets integer; graded integer; people integer;
 overdue integer; cached integer; audio_ready integer; partial_seconds integer; partial_title text; changed integer:=0;
 progress jsonb; anchor date;
begin
 for j in select * from public.signal_source_onboarding
  where status='running' and resolved_source <> '{}'::jsonb
  for update skip locked
 loop
  anchor := (j.created_at at time zone 'America/Detroit')::date;
  with cohort as (
   select e.id from public.episodes e
   where e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
   and e.episode_date between anchor-6 and anchor
  )
  select count(*),count(*) filter(where p.worker_completed_at is not null)
  into n,done from cohort c left join public.episode_processing p on p.episode_id=c.id;
  select count(*),count(*) filter(where g.result in ('win','loss','push','void')),
   count(distinct s.handicapper_id),
   count(*) filter(where coalesce(g.result,'pending')='pending' and s.start_time<now())
  into bets,graded,people,overdue
  from public.selections s
  join public.episodes e on e.id=s.episode_id
  left join public.graded_results g on g.selection_id=s.id
  where s.publication_status='published'
  and e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
  and e.episode_date between anchor-6 and anchor;
  select count(*) into cached
  from public.signal_worker_state w
  cross join lateral jsonb_object_keys(coalesce(w.checkpoint->'transcripts','{}'::jsonb)) k(id)
  join public.episodes e on e.id=k.id
  where e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
  and e.episode_date between anchor-6 and anchor;
  select count(distinct e.id) into audio_ready
  from public.signal_worker_state w
  cross join lateral jsonb_each(coalesce(w.checkpoint->'inventory'->'episodes','{}'::jsonb)) k(id,item)
  join public.episodes e on e.id=k.id
  where e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
  and e.episode_date between anchor-6 and anchor
  and coalesce(k.item->>'audioUrl','') <> '';
  select (k.item->>'nextOffset')::integer, k.item->>'title'
  into partial_seconds,partial_title
  from public.signal_worker_state w
  cross join lateral jsonb_each(coalesce(w.checkpoint->'transcripts','{}'::jsonb)) k(id,item)
  join public.episodes e on e.id=k.id
  where e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
  and e.episode_date between anchor-6 and anchor
  and k.item->>'status'='machine_transcript_partial'
  and k.item->>'nextOffset' ~ '^[0-9]+$'
  order by (k.item->>'nextOffset')::integer desc limit 1;
  progress:=j.stages || jsonb_build_object(
   'history_discovered',jsonb_build_object('status',case when n>0 then 'running' else 'pending' end),
   'episodes_processed',jsonb_build_object('status','running'),
   'bets_extracted',jsonb_build_object('status',case when bets>0 then 'running' else 'pending' end),
   'historical_graded',jsonb_build_object('status',case when overdue>0 then 'running' else 'pending' end),
   'monitoring_enabled',jsonb_build_object('status',case when not exists (
    select 1 from jsonb_array_elements(j.resolved_source->'feeds') f
    where not exists(select 1 from public.signal_retrieval_sources r where r.id=f->>'id' and r.enabled)
   ) then 'complete' else 'pending' end));
  -- A discovered count is not proof that the entire publisher inventory was seen.
  -- Do not declare completion or release the history anchor without that proof.
  update public.signal_source_onboarding set stages=progress,
   counts=jsonb_build_object('episodes_discovered',n,'episodes_processed',done,
    'bets_published',bets,'bets_graded',graded,'handicappers',people,
    'overdue_bets',overdue,'temporary_transcripts',cached,
    'audio_available',audio_ready,'partial_audio_seconds',coalesce(partial_seconds,0),'partial_audio_title',partial_title),
   updated_at=now() where id=j.id;
  changed:=changed+1;
 end loop;
 return changed;
end $function$
