-- ===== migrations/20261212000001_schema.sql =====
-- Dukaan Kavach schema (plan section 6). Money = integer paise. Timestamps = timestamptz UTC.
-- Applies with `supabase db push` or by pasting into the Supabase SQL editor.
-- NOTE: apps/api/app/db.py converts the CREATE TABLE / CREATE INDEX statements in this file into SQLite
-- for the local fallback. Keep one column per line and avoid exotic syntax.

create extension if not exists pgcrypto;

-- identity
create table if not exists public.profiles (
  id uuid primary key,
  role text not null default 'merchant' check (role in ('merchant','ops','insurer')),
  merchant_id uuid null,
  full_name text,
  email text,
  language text default 'hi',
  created_at timestamptz default now()
);

-- geography
create table if not exists public.wards (
  code text primary key,
  name text not null,
  bmc_ward text,
  geojson jsonb,
  centroid_lat float8,
  centroid_lon float8,
  flood_risk numeric,
  heat_risk numeric,
  trigger_freq_per_year numeric,
  localities jsonb,
  city text default 'Mumbai'
);

-- merchants & sales (simulated sales; real OSM coordinates)
create table if not exists public.merchants (
  id uuid primary key default gen_random_uuid(),
  display_name text not null,
  category text not null,
  ward_code text references public.wards(code),
  lat float8,
  lon float8,
  pincode text,
  osm_id text,
  owner_user_id uuid null,
  is_demo boolean default false,
  is_gamer boolean default false,
  created_at timestamptz default now(),
  phone text,
  call_consent_at timestamptz
);

create table if not exists public.daily_sales (
  merchant_id uuid references public.merchants(id) on delete cascade,
  date date not null,
  amount_paise bigint not null,
  txn_count int,
  paytm_share numeric,
  primary key (merchant_id, date)
);

create table if not exists public.hourly_sales (
  merchant_id uuid references public.merchants(id) on delete cascade,
  ts timestamptz not null,
  amount_paise bigint not null,
  primary key (merchant_id, ts)
);

-- real external data
create table if not exists public.weather_daily (
  ward_code text not null,
  date date not null,
  precip_mm numeric,
  tmax_c numeric,
  tmin_c numeric,
  apparent_tmax_c numeric,
  source text,
  primary key (ward_code, date)
);

create table if not exists public.weather_hourly (
  ward_code text not null,
  ts timestamptz not null,
  precip_mm numeric,
  temp_c numeric,
  apparent_temp_c numeric,
  primary key (ward_code, ts)
);

create table if not exists public.news_items (
  id uuid primary key default gen_random_uuid(),
  source text,
  url text unique,
  title text,
  published_at timestamptz,
  raw jsonb,
  processed boolean default false
);

-- detected disruption events
create table if not exists public.events (
  id uuid primary key default gen_random_uuid(),
  ward_code text,
  peril text check (peril in ('rain','heat','bandh','power','flood','other')),
  starts_at timestamptz,
  ends_at timestamptz,
  source text,
  confidence numeric,
  status text check (status in ('detected','confirmed','rejected')),
  details jsonb,
  dedupe_key text unique,
  explanation_en text,
  explanation_hi text,
  created_at timestamptz default now()
);

-- ML outputs
create table if not exists public.forecasts (
  merchant_id uuid not null,
  date date not null,
  expected_paise bigint,
  p10_paise bigint,
  p90_paise bigint,
  model_version text not null,
  primary key (merchant_id, date, model_version)
);

create table if not exists public.fraud_flags (
  merchant_id uuid not null,
  date date not null,
  score numeric,
  reason text,
  primary key (merchant_id, date)
);

-- insurance
create table if not exists public.quotes (
  id uuid primary key default gen_random_uuid(),
  merchant_id uuid references public.merchants(id),
  baseline_paise bigint,
  daily_cover_paise bigint,
  premium_daily_paise bigint,
  max_days int,
  risk_score numeric,
  lambda_per_year numeric,
  details jsonb,
  explanation_hi text,
  explanation_en text,
  created_at timestamptz default now(),
  expires_at timestamptz
);

create table if not exists public.policies (
  id uuid primary key default gen_random_uuid(),
  merchant_id uuid references public.merchants(id),
  quote_id uuid,
  status text default 'active',
  start_date date,
  waiting_until date,
  end_date date,
  daily_cover_paise bigint,
  premium_daily_paise bigint,
  max_days int,
  days_used int default 0,
  emi_first boolean default true,
  terms jsonb,
  terms_hash text,
  chain_signature text,
  chain_pda text,
  created_at timestamptz default now()
);

create table if not exists public.premiums (
  policy_id uuid not null,
  date date not null,
  amount_paise bigint,
  status text,
  primary key (policy_id, date)
);

