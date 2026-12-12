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
