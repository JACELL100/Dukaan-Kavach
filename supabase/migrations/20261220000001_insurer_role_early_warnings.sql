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
