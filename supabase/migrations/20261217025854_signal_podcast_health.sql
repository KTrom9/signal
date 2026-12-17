create table if not exists public.signal_podcast_health (
 source text primary key check (source in ('The Daily Juice','Sharp or Square','Kickoff with Boomer and Valenti')),
 coverage_date date,
 checked_at timestamptz,
 feed_checked_at timestamptz,
 status text not null default 'pending' check (status in ('pending','partial','published','awaiting_release','episode_missing','feed_unavailable','pipeline_error')),
 message text not null default 'Current coverage has not been checked yet.',
 episode_count integer not null default 0 check (episode_count >= 0),
 selection_count integer not null default 0 check (selection_count >= 0)
);
alter table public.signal_podcast_health enable row level security;
revoke all on public.signal_podcast_health from public, anon, authenticated;
grant select on public.signal_podcast_health to anon, authenticated;
grant select, insert, update on public.signal_podcast_health to service_role;
create policy "Public sanitized podcast coverage" on public.signal_podcast_health for select to anon, authenticated using (true);
insert into public.signal_podcast_health(source) values ('The Daily Juice'),('Sharp or Square'),('Kickoff with Boomer and Valenti') on conflict do nothing;
notify pgrst,'reload schema';
