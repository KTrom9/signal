CREATE OR REPLACE FUNCTION public.signal_refresh_health_history()
 RETURNS trigger
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare d date; n bigint; t bigint; screened bigint;
begin
 if not exists (select 1 from public.signal_retrieval_sources r where r.display_name=new.source and r.platform='Podcast' and r.enabled) then return new; end if;
 d:=coalesce(new.coverage_date,(now() at time zone 'America/Detroit')::date);
 select count(*),count(*) filter(where p.transcript_status='transcribed'),count(*) filter(where p.transcript_status in ('metadata_only','metadata_filtered'))
 into n,t,screened from public.episodes e left join public.episode_processing p on p.episode_id=e.id
 where e.source_id=new.source and e.episode_date>=d-59 and e.episode_date<d;
 new.message:=regexp_replace(new.message,' Historical inventory( \(60 days\))?:.*$','');
 if n>0 then new.message:=new.message||format(' Historical inventory (60 days): %s indexed, %s transcribed, %s metadata-only or screened; publication verification separate.',n,t,screened); end if;
 return new;
end; $function$;
revoke execute on function public.signal_refresh_health_history() from public,anon,authenticated;
grant execute on function public.signal_refresh_health_history() to service_role;
CREATE TRIGGER signal_health_durable_history BEFORE INSERT OR UPDATE ON public.signal_podcast_health FOR EACH ROW EXECUTE FUNCTION public.signal_refresh_health_history();
update public.signal_podcast_health set message=message where source in (select display_name from public.signal_retrieval_sources where platform='Podcast' and enabled);
