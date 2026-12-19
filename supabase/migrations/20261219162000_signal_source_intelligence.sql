create table if not exists public.signal_source_intelligence (
 identity_id text primary key,
 identity_kind text not null check (identity_kind in ('person','source')),
 handicapper_id text,
 source_id text,
 name text not null,
 image_url text,
 intelligence jsonb not null default '{}'::jsonb,
 refreshed_at timestamptz not null default now()
);

alter table public.signal_source_intelligence enable row level security;
drop policy if exists signal_source_intelligence_public on public.signal_source_intelligence;
create policy signal_source_intelligence_public
  on public.signal_source_intelligence for select
  to anon,authenticated using (true);
grant select on public.signal_source_intelligence to anon,authenticated,service_role;
grant insert,update on public.signal_source_intelligence to service_role;

create index if not exists signal_source_intelligence_kind_idx
  on public.signal_source_intelligence (identity_kind,name);

create or replace function public.signal_refresh_source_intelligence(
 p_source_id text default null,
 p_handicapper_id text default null
) returns void
language plpgsql security invoker set search_path='' as $$
declare
 v_kind text := case when p_handicapper_id is null then 'source' else 'person' end;
 v_name text;
 v_identity text;
 v_payload jsonb;
begin
 if p_source_id is null and p_handicapper_id is null then
  return;
 end if;

 select h.name
 into v_name
 from public.handicappers h
 where p_handicapper_id is not null and h.id = p_handicapper_id;
 if p_handicapper_id is not null then
  v_name := coalesce(nullif(v_name,''),p_handicapper_id);
 else
  select s.name into v_name from public.sources s where s.id=p_source_id;
  v_name := coalesce(nullif(v_name,''),p_source_id);
 end if;
 v_identity := v_kind || ':' || regexp_replace(lower(v_name),'[^a-z0-9]+','-','g');
 v_identity := regexp_replace(v_identity,'-+$','','g');

 with verified as (
  select s.*,g.result,g.score,g.opponent_score,g.observed,g.settled_date,g.verification_url,
    g.simulated_units,coalesce(g.settled_date,s.game_date,s.selection_date)::date as result_day
  from public.selections s
  join public.graded_results g on g.selection_id=s.id
  where s.publication_status='published'
    and s.verification_status='explicit_transcript_schedule_match'
    and g.result in ('win','loss','push')
    and g.verification_url is not null
    and ((p_handicapper_id is not null and s.handicapper_id=p_handicapper_id)
      or (p_handicapper_id is null and s.handicapper_id is null and s.source_id=p_source_id))
 ), daily as (
  select result_day as day,
   count(*) filter(where result='win')::int as w,
   count(*) filter(where result='loss')::int as l,
   count(*) filter(where result='push')::int as p,
   count(*)::int as n,
   round(coalesce(sum(coalesce(simulated_units,
     case when result='win' then 100.0/110 when result='loss' then -1 else 0 end)),0),6)::float8 as net
  from verified group by result_day
 ), summary as (
  select count(*) filter(where result='win')::int as w,count(*) filter(where result='loss')::int as l,
   count(*) filter(where result='push')::int as p,count(*)::int as n,
   round(coalesce(sum(coalesce(simulated_units,
     case when result='win' then 100.0/110 when result='loss' then -1 else 0 end)),0),6)::float8 as net
  from verified
 ), tendency as (
  select jsonb_build_object(
   'favorites',count(*) filter(where lower(market) in ('spread','spreads','puck line','run line') and quoted_line<0),
   'underdogs',count(*) filter(where lower(market) in ('spread','spreads','puck line','run line') and quoted_line>0),
   'overs',count(*) filter(where lower(market) like '%total%' and lower(direction)='over'),
   'unders',count(*) filter(where lower(market) like '%total%' and lower(direction)='under')
  ) as value
  from verified
 ), ordered as (
  select result_day,result,
   row_number() over(order by result_day,id)-row_number() over(partition by result order by result_day,id) as run_group
  from verified order by result_day,id
 ), streaks as (
  select coalesce((select max(n) from (
    select count(*)::int n from ordered where result='win' group by run_group
  ) wins),0) as best_win,
  coalesce((select max(n) from (
    select count(*)::int n from ordered where result='loss' group by run_group
  ) losses),0) as best_loss,
  coalesce((select case when result='win' then n else 0 end from (
    select result,run_group,count(*)::int n
    from ordered group by result,run_group
    order by max(result_day) desc limit 1
  ) current_group),0) as current_win,
  coalesce((select case when result='loss' then n else 0 end from (
    select result,run_group,count(*)::int n
    from ordered group by result,run_group
    order by max(result_day) desc limit 1
  ) current_group),0) as current_loss
 ), breakdowns as (
  select
   (select jsonb_object_agg(sport,value) from (
    select sport,jsonb_build_object('n',count(*),'w',count(*) filter(where result='win'),'l',count(*) filter(where result='loss'),'p',count(*) filter(where result='push'),'net',round(coalesce(sum(coalesce(simulated_units,case when result='win' then 100.0/110 when result='loss' then -1 else 0 end)),0),6)) from verified where sport is not null group by sport
   ) q(sport,value)) as sports,
   (select jsonb_object_agg(coalesce(market,'Unspecified'),value) from (
    select market,jsonb_build_object('n',count(*),'w',count(*) filter(where result='win'),'l',count(*) filter(where result='loss'),'p',count(*) filter(where result='push'),'net',round(coalesce(sum(coalesce(simulated_units,case when result='win' then 100.0/110 when result='loss' then -1 else 0 end)),0),6)) from verified group by market
   ) q(market,value)) as markets
 )
 select jsonb_build_object(
   'summary',jsonb_build_object('n',s.n,'w',s.w,'l',s.l,'p',s.p,
     'rate',case when s.w+s.l>0 then round((100.0*s.w/(s.w+s.l))::numeric,4) else null end,
     'net',s.net,'roi',case when s.n>0 then round((100.0*s.net/s.n)::numeric,4) else null end),
   'daily',(select coalesce(jsonb_agg(jsonb_build_object('date',day,'w',w,'l',l,'p',p,'n',n,'net',net) order by day),'[]'::jsonb) from daily),
   'sports',coalesce(b.sports,'{}'::jsonb),
   'markets',coalesce(b.markets,'{}'::jsonb),
   'tendencies',t.value,
   'streaks',jsonb_build_object('currentWin',st.current_win,'currentLoss',st.current_loss,'bestWin',st.best_win,'bestLoss',st.best_loss),
   'feeds',(select coalesce(jsonb_agg(distinct source_id order by source_id),'[]'::jsonb) from verified),
   'updatedAt',now()
 ) into v_payload
 from summary s cross join tendency t cross join streaks st cross join breakdowns b;

 insert into public.signal_source_intelligence
  (identity_id,identity_kind,handicapper_id,source_id,name,intelligence,refreshed_at)
 values (v_identity,v_kind,p_handicapper_id,case when v_kind='source' then p_source_id else null end,v_name,coalesce(v_payload,'{}'::jsonb),now())
 on conflict(identity_id) do update set
  handicapper_id=excluded.handicapper_id,
  source_id=excluded.source_id,
  name=excluded.name,
  intelligence=excluded.intelligence,
  refreshed_at=excluded.refreshed_at;
