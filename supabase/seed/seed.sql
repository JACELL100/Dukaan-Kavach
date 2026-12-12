-- Seed: application settings only. Business data (wards, merchants, simulated sales, loans, weather)
-- is loaded by `python ml/06_load_db.py`, which reads the real-data caches in ml/data/.
-- Demo users are created by signing in with Google; emails in OPS_EMAILS become ops on first login.
insert into public.app_settings (key, value) values
  ('trigger_mode', '"weather_only"'::jsonb)
on conflict (key) do nothing;
