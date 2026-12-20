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
