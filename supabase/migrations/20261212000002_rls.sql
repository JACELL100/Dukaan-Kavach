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
