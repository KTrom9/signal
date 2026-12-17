alter table public.signal_podcast_health drop constraint signal_podcast_health_source_check;
alter table public.signal_podcast_health add constraint signal_podcast_health_source_fkey foreign key(source) references public.sources(id);
insert into public.signal_podcast_health(source,message)
select s.id,'Registered; first live feed check pending.' from public.sources s join public.signal_retrieval_sources r on r.display_name=s.name where r.platform='Podcast' on conflict do nothing;
