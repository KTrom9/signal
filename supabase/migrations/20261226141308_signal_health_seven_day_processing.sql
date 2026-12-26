CREATE OR REPLACE FUNCTION public.signal_refresh_health_history()
 RETURNS trigger
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare d date; n bigint; t bigint; screened bigint;
begin
 if not exists (select 1 from public.signal_retrieval_sources r where r.display_name=new.source and r.platform='Podcast' and r.enabled) then return new; end if;
 d:=(now() at time zone 'America/Detroit')::date;
 select count(*),count(*) filter(where p.worker_completed_at is not null),count(*) filter(where p.transcript_status in ('metadata_only','metadata_filtered'))
 into n,t,screened from public.episodes e left join public.episode_processing p on p.episode_id=e.id
 where e.source_id=new.source and e.episode_date between d-6 and d;
 new.message:=regexp_replace(new.message,' (Historical inventory|Seven-day processing).*$','');
 new.message:=new.message||format(' Seven-day processing: %s indexed, %s completed, %s metadata-only or screened.',n,t,screened);
 return new;
end; $function$;
-- Refresh only active podcast health text, not episode or selection records.
update public.signal_podcast_health h set message=h.message
where exists(select 1 from public.signal_retrieval_sources r where r.display_name=h.source and r.platform='Podcast' and r.enabled);