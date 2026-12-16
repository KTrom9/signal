create table public.qualification_evidence (
  evidence_id text primary key check (evidence_id ~ '^[a-f0-9]{64}$'),
  source_key text not null,
  publication_key text not null,
  evidence_kind text not null check (evidence_kind in ('transcript','written_card','coverage')),
  publication_url text,
  published_at timestamptz,
  evidence jsonb not null check (jsonb_typeof(evidence)='object' and octet_length(evidence::text) <= 524288),
  first_seen_at timestamptz not null default now(),
  source_revision text not null,
  review_status text not null default 'held' check (review_status in ('held','reviewed','rejected')),
  constraint qualification_evidence_private_only check (not (evidence ?| array['segments','transcript','audio','video','rawHtml']))
);
create index qualification_evidence_publication_idx on public.qualification_evidence(source_key,publication_key);
alter table public.qualification_evidence enable row level security;
revoke all on public.qualification_evidence from public, anon, authenticated;
grant select,insert on public.qualification_evidence to service_role;
comment on table public.qualification_evidence is 'Private immutable qualification evidence versions; no automatic publication or individual activation. Store bounded structured evidence only.';
