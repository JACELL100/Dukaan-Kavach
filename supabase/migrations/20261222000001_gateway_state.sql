-- OpenLine gateway pairing (phone credentials, settings), so the calling line survives redeploys of the API.
create table if not exists public.gateway_state (
  id int primary key,
  db text not null,
  fingerprint text,
  updated_at timestamptz
);
alter table public.gateway_state enable row level security;
