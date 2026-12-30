-- A livestream can change its publication timestamp without changing identity.
create or replace view public.signal_feed_progress with (security_barrier=true) as
with bounds as (select (now() at time zone 'America/Detroit')::date as d)
select r.display_name as source, a.indexed,a.completed,a.failed,a.last_activity,a.latest_release,a.latest_title,b.bets,b.unmatched,a.video_ids
from public.signal_retrieval_sources r cross join bounds
cross join lateral (
 select count(*) as indexed,count(*) filter(where p.worker_completed_at is not null) as completed,
 count(*) filter(where p.worker_completed_at is null and p.transcript_status in ('retrieval_failed','failed','audio_unavailable')) as failed,
 max(greatest(p.worker_completed_at,CASE WHEN pg_input_is_valid(p.last_attempt,'timestamp with time zone') THEN p.last_attempt::timestamptz END)) as last_activity,
 max(e.published_at) as latest_release,
 (array_agg(e.title order by e.published_at desc nulls last,e.id))[1] as latest_title,
 array_agg(substr(e.guid,9)) filter(where e.guid ~ '^youtube:[a-zA-Z0-9_-]{11}$') as video_ids
 from public.episodes e left join public.episode_processing p on p.episode_id=e.id
 where e.source_id=r.display_name and e.episode_date between d-6 and d
) a cross join lateral (
 select count(*) filter(where s.event_id is not null) as bets,
 count(*) filter(where s.event_id is null) as unmatched
 from public.selections s join public.episodes e on e.id=s.episode_id
 where s.source_id=r.display_name and e.episode_date between d-6 and d and s.publication_status='published'
) b where r.enabled and r.platform='Podcast';