create table if not exists public.triggers (
  id uuid primary key default gen_random_uuid(),
  event_id uuid null,
  ward_code text,
  date date,
  mode text,
  peril text,
  index_name text,
  index_value numeric,
  threshold numeric,
  area_expected_paise bigint,
  area_actual_paise bigint,
  area_loss_ratio numeric,
  area_z numeric,
  area_fired boolean,
  predicted_alr numeric,
  n_merchants int,
  fired boolean,
  shadow boolean,
  model_version text,
  evidence jsonb,
  evidence_hash text,
  chain_signature text,
  chain_pda text,
  explanation_en text,
  explanation_hi text,
  created_at timestamptz default now(),
  unique (ward_code, date, mode)
);

create table if not exists public.payouts (
  id uuid primary key default gen_random_uuid(),
  policy_id uuid not null,
  trigger_id uuid not null,
  merchant_id uuid,
  baseline_paise bigint,
  area_loss_ratio numeric,
  amount_paise bigint,
  emi_covered_paise bigint,
  net_to_merchant_paise bigint,
  status text,
  calc jsonb,
  calc_hash text,
  chain_signature text,
  chain_pda text,
  explanation_en text,
  explanation_hi text,
  announced_at timestamptz,
  created_at timestamptz default now(),
  unique (policy_id, trigger_id)
);

-- lending (simulated)
create table if not exists public.loans (
  id uuid primary key default gen_random_uuid(),
  merchant_id uuid references public.merchants(id),
  lender text,
  principal_paise bigint,
  daily_emi_paise bigint,
  outstanding_paise bigint,
  status text,
  created_at timestamptz default now()
);

create table if not exists public.emi_ledger (
  loan_id uuid not null,
  merchant_id uuid,
  date date not null,
  amount_paise bigint,
  status text check (status in ('paid','bounced','covered_by_kavach')),
  primary key (loan_id, date)
);

-- misc
create table if not exists public.chain_receipts (
  id uuid primary key default gen_random_uuid(),
  kind text,
  ref_id uuid,
  signature text,
  pda text,
  cluster text,
  status text default 'pending',
  attempts int default 0,
  last_error text,
  created_at timestamptz default now()
);

create table if not exists public.chat_messages (
  id uuid primary key default gen_random_uuid(),
  user_id uuid,
  role text,
  content text,
  lang text,
  created_at timestamptz default now()
);

create table if not exists public.audit_log (
  id bigserial primary key,
  actor text,
  action text,
  payload jsonb,
  created_at timestamptz default now()
);

create table if not exists public.idempotency_keys (
  key text primary key,
  scope text,
  response jsonb,
  created_at timestamptz default now()
);

create table if not exists public.app_settings (
  key text primary key,
  value jsonb,
  updated_at timestamptz default now()
);

create table if not exists public.replay_headlines (
  id uuid primary key default gen_random_uuid(),
  date date not null,
  ward_code text,
  title text,
  url text unique,
  source text,
  published_at timestamptz
);

-- indexes
create index if not exists daily_sales_merchant_date_idx on public.daily_sales (merchant_id, date desc);
create index if not exists daily_sales_date_idx on public.daily_sales (date);
create index if not exists weather_daily_ward_date_idx on public.weather_daily (ward_code, date desc);
create index if not exists payouts_policy_idx on public.payouts (policy_id);
create index if not exists payouts_merchant_idx on public.payouts (merchant_id);
create index if not exists events_ward_starts_idx on public.events (ward_code, starts_at desc);
create index if not exists merchants_ward_idx on public.merchants (ward_code);
create index if not exists forecasts_date_idx on public.forecasts (date);
create index if not exists policies_merchant_idx on public.policies (merchant_id);
create index if not exists hourly_sales_ts_idx on public.hourly_sales (ts);

-- AI early warnings (rain / heat nowcasts per ward; a heads-up, never a payout trigger)
create table if not exists public.early_warnings (
  id uuid primary key,
  ward_code text not null,
  as_of date not null,
  for_date date not null,
  peril text not null,
  prob numeric not null,
  lift numeric,
  level text not null,
  message_en text,
  message_hi text,
  demo boolean default false,
  telegram_sent boolean default false,
  created_at timestamptz default now(),
  unique (ward_code, for_date, peril)
);

-- AI calling agent (helper around the product; never part of getting paid). The API queues rows here;
-- the call worker on the venue laptop (python -m app.calling) dials them through the OpenLine SIM gateway.
create table if not exists public.calls (
  id uuid primary key,
  merchant_id uuid,
  purpose text not null,
  ref_id text,
  channel text default 'phone',
  status text default 'queued',
  lang text default 'hi',
  to_number text,
  attempts int default 0,
  not_before timestamptz,
  gateway_call_id text,
  error text,
  context jsonb,
  outcome jsonb,
  created_by text,
  created_at timestamptz default now(),
  updated_at timestamptz,
  answered_at timestamptz,
  ended_at timestamptz,
  unique (purpose, ref_id, merchant_id)
);

