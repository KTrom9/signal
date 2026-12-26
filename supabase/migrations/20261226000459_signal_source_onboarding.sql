
create table if not exists public.signal_source_onboarding (
    id uuid primary key default gen_random_uuid(),
    source text not null,
    history_days integer not null default 7
        check (history_days in (3,7,14)),
    discover_rss boolean not null default true,
    grade_history boolean not null default true,
    status text not null default 'queued'
        check (status in (
            'queued','running','needs_retry',
            'complete','paused'
        )),
    stages jsonb not null default '{}'::jsonb,
    counts jsonb not null default '{}'::jsonb,
    resolved_source jsonb not null default '{}'::jsonb,
    last_error text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.signal_source_onboarding
enable row level security;

revoke all on public.signal_source_onboarding
from public, anon, authenticated;

grant select on public.signal_source_onboarding
to authenticated;

grant insert (
    source, history_days, discover_rss, grade_history
) on public.signal_source_onboarding
to authenticated;

grant select, insert, update
on public.signal_source_onboarding
to service_role;

create policy signal_onboarding_admin_read
on public.signal_source_onboarding
for select to authenticated
using (
    auth.jwt()->'app_metadata'->>'signal_role' = 'admin'
);

create policy signal_onboarding_admin_insert
on public.signal_source_onboarding
for insert to authenticated
with check (
    auth.jwt()->'app_metadata'->>'signal_role' = 'admin'
    and status = 'queued'
    and stages = '{}'::jsonb
    and counts = '{}'::jsonb
    and resolved_source = '{}'::jsonb
    and last_error is null
);

create unique index signal_onboarding_unique_source
on public.signal_source_onboarding (
    lower(trim(source))
);

create or replace function public.signal_onboarding_claim()
returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
declare
    job public.signal_source_onboarding%rowtype;
begin
    select * into job
    from public.signal_source_onboarding
    where status = 'queued'
    order by created_at
    limit 1
    for update skip locked;

    if not found then
        return null;
    end if;

    update public.signal_source_onboarding
    set status = 'running',
        updated_at = now()
    where id = job.id
    returning * into job;

    return to_jsonb(job);
end;
$$;

revoke all on function public.signal_onboarding_claim()
from public, anon, authenticated;

grant execute on function public.signal_onboarding_claim()
to service_role;
