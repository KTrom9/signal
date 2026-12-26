
create table if not exists public.signal_source_onboarding (
    id uuid primary key default gen_random_uuid(),
    source text not null,
    history_days integer not null default 7
        check (history_days = 7),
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


-- Recover interrupted registration requests.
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
       or (
           status = 'running'
           and resolved_source = '{}'::jsonb
           and updated_at < now() - interval '20 minutes'
       )
    order by created_at
    limit 1
    for update skip locked;

    if not found then
        return null;
    end if;

    update public.signal_source_onboarding
    set status = 'running',
        updated_at = now(),
        last_error = null
    where id = job.id
    returning * into job;

    return to_jsonb(job);
end;
$$;

-- Register verified feeds and checkpoint the job atomically.
create or replace function public.signal_onboarding_register(
    p_id uuid,
    p_claimed_at timestamptz,
    p_resolved jsonb,
    p_stages jsonb
)
returns boolean
language plpgsql
security invoker
set search_path = public
as $$
declare
    feed jsonb;
    job public.signal_source_onboarding%rowtype;
begin
    select * into job
    from public.signal_source_onboarding
    where id = p_id
      and status = 'running'
      and updated_at = p_claimed_at
    for update;

    if not found then
        return false;
    end if;

    if jsonb_typeof(p_resolved->'feeds') is distinct from 'array'
       or jsonb_array_length(p_resolved->'feeds') = 0 then
        raise exception 'No verified feeds';
    end if;

    for feed in
        select value
        from jsonb_array_elements(p_resolved->'feeds')
    loop
        if feed->>'platform' is distinct from 'Podcast'
           or coalesce(feed->>'feed_url','') not like 'https://%'
           or coalesce(feed->>'id','') = ''
           or coalesce(feed->>'display_name','') = '' then
            raise exception 'Invalid source registration';
        end if;

        insert into public.signal_retrieval_sources (
            id,
            display_name,
            platform,
            feed_url,
            enabled,
            config
        )
        values (
            feed->>'id',
            feed->>'display_name',
            'Podcast',
            feed->>'feed_url',
            true,
            coalesce(feed->'config','{}'::jsonb)
            || jsonb_build_object(
                'onboarding_id', p_id,
                'history_days', job.history_days,
                'onboarding_day', (job.created_at at time zone 'America/Detroit')::date
            )
        )
        on conflict (id) do nothing;

        if not exists (
            select 1
            from public.signal_retrieval_sources r
            where r.id = feed->>'id'
              and r.feed_url = feed->>'feed_url'
              and r.display_name = feed->>'display_name'
              and r.enabled = true
        ) then
            raise exception 'Conflicting or disabled source';
        end if;
    end loop;

    update public.signal_source_onboarding
    set resolved_source = p_resolved,
        stages = p_stages,
        last_error = null,
        updated_at = now()
    where id = p_id;

    return true;
end;
$$;

create or replace function public.signal_onboarding_fail(
    p_id uuid,
    p_claimed_at timestamptz,
    p_error text,
    p_stages jsonb
)
returns boolean
language plpgsql
security invoker
set search_path = public
as $$
begin
    update public.signal_source_onboarding
    set status = 'needs_retry',
        last_error = left(p_error,500),
        stages = p_stages,
        updated_at = now()
    where id = p_id
      and status = 'running'
      and updated_at = p_claimed_at;

    return found;
end;
$$;

revoke all on function
public.signal_onboarding_register(uuid,timestamptz,jsonb,jsonb)
from public, anon, authenticated;

grant execute on function
public.signal_onboarding_register(uuid,timestamptz,jsonb,jsonb)
to service_role;

revoke all on function
public.signal_onboarding_fail(uuid,timestamptz,text,jsonb)
from public, anon, authenticated;

grant execute on function
public.signal_onboarding_fail(uuid,timestamptz,text,jsonb)
to service_role;

-- Administrators may requeue failed registration jobs.
-- Existing published selections are never modified.

grant update (status, last_error, updated_at, stages)
on public.signal_source_onboarding to authenticated;

create policy signal_onboarding_admin_retry
on public.signal_source_onboarding
for update
to authenticated
using (
  (auth.jwt()->'app_metadata'->>'signal_role') = 'admin'
  and status = 'needs_retry'
  and resolved_source = '{}'::jsonb
)
with check (
  (auth.jwt()->'app_metadata'->>'signal_role') = 'admin'
  and status = 'queued'
  and resolved_source = '{}'::jsonb
  and last_error is null
  and stages = '{}'::jsonb
);

create or replace function public.signal_onboarding_retry(
  p_id uuid
)
returns boolean
language plpgsql
security invoker
set search_path = ''
as $$
begin
  if coalesce(
    auth.jwt()->'app_metadata'->>'signal_role',''
  ) <> 'admin' then
    raise exception 'Administrator access required';
  end if;

  update public.signal_source_onboarding
  set status = 'queued',
      last_error = null,
      stages = '{}'::jsonb,
      updated_at = now()
  where id = p_id
    and status = 'needs_retry'
    and resolved_source = '{}'::jsonb;

  return found;
end;
$$;

revoke all on function
public.signal_onboarding_retry(uuid)
from public, anon, authenticated;

grant execute on function
public.signal_onboarding_retry(uuid)
to authenticated;


-- Reconcile durable progress without changing selections or settlements.
create or replace function public.signal_onboarding_reconcile()
returns integer language plpgsql security invoker set search_path='' as $$
declare
 j public.signal_source_onboarding%rowtype;
 n integer; done integer; bets integer; graded integer; people integer;
 overdue integer; cached integer; changed integer:=0;
 progress jsonb; anchor date;
begin
 for j in select * from public.signal_source_onboarding
  where status='running' and resolved_source <> '{}'::jsonb
  for update skip locked
 loop
  anchor := (j.created_at at time zone 'America/Detroit')::date;
  with cohort as (
   select e.id from public.episodes e
   where e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
   and e.episode_date between anchor-6 and anchor
  )
  select count(*),count(*) filter(where p.worker_completed_at is not null)
  into n,done from cohort c left join public.episode_processing p on p.episode_id=c.id;
  select count(*),count(*) filter(where g.result in ('win','loss','push','void')),
   count(distinct s.handicapper_id),
   count(*) filter(where coalesce(g.result,'pending')='pending' and s.start_time<now())
  into bets,graded,people,overdue
  from public.selections s
  join public.episodes e on e.id=s.episode_id
  left join public.graded_results g on g.selection_id=s.id
  where s.publication_status='published'
  and e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
  and e.episode_date between anchor-6 and anchor;
  select count(*) into cached
  from public.signal_worker_state w
  cross join lateral jsonb_object_keys(coalesce(w.checkpoint->'transcripts','{}'::jsonb)) k(id)
  join public.episodes e on e.id=k.id
  where e.source_id in (select f->>'display_name' from jsonb_array_elements(j.resolved_source->'feeds') f)
  and e.episode_date between anchor-6 and anchor;
  progress:=j.stages || jsonb_build_object(
   'history_discovered',jsonb_build_object('status',case when n>0 then 'running' else 'pending' end),
   'episodes_processed',jsonb_build_object('status','running'),
   'bets_extracted',jsonb_build_object('status',case when bets>0 then 'running' else 'pending' end),
   'historical_graded',jsonb_build_object('status',case when overdue>0 then 'running' else 'pending' end),
   'monitoring_enabled',jsonb_build_object('status',case when not exists (
    select 1 from jsonb_array_elements(j.resolved_source->'feeds') f
    where not exists(select 1 from public.signal_retrieval_sources r where r.id=f->>'id' and r.enabled)
   ) then 'complete' else 'pending' end));
  -- A discovered count is not proof that the entire publisher inventory was seen.
  -- Do not declare completion or release the history anchor without that proof.
  update public.signal_source_onboarding set stages=progress,
   counts=jsonb_build_object('episodes_discovered',n,'episodes_processed',done,
    'bets_published',bets,'bets_graded',graded,'handicappers',people,
    'overdue_bets',overdue,'temporary_transcripts',cached),
   updated_at=now() where id=j.id;
  changed:=changed+1;
 end loop;
 return changed;
end $$;
revoke all on function public.signal_onboarding_reconcile() from public,anon,authenticated;
grant execute on function public.signal_onboarding_reconcile() to service_role;
notify pgrst,'reload schema';
