-- Reversible source retirement. Historical selections, episodes, and grades remain intact.
-- signal_retrieval_sources is authoritative for discovery and podcast backlog processing.
grant select (feed_url) on public.signal_retrieval_sources to anon, authenticated;

update public.signal_retrieval_sources
set enabled=false, updated_at=now()
where lower(display_name) in (
  'risk of ruin',
  'be better bettors',
  'bettor''s last stand',
  'bettors last stand',
  'bettor’s last stand',
  'the simple handicap',
  'gambling with good juju',
  'beating the book',
  'nba gambling podcast',
  'the college experience: basketball'
);

update public.sources
set enabled=false
where lower(id) in (
  'risk of ruin',
  'be better bettors',
  'bettor''s last stand',
  'bettors last stand',
  'bettor’s last stand',
  'the simple handicap',
  'gambling with good juju',
  'beating the book',
  'nba gambling podcast',
  'the college experience: basketball'
) or lower(name) in (
  'risk of ruin',
  'be better bettors',
  'bettor''s last stand',
  'bettors last stand',
  'bettor’s last stand',
  'the simple handicap',
  'gambling with good juju',
  'beating the book',
  'nba gambling podcast',
  'the college experience: basketball'
);