end; $$;
revoke all on function public.signal_refresh_source_intelligence(text,text) from public,anon,authenticated;
grant execute on function public.signal_refresh_source_intelligence(text,text) to service_role;

create or replace view public.signal_source_intelligence_public with (security_invoker=true) as
select identity_id,identity_kind,handicapper_id,source_id,name,image_url,
 intelligence || jsonb_build_object('timeframes',(
  select jsonb_object_agg(period,value)
  from (
   select period,jsonb_build_object(
    'n',coalesce(sum((p->>'n')::numeric),0)::int,
    'w',coalesce(sum((p->>'w')::numeric),0)::int,
    'l',coalesce(sum((p->>'l')::numeric),0)::int,
    'p',coalesce(sum((p->>'p')::numeric),0)::int,
    'rate',case when coalesce(sum((p->>'w')::numeric),0)+coalesce(sum((p->>'l')::numeric),0)>0
     then round(100*sum((p->>'w')::numeric)/(sum((p->>'w')::numeric)+sum((p->>'l')::numeric)),4) else null end,
    'net',round(coalesce(sum((p->>'net')::numeric),0),6),
    'roi',case when coalesce(sum((p->>'n')::numeric),0)>0 then round(100*coalesce(sum((p->>'net')::numeric),0)/sum((p->>'n')::numeric),4) else null end
   ) value
   from unnest(array['7','14','30','60','all']) period
   cross join lateral jsonb_array_elements(coalesce(intelligence->'daily','[]'::jsonb)) p
   where case when period='all' then true else (p->>'date')::date >= current_date-(period::int-1) end
   group by period
  ) frames
 )) as intelligence,refreshed_at
from public.signal_source_intelligence;

grant select on public.signal_source_intelligence_public to anon,authenticated,service_role;

create or replace function public.signal_refresh_source_intelligence_trigger()
returns trigger language plpgsql security invoker set search_path='' as $$
declare v_selection public.selections%rowtype;
begin
 if tg_table_name='graded_results' then
  select * into v_selection from public.selections where id=new.selection_id;
 else
  v_selection:=new;
 end if;
 if v_selection.publication_status='published' then
  perform public.signal_refresh_source_intelligence(v_selection.source_id,v_selection.handicapper_id);
  if v_selection.handicapper_id is not null then
   perform public.signal_refresh_source_intelligence(v_selection.source_id,null);
  end if;
 end if;
 return new;
end; $$;
revoke all on function public.signal_refresh_source_intelligence_trigger() from public,anon,authenticated;
grant execute on function public.signal_refresh_source_intelligence_trigger() to service_role;

drop trigger if exists signal_selection_intelligence on public.selections;
create trigger signal_selection_intelligence after insert or update of publication_status,verification_status,handicapper_id,source_id on public.selections
for each row execute function public.signal_refresh_source_intelligence_trigger();
drop trigger if exists signal_result_intelligence on public.graded_results;
create trigger signal_result_intelligence after insert or update of result,settled_date,verification_url,simulated_units on public.graded_results
for each row execute function public.signal_refresh_source_intelligence_trigger();

do $$
declare r record;
begin
 for r in select distinct source_id,handicapper_id from public.selections where publication_status='published' loop
  perform public.signal_refresh_source_intelligence(r.source_id,r.handicapper_id);
  if r.handicapper_id is not null then perform public.signal_refresh_source_intelligence(r.source_id,null); end if;
 end loop;
end $$;

notify pgrst,'reload schema';
