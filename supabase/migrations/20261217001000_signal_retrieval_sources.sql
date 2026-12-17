-- Public/authorized retrieval is driven by source configuration, not personality code.
create table if not exists public.signal_retrieval_sources (
  id text primary key,
  display_name text not null,
  platform text not null check (platform in ('X', 'YouTube', 'Reddit', 'Discord', 'Podcast', 'Website')),
  handle text,
  profile_url text,
  feed_url text,
  enabled boolean not null default true,
  config jsonb not null default '{}'::jsonb,
  last_successful_retrieval_at timestamptz,
  last_failure text,
  updated_at timestamptz not null default now(),
  constraint signal_retrieval_source_config_object check (jsonb_typeof(config) = 'object'),
  constraint signal_retrieval_x_profile_required check (
    platform <> 'X' or (
      handle ~ '^[A-Za-z0-9_]{1,15}$'
      and profile_url = 'https://x.com/' || handle
    )
  )
);

create unique index if not exists signal_retrieval_sources_platform_handle
  on public.signal_retrieval_sources (platform, lower(handle))
  where handle is not null;

alter table public.signal_retrieval_sources enable row level security;
revoke all on public.signal_retrieval_sources from public, anon, authenticated;
grant select, insert, update on public.signal_retrieval_sources to service_role;
grant select (id, display_name, platform, handle, profile_url, enabled)
  on public.signal_retrieval_sources to anon, authenticated;
drop policy if exists signal_retrieval_sources_public_enabled on public.signal_retrieval_sources;
create policy signal_retrieval_sources_public_enabled
  on public.signal_retrieval_sources for select to anon, authenticated
  using (enabled);

insert into public.signal_retrieval_sources
  (id, display_name, platform, handle, profile_url, enabled, config)
values
  ('person:lucy-burdge', 'Lucy Burdge', 'X', 'LucilleBurdge',
   'https://x.com/LucilleBurdge', true,
   '{"personality":"Lucy Burdge","content_scope":"public posts","seed_post_urls":["https://x.com/LucilleBurdge/status/2133233218803351898"]}'::jsonb)
on conflict (id) do update set
  display_name = excluded.display_name,
  platform = excluded.platform,
  handle = excluded.handle,
  profile_url = excluded.profile_url,
  enabled = excluded.enabled,
  config = excluded.config,
  updated_at = now();
