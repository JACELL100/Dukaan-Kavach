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
