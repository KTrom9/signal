-- Existing worker updates use PATCH. Ensure new podcast sources have a target.
create function public.signal_init_podcast_health() returns trigger
language plpgsql set search_path = '' as $$
begin
 if exists(select from public.signal_retrieval_sources where display_name=new.source_id and platform='Podcast' and enabled) then
  insert into public.signal_podcast_health(source) values(new.source_id) on conflict do nothing;
 end if;
 return new;
end $$;
create trigger signal_init_podcast_health after insert on public.episodes
for each row execute function public.signal_init_podcast_health();
insert into public.signal_podcast_health(source)
select r.display_name from public.signal_retrieval_sources r join public.sources s on s.id=r.display_name
where r.enabled and r.platform='Podcast' on conflict do nothing;

-- Public aggregate only. No transcript text, private references or worker errors.
create view public.signal_feed_progress with (security_barrier=true) as
with bounds as (select (now() at time zone 'America/Detroit')::date as d)
select r.display_name as source, a.*, b.bets,b.unmatched
from public.signal_retrieval_sources r cross join bounds
cross join lateral (
 select count(*) as indexed,count(*) filter(where p.worker_completed_at is not null) as completed,
 count(*) filter(where p.worker_completed_at is null and p.transcript_status in ('retrieval_failed','failed','audio_unavailable')) as failed,
 max(greatest(p.worker_completed_at,CASE WHEN pg_input_is_valid(p.last_attempt,'timestamp with time zone') THEN p.last_attempt::timestamptz END)) as last_activity,
 max(e.published_at) as latest_release,
 (array_agg(e.title order by e.published_at desc nulls last,e.id))[1] as latest_title
 from public.episodes e left join public.episode_processing p on p.episode_id=e.id
 where e.source_id=r.display_name and e.episode_date between d-6 and d
) a cross join lateral (
 select count(*) filter(where s.event_id is not null) as bets,
 count(*) filter(where s.event_id is null) as unmatched
 from public.selections s join public.episodes e on e.id=s.episode_id
 where s.source_id=r.display_name and e.episode_date between d-6 and d and s.publication_status='published'
) b where r.enabled and r.platform='Podcast';
revoke all on public.signal_feed_progress from public,anon,authenticated;
grant select on public.signal_feed_progress to anon,authenticated,service_role;
