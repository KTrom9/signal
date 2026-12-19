alter table public.selections
  add column if not exists first_published_at timestamptz;

grant select(
 id,source_id,handicapper_id,episode_id,event_id,sport,market,selection,team,opponent,direction,player,
 selection_date,game_date,start_time,quoted_line,quoted_odds,reported_units,bookmaker,episode_timestamp,
 source_url,schedule_url,reasoning,supporting_quotation,evidence_status,verification_status,
 publication_status,source_revision,source_as_of,provenance,transcript_verification,quoted_price_range,
 recap_url,public_tickets,probability,is_bonus,week,agreement,first_published_at
) on public.selections to anon,authenticated;

create or replace view public.signal_published_picks with (security_invoker=true) as
select s.id,s.source_id as source,s.handicapper_id as "handicapperId",coalesce(h.name,s.handicapper_id) as handicapper,e.guid as "episodeGuid",s.sport,s.market,s.selection,s.team,s.opponent,s.direction,s.player,s.selection_date as date,s.game_date as "gameDate",s.start_time as "startTime",s.quoted_line as line,s.quoted_odds as "quotedPrice",s.reported_units as "reportedUnits",s.bookmaker as "quotedBookmaker",s.episode_timestamp as timestamp,s.source_url as "sourceUrl",s.schedule_url as "scheduleUrl",s.reasoning as reason,s.supporting_quotation as "supportingQuotation",s.evidence_status as "evidenceStatus",s.verification_status as "verificationStatus",s.provenance,s.quoted_price_range as "quotedPriceRange",s.public_tickets as "publicTickets",s.probability,s.is_bonus as "isBonus",s.week,s.agreement,s.source_as_of as "sourceAsOf",g.result,g.score,g.opponent_score as "opponentScore",g.observed,g.settled_date as "settledDate",g.verification_url as "scoreUrl",g.actual_units as "actualUnits",g.simulated_units as "simulatedUnits",g.simulation_basis as "simulationBasis",greatest(s.source_as_of,g.source_as_of) as "updatedAt",case when g.result='pending' then 'pending' else 'settled' end as status,s.first_published_at as "firstPublishedAt"
from public.selections s join public.graded_results g on g.selection_id=s.id left join public.episodes e on e.id=s.episode_id left join public.handicappers h on h.id=s.handicapper_id where s.publication_status='published';

grant select on public.signal_published_picks to anon,authenticated,service_role;
notify pgrst,'reload schema';
