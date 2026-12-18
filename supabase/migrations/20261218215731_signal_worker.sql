-- Server-side checkpoint; full audio is never uploaded. Partial transcript text is temporary.
alter table public.episode_processing add column if not exists worker_completed_at timestamptz;
create table if not exists public.signal_worker_state (
 lane text primary key check (lane in ('fresh','archive')),
 checkpoint jsonb not null default '{}'::jsonb,
 lease_id text,
 lease_until timestamptz,
 updated_at timestamptz not null default now()
);
alter table public.signal_worker_state enable row level security;
revoke all on public.signal_worker_state from public, anon, authenticated;
grant select, insert, update on public.signal_worker_state to service_role;
insert into public.signal_worker_state(lane) values ('fresh'),('archive') on conflict do nothing;
create or replace function public.signal_worker_claim(p_lane text,p_lease text) returns jsonb
language plpgsql security invoker set search_path='' as $$
declare state jsonb;
begin
 update public.signal_worker_state set lease_id=p_lease,lease_until=now()+interval '5 minutes',updated_at=now()
 where lane=p_lane and (lease_until is null or lease_until<now()) returning checkpoint into state;
 return state;
end $$;
create or replace function public.signal_worker_save(p_lane text,p_lease text,p_state jsonb) returns boolean
language plpgsql security invoker set search_path='' as $$
begin
 update public.signal_worker_state set checkpoint=p_state,updated_at=now()
 where lane=p_lane and lease_id=p_lease and lease_until>now();
 if not found then return false; end if;
 -- Only the trusted worker calls this after verifying the persisted receipt.
 update public.episode_processing e set worker_completed_at=coalesce(e.worker_completed_at,now()),
 review_status='full_review_complete'
 from jsonb_each(coalesce(p_state #> '{inventory,episodes}','{}'::jsonb)) as item(episode_id,ep)
 where e.episode_id=item.episode_id and ep->>'processingComplete'='true'
 and e.worker_completed_at is null;
 return true;
end $$;
create or replace function public.signal_worker_finish(p_lane text,p_lease text,p_state jsonb) returns boolean
language plpgsql security invoker set search_path='' as $$
begin
 if not public.signal_worker_save(p_lane,p_lease,p_state) then return false; end if;
 update public.signal_worker_state set lease_id=null,lease_until=null,updated_at=now()
 where lane=p_lane and lease_id=p_lease and lease_until>now();
 return found;
end $$;
revoke all on function public.signal_worker_claim(text,text) from public,anon,authenticated;
revoke all on function public.signal_worker_finish(text,text,jsonb) from public,anon,authenticated;
grant execute on function public.signal_worker_claim(text,text) to service_role;
grant execute on function public.signal_worker_finish(text,text,jsonb) to service_role;
revoke all on function public.signal_worker_save(text,text,jsonb) from public,anon,authenticated;
grant execute on function public.signal_worker_save(text,text,jsonb) to service_role;
notify pgrst,'reload schema';