create table if not exists public.call_turns (
  id uuid primary key,
  call_id uuid not null,
  role text not null,
  text text,
  at timestamptz default now()
);

create table if not exists public.worker_status (
  id int primary key,
  data jsonb,
  updated_at timestamptz
);

create table if not exists public.gateway_state (
  id int primary key,
  db text not null,
  fingerprint text,
  updated_at timestamptz
);


-- ===== migrations/20261212000002_rls.sql =====
-- Row-level security (plan section 6).
-- merchant: select only own rows. ops: select everything. Writes only via service role (backend), which bypasses RLS.

create or replace function public.current_merchant_id() returns uuid
language sql stable security definer set search_path = public as $$
  select merchant_id from public.profiles where id = auth.uid()
$$;

create or replace function public.is_ops() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.profiles where id = auth.uid() and role = 'ops')
$$;

do $$
declare t text;
begin
  foreach t in array array['profiles','wards','merchants','daily_sales','hourly_sales','weather_daily','weather_hourly',
    'news_items','events','forecasts','fraud_flags','quotes','policies','premiums','triggers','payouts','loans',
    'emi_ledger','chain_receipts','chat_messages','audit_log','idempotency_keys','app_settings','replay_headlines']
  loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;

-- drop-and-create so the file can be re-run safely
do $$
declare r record;
begin
  for r in select policyname, tablename from pg_policies where schemaname = 'public' and policyname like 'dk_%'
  loop
    execute format('drop policy %I on public.%I', r.policyname, r.tablename);
  end loop;
end $$;

-- profiles: own row or ops
create policy dk_profiles_select on public.profiles for select to authenticated
  using (id = auth.uid() or public.is_ops());

-- public reference data (real, non-personal)
create policy dk_wards_select on public.wards for select to anon, authenticated using (true);
create policy dk_weather_daily_select on public.weather_daily for select to anon, authenticated using (true);
create policy dk_weather_hourly_select on public.weather_hourly for select to anon, authenticated using (true);

