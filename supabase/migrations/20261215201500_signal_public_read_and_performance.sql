create or replace view public.signal_published_picks with (security_invoker=true) as
select s.id,s.source_id as source,s.handicapper_id as handicapper,e.guid as "episodeGuid",s.sport,s.market,s.selection,s.team,s.opponent,s.direction,s.player,s.selection_date as date,s.game_date as "gameDate",s.start_time as "startTime",s.quoted_line as line,s.quoted_odds as "quotedPrice",s.reported_units as "reportedUnits",s.bookmaker as "quotedBookmaker",s.episode_timestamp as timestamp,s.source_url as "sourceUrl",s.schedule_url as "scheduleUrl",s.reasoning as reason,s.supporting_quotation as "supportingQuotation",s.evidence_status as "evidenceStatus",s.verification_status as "verificationStatus",s.provenance,s.quoted_price_range as "quotedPriceRange",s.public_tickets as "publicTickets",s.probability,s.is_bonus as "isBonus",s.week,s.agreement,s.source_as_of as "sourceAsOf",g.result,g.score,g.opponent_score as "opponentScore",g.observed,g.settled_date as "settledDate",g.verification_url as "scoreUrl",g.actual_units as "actualUnits",g.simulated_units as "simulatedUnits",g.simulation_basis as "simulationBasis",greatest(s.source_as_of,g.source_as_of) as "updatedAt",case when g.result='pending' then 'pending' else 'settled' end as status
from public.selections s join public.graded_results g on g.selection_id=s.id left join public.episodes e on e.id=s.episode_id where s.publication_status='published';
revoke all on public.signal_published_picks from public,anon,authenticated;
grant select on public.signal_published_picks to anon,authenticated,service_role;
create or replace view public.signal_performance_daily with (security_invoker=true) as
select coalesce("settledDate","gameDate",date) as day,source,handicapper,sport,market,"verificationStatus",
count(*) filter(where result='win') as wins,count(*) filter(where result='loss') as losses,count(*) filter(where result='push') as pushes,count(*) filter(where result='void') as voids,count(*) filter(where result='pending') as pending,
count(*) filter(where result in ('win','loss','push') and "actualUnits" is not null and "reportedUnits">0) as actual_count,
sum("actualUnits") filter(where result in ('win','loss','push') and "actualUnits" is not null and "reportedUnits">0) as actual_units,
sum("reportedUnits") filter(where result in ('win','loss','push') and "actualUnits" is not null and "reportedUnits">0) as actual_risk,
count(*) filter(where result in ('win','loss','push') and "simulatedUnits" is not null) as simulated_count,
sum("simulatedUnits") filter(where result in ('win','loss','push')) as simulated_units
from public.signal_published_picks group by 1,2,3,4,5,6;
revoke all on public.signal_performance_daily from public,anon,authenticated;
grant select on public.signal_performance_daily to anon,authenticated,service_role;
create index if not exists signal_published_date_idx on public.selections (selection_date desc,id) where publication_status='published';
create index if not exists signal_published_source_date_idx on public.selections (source_id,selection_date desc,id) where publication_status='published';
create index if not exists signal_result_day_idx on public.graded_results (settled_date desc,selection_id);
notify pgrst,'reload schema';