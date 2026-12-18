create table if not exists public.signal_publication_quotes (
 selection_id text primary key references public.selections(id),
 captured_at timestamptz not null,
 status text not null check(status in ('available','unavailable')),
 quotes jsonb not null default '[]'::jsonb
);
alter table public.signal_publication_quotes enable row level security;
revoke all on public.signal_publication_quotes from public,anon,authenticated;
grant select on public.signal_publication_quotes to anon,authenticated;
grant select,insert on public.signal_publication_quotes to service_role;
create policy signal_publication_quotes_read on public.signal_publication_quotes for select to anon,authenticated using (exists(select 1 from public.signal_published_picks p where p.id=selection_id));
create function public.signal_save_publication_quotes(p_rows jsonb) returns boolean
language plpgsql security invoker set search_path='' as $$
begin
 insert into public.signal_publication_quotes(selection_id,captured_at,status,quotes)
 select x.selection_id,x.captured_at,x.status,x.quotes
 from jsonb_to_recordset(p_rows) as x(selection_id text,captured_at timestamptz,status text,quotes jsonb)
 on conflict(selection_id) do nothing;
 return true;
end $$;
revoke all on function public.signal_save_publication_quotes(jsonb) from public,anon,authenticated;
grant execute on function public.signal_save_publication_quotes(jsonb) to service_role;
notify pgrst,'reload schema';