-- ward-level disruption data: any signed-in user (merchant app shows its ward's events)
create policy dk_events_select on public.events for select to authenticated using (true);
create policy dk_triggers_select on public.triggers for select to authenticated using (true);

-- merchant-scoped tables
create policy dk_merchants_select on public.merchants for select to authenticated
  using (id = public.current_merchant_id() or public.is_ops());
create policy dk_daily_sales_select on public.daily_sales for select to authenticated
  using (merchant_id = public.current_merchant_id() or public.is_ops());
create policy dk_hourly_sales_select on public.hourly_sales for select to authenticated
  using (merchant_id = public.current_merchant_id() or public.is_ops());
create policy dk_forecasts_select on public.forecasts for select to authenticated
  using (merchant_id = public.current_merchant_id() or public.is_ops());
create policy dk_quotes_select on public.quotes for select to authenticated
  using (merchant_id = public.current_merchant_id() or public.is_ops());
create policy dk_policies_select on public.policies for select to authenticated
  using (merchant_id = public.current_merchant_id() or public.is_ops());
create policy dk_premiums_select on public.premiums for select to authenticated
  using (public.is_ops() or policy_id in (select id from public.policies where merchant_id = public.current_merchant_id()));
create policy dk_payouts_select on public.payouts for select to authenticated
  using (merchant_id = public.current_merchant_id() or public.is_ops());
create policy dk_loans_select on public.loans for select to authenticated
  using (merchant_id = public.current_merchant_id() or public.is_ops());
create policy dk_emi_ledger_select on public.emi_ledger for select to authenticated
  using (merchant_id = public.current_merchant_id() or public.is_ops());
create policy dk_chat_select on public.chat_messages for select to authenticated
  using (user_id = auth.uid() or public.is_ops());

-- ops-only tables
create policy dk_fraud_select on public.fraud_flags for select to authenticated using (public.is_ops());
create policy dk_news_select on public.news_items for select to authenticated using (public.is_ops());
create policy dk_chain_select on public.chain_receipts for select to authenticated using (public.is_ops());
create policy dk_audit_select on public.audit_log for select to authenticated using (public.is_ops());
create policy dk_settings_select on public.app_settings for select to authenticated using (public.is_ops());
create policy dk_replay_headlines_select on public.replay_headlines for select to authenticated using (public.is_ops());
-- idempotency_keys: no policies => service role only.

-- Public proof view: only hashed / non-personal fields. security definer by default for views owned by postgres;
-- security_invoker=false makes that explicit.
create or replace view public.public_proofs with (security_invoker = false) as
  select 'policy'::text as kind, id, terms_hash as hash, chain_signature, chain_pda, daily_cover_paise as amount_paise, created_at
    from public.policies
  union all
  select 'trigger', id, evidence_hash, chain_signature, chain_pda, null::bigint, created_at from public.triggers
  union all
  select 'payout', id, calc_hash, chain_signature, chain_pda, amount_paise, created_at from public.payouts;

grant select on public.public_proofs to anon, authenticated;


-- ===== migrations/20261212000003_realtime.sql =====
-- Realtime publication (plan section 6): events, triggers, payouts, emi_ledger, hourly_sales.
do $$
declare t text;
begin
  if not exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    create publication supabase_realtime;
  end if;
  foreach t in array array['events','triggers','payouts','emi_ledger','hourly_sales'] loop
    if not exists (select 1 from pg_publication_tables
                   where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = t) then
      execute format('alter publication supabase_realtime add table public.%I', t);
    end if;
  end loop;
end $$;

-- full row images on update so clients get old+new values
alter table public.payouts replica identity full;
alter table public.emi_ledger replica identity full;
alter table public.events replica identity full;

-- Storage bucket for model artifacts (private)
insert into storage.buckets (id, name, public)
values ('models', 'models', false)
on conflict (id) do nothing;


-- ===== migrations/20261220000001_insurer_role_early_warnings.sql =====
-- Insurer role + AI early warnings.
do $$
declare c text;
begin
  for c in select conname from pg_constraint
           where conrelid = 'public.profiles'::regclass and contype = 'c' and pg_get_constraintdef(oid) ilike '%role%'
  loop
    execute format('alter table public.profiles drop constraint %I', c);
  end loop;
end $$;
alter table public.profiles add constraint profiles_role_check check (role in ('merchant','ops','insurer'));

-- AI early warnings (rain / heat nowcasts per ward; a heads-up, never a payout trigger)
create table if not exists public.early_warnings (
  id uuid primary key,
  ward_code text not null,
  as_of date not null,
  for_date date not null,
  peril text not null,
  prob numeric not null,
  lift numeric,
  level text not null,
  message_en text,
  message_hi text,
  demo boolean default false,
  telegram_sent boolean default false,
  created_at timestamptz default now(),
  unique (ward_code, for_date, peril)
);

alter table public.early_warnings enable row level security;
drop policy if exists early_warnings_read on public.early_warnings;
create policy early_warnings_read on public.early_warnings for select using (auth.uid() is not null);


-- ===== migrations/20261220000002_ward_city.sql =====
alter table public.wards add column if not exists city text default 'Mumbai';


-- ===== migrations/20261220000003_calls.sql =====
drop table if exists public.agent_calls;

-- AI calling agent (helper around the product; never part of getting paid). The API queues rows here;
-- the call worker on the venue laptop (python -m app.calling) dials them through the OpenLine SIM gateway.
create table if not exists public.calls (
  id uuid primary key,
  merchant_id uuid,
  purpose text not null,
  ref_id text,
  channel text default 'phone',
  status text default 'queued',
  lang text default 'hi',
  to_number text,
  attempts int default 0,
  not_before timestamptz,
  gateway_call_id text,
  error text,
  context jsonb,
  outcome jsonb,
  created_by text,
  created_at timestamptz default now(),
  updated_at timestamptz,
  answered_at timestamptz,
  ended_at timestamptz,
  unique (purpose, ref_id, merchant_id)
);

create table if not exists public.call_turns (
  id uuid primary key,
  call_id uuid not null,
  role text not null,
  text text,
  at timestamptz default now()
);

create table if not exists public.worker_status (
  id int primary key,
  data jsonb,
  updated_at timestamptz
);

alter table public.calls enable row level security;
alter table public.call_turns enable row level security;
alter table public.worker_status enable row level security;
alter table public.merchants add column if not exists phone text;
alter table public.merchants add column if not exists call_consent_at timestamptz;
create index if not exists call_turns_call on public.call_turns (call_id, at);


-- ===== migrations/20261222000001_gateway_state.sql =====
-- OpenLine gateway pairing (phone credentials, settings), so the calling line survives redeploys of the API.
create table if not exists public.gateway_state (
  id int primary key,
  db text not null,
  fingerprint text,
  updated_at timestamptz
);
alter table public.gateway_state enable row level security;


-- ===== seed/seed.sql =====
-- Seed: application settings only. Business data (wards, merchants, simulated sales, loans, weather)
-- is loaded by `python ml/06_load_db.py`, which reads the real-data caches in ml/data/.
-- Demo users are created by signing in with Google; emails in OPS_EMAILS become ops on first login.
insert into public.app_settings (key, value) values
  ('trigger_mode', '"weather_only"'::jsonb)
on conflict (key) do nothing;

