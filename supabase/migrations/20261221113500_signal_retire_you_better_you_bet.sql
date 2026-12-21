-- Reversible retirement after sustained high-volume, zero-publication processing.
update public.signal_retrieval_sources
set enabled=false, updated_at=now()
where lower(display_name)='you better you bet';

update public.sources
set enabled=false
where lower(id)='you better you bet' or lower(name)='you better you bet';
