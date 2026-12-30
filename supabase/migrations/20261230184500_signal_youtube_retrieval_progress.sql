CREATE OR REPLACE FUNCTION public.signal_onboarding_reconcile()
 RETURNS integer
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare
 j public.signal_source_onboarding%rowtype;
 blocked integer; exhausted integer; issue text; trial jsonb; trial_id text; unmatched integer; attention text; n integer; done integer; bets integer; graded integer; people integer;
 overdue integer; cached integer; audio_ready integer; partial_seconds integer; partial_title text; changed integer:=0;
 progress jsonb; anchor date; inventory_complete boolean;
begin
 for j in select * from public.signal_source_onboarding
  where (status='running' or (status='complete' and created_at>now()-interval '7 days')) and resolved_source <> '{}'::jsonb
  for update skip locked
 loop
  anchor := (j.created_at at time zone 'America/Detroit')::date;
  with cohort as (
   select e.id from public.episodes e
   where e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
   and e.episode_date between anchor-6 and anchor
  )
  select count(*),count(*) filter(where p.worker_completed_at is not null and not exists (
 select 1 from public.signal_worker_state w where w.checkpoint#>array['inventory','episodes',c.id] is not null
 and coalesce(w.checkpoint#>>array['inventory','episodes',c.id,'processingComplete'],'false')<>'true'))
  into n,done from cohort c left join public.episode_processing p on p.episode_id=c.id;
  select count(*),count(*) filter(where g.result in ('win','loss','push','void')),
   count(distinct s.handicapper_id),
   count(*) filter(where coalesce(g.result,'pending')='pending' and s.start_time<now()),
   count(*) filter(where coalesce(g.result,'pending')='pending' and (s.game_date is null or s.event_id is null or s.start_time is null or lower(s.market) in ('side','prediction market') or (lower(s.market) in ('spreads','totals','team total') and s.quoted_line is null)))
  into bets,graded,people,overdue,unmatched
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
  select count(distinct e.id) filter(where coalesce(k.item->>'audioUrl','') <> ''
      or k.item->>'youtubeAudioReady'='true'),
    count(distinct e.id) filter(where coalesce(k.item->>'processingComplete','false')<>'true' and coalesce(k.item->>'state','') not in ('partial','transcribed') and k.item ? 'youtubeVideoId' and (
      k.item->>'state' in ('audio_unavailable','failed') or (
      coalesce(k.item->>'audioUrl','')='' and coalesce(k.item->>'youtubeAudioReady','false')<>'true'
      and k.item#>>'{processingStages,publisher_transcript,status}' in ('unavailable','blocked_retry_exhausted','reassessment_scheduled','audio_ready')))),
    count(distinct e.id) filter(where coalesce(k.item->>'processingComplete','false')<>'true' and coalesce(k.item->>'state','') not in ('partial','transcribed') and k.item ? 'youtubeVideoId' and
      (k.item->>'state'='audio_unavailable' or k.item#>>'{processingStages,publisher_transcript,status}'='blocked_retry_exhausted'))
  into audio_ready,blocked,exhausted
  from public.signal_worker_state w
  cross join lateral jsonb_each(coalesce(w.checkpoint->'inventory'->'episodes','{}'::jsonb)) k(id,item)
  join public.episodes e on e.id=k.id
  where e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
  and e.episode_date between anchor-6 and anchor;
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
  -- A successful, non-304 archive scan after registration establishes
  -- publisher inventory coverage; every discovered episode must be durable.
  select not exists (
   select 1 from jsonb_array_elements(j.resolved_source->'feeds') f
   where not exists (
    select 1 from public.signal_worker_state w
    cross join lateral (select w.checkpoint->'inventory'->'sources'->(f->>'display_name') as info) d
    where w.lane='archive'
     and d.info->>'status'='ok'
     and d.info->'processingStages'->'feed_discovery'->>'status'='completed'
     and d.info->'processingStages'->'feed_discovery'->>'completedAt' is not null
     and (d.info->'processingStages'->'feed_discovery'->>'completedAt')::timestamptz >= j.created_at
     and coalesce(d.info->'priorFailures','[]'::jsonb)='[]'::jsonb
     and d.info->>'discovered' ~ '^[0-9]+$'
     and (d.info->>'discovered')::integer <= (
      select count(*) from public.episodes e
      where e.source_id=f->>'display_name'
       and e.episode_date between anchor-6 and
        ((d.info->'processingStages'->'feed_discovery'->>'completedAt')::timestamptz at time zone 'America/Detroit')::date
     )
   )
  ) into inventory_complete;
  progress:=j.stages || jsonb_build_object(
   'history_discovered',jsonb_build_object('status',case when inventory_complete then 'complete' when n>0 then 'running' else 'pending' end),
   'episodes_processed',jsonb_build_object('status','running'),
   'bets_extracted',jsonb_build_object('status',case when bets>0 then 'running' else 'pending' end),
   'historical_graded',jsonb_build_object('status',case when overdue>0 then 'running' else 'pending' end),
   'monitoring_enabled',jsonb_build_object('status',case when not exists (
    select 1 from jsonb_array_elements(j.resolved_source->'feeds') f
    where not exists(select 1 from public.signal_retrieval_sources r where r.id=f->>'id' and r.enabled)
   ) then 'complete' else 'pending' end));
  attention:=null;
  if (inventory_complete or j.status='complete') and n=done and cached=0 and overdue=0
     and progress->'monitoring_enabled'->>'status'='complete' then
   select progress || jsonb_object_agg(stage,jsonb_build_object('status',
    case when stage='profiles_populated' and people=0 then 'skipped' else 'complete' end))
   into progress from unnest(array['official_channel','discovery_configured',
    'history_discovered','episodes_processed','bets_extracted','duplicates_eliminated',
    'historical_graded','upcoming_published','recents_published','profiles_populated',
    'storage_cleaned','monitoring_enabled']) t(stage);
   -- Release the fixed onboarding anchor; normal rolling seven-day discovery remains.
   update public.signal_retrieval_sources
   set config=config - 'onboarding_day'
   where config ? 'onboarding_day' and config->>'onboarding_id'=j.id::text and id in
    (select f->>'id' from jsonb_array_elements(j.resolved_source->'feeds') f);
   attention:=nullif(concat_ws(' · ',case when n=0 then 'No episodes found' when bets=0 then 'No published selections' end,
    case when unmatched>0 then unmatched::text||' unmatched' end,
    case when overdue>0 then overdue::text||' started games awaiting grades' end,
    case when people=0 and bets>0 then 'No verified speakers' end),'');
   progress:=progress||jsonb_build_object(
    'bets_extracted',jsonb_build_object('status',case when bets=0 then 'skipped' else 'complete' end),
    'historical_graded',jsonb_build_object('status',case when unmatched+overdue>0 then 'pending' when graded=0 then 'skipped' else 'complete' end),
    'duplicates_eliminated',jsonb_build_object('status','skipped'),
    'recents_published',jsonb_build_object('status',case when graded>0 then 'complete' else 'skipped' end),
    'upcoming_published',jsonb_build_object('status',case when bets>graded+unmatched+overdue then 'complete' else 'skipped' end));
   j.status:='complete';
  elsif j.status='complete' then
   attention:='Reprocessing, grading or monitoring check pending';
  end if;
  select string_agg(left(info->>'error',220),' | ') into issue from (
   select distinct on(f->>'id') w.checkpoint->'inventory'->'sources'->(f->>'display_name') info
   from jsonb_array_elements(j.resolved_source->'feeds') f cross join public.signal_worker_state w
   order by f->>'id',(w.checkpoint->'inventory'->'sources'->(f->>'display_name')->>'checkedAt')::timestamptz desc nulls last
  ) latest where info->>'status'='unavailable';
  if blocked>0 and n>done then
   attention:='YouTube retrieval failed for '||blocked||' of '||n||' videos';
   if exhausted>0 then attention:=attention||' · retries exhausted for '||exhausted; end if;
   progress:=progress||jsonb_build_object('episodes_processed',jsonb_build_object(
    'status',case when blocked>=n-done then 'failed' else 'running' end,'error',attention));
  end if;
  if issue is not null then
   attention:='Discovery failed';
   progress:=progress||jsonb_build_object('history_discovered',jsonb_build_object('status','failed','error',issue));
  end if;
  select r.id,w.checkpoint->'inventory'->'sources'->r.display_name->'captionTrial'
    into trial_id,trial from public.signal_retrieval_sources r cross join public.signal_worker_state w
    where r.config->>'onboarding_id'=j.id::text and r.config->>'caption_trial'='true'
    and w.lane='fresh' and w.checkpoint->'inventory'->'sources'->r.display_name ? 'captionTrial'
    and (w.checkpoint->'inventory'->'sources'->r.display_name->>'checkedAt')::timestamptz>=r.updated_at
    limit 1;
  if trial is not null then
   update public.signal_retrieval_sources set config=(config-'caption_trial')||jsonb_build_object('last_caption_trial',trial),
    updated_at=now() where id=trial_id;
   if trial->>'usable'='false' and (trial->>'tested')::int>0 then
    attention:='Caption trial failed · full retrieval pending';
   end if;
  end if;
  update public.signal_source_onboarding set stages=progress,status=j.status,
   counts=jsonb_build_object('attention',attention,'unmatched',unmatched,'episodes_discovered',n,'episodes_processed',done,
    'bets_published',bets,'bets_graded',graded,'handicappers',people,
    'overdue_bets',overdue,'temporary_transcripts',cached,
    'retrieval_failed',blocked,'audio_available',audio_ready,'partial_audio_seconds',coalesce(partial_seconds,0),'partial_audio_title',partial_title),
   updated_at=now() where id=j.id;
  changed:=changed+1;
 end loop;
 return changed;
end $function$;
select public.signal_onboarding_reconcile();
