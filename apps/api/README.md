# Dukaan Kavach API (FastAPI)

Endpoints and JSON shapes: **[API_CONTRACT.md](API_CONTRACT.md)**. Interactive docs: `http://localhost:8000/docs`.

## What is real and what is simulated
Real (free sources, no keys): Open-Meteo forecast/archive (ERA5)/flood (GloFAS), GDELT DOC 2.0, Google News RSS,
OSM Overpass shop coordinates, DataMeet BMC ward boundaries, India Post pincodes, `holidays` (India/MH).
Simulated (no public source): merchant sales, Paytm share, loans/EMIs, premiums, payouts/settlement. They are generated
by a seeded simulator **driven by real Open-Meteo weather** and are labelled `"simulated": true` in responses.

## Local run (Windows PowerShell or bash; Python 3.11)
```bash
cd apps/api
pip install -r requirements-dev.txt
cp .env.example .env            # fill in what you have; everything is optional

# 1) data + models (one time, ~10 min; all real-data fetches are cached in ml/data/)
cd ../../ml
python 01_fetch_real_data.py     # wards, OSM shops, elevation, pincodes, Open-Meteo 2003->today, holidays, GDELT
python 02_generate_sales.py      # seeded, weather-driven simulated sales/loans
python 03_train_forecaster.py    # LightGBM counterfactual + loss model -> ml/artifacts/metrics.json
python 05_pricing_tables.py      # per-ward lambda from 20+ yrs ERA5
python 04_backtest.py            # -> ml/artifacts/backtest.json
python 06_load_db.py             # -> Supabase if DATABASE_URL set, else apps/api/data/local.db (SQLite)
python 06_load_db.py --sqlite    #    force the local SQLite fallback

# 2) API
cd ../apps/api
uvicorn app.main:app --reload --port 8000
```

### Database selection
* `DATABASE_URL` set → Supabase Postgres (transaction pooler on 6543 is fine; prepared statements are disabled).
* `DATABASE_URL` empty → **SQLite fallback** at `apps/api/data/local.db` (`LOCAL_DB_PATH`). The schema is generated
  from `supabase/migrations/*_schema.sql`, so both stay identical. No Realtime in SQLite mode (poll or use the replay SSE).
  Run with SQLite even when `.env` has a DATABASE_URL: `DATABASE_URL= uvicorn app.main:app --port 8000` (bash).

### Supabase schema
```bash
python supabase/apply.py            # rebuild supabase/all.sql from migrations + seed
python supabase/apply.py --apply    # apply all.sql to DATABASE_URL (idempotent; safe to re-run)
# or: supabase link && supabase db push ; or paste supabase/all.sql into the SQL editor
```

### Dev auth bypass (frontend testing without Google)
Start the API with `DEV_AUTH=1` and send `X-Dev-User: merchant` or `X-Dev-User: ops`
(for `EventSource`, use `?dev_user=ops`). The dev merchant is auto-linked to the Kurla demo kirana.
Never enable `DEV_AUTH` in production.

### Tests and smoke test
```bash
python -m pytest -q                                   # 69 tests, offline (temp SQLite, no keys)
CRON_SECRET=... bash scripts/smoke.sh http://localhost:8000   # curls every endpoint (server must run with DEV_AUTH=1)
SMOKE_AUDIO=question.wav bash scripts/smoke.sh ...    # also exercises Groq Whisper
```

## Environment variables (all optional)
| Var | Effect when missing |
|---|---|
| `DATABASE_URL` | SQLite fallback |
| `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` | Bearer-token auth disabled (401 with a clear message); dev bypass still works |
| `SUPABASE_JWT_SECRET` | Only for legacy HS256 projects; JWKS (ES256/RS256) is used otherwise |
| `SUPABASE_SERVICE_ROLE_KEY` | Model artifacts are not uploaded to Storage by the loader |
| `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `HF_API_TOKEN`, `XAI_API_KEY` | LLM fallback chain (`LLM_PROVIDERS`, HF auto-appended last). None → deterministic templates. Voice (Whisper) needs `GROQ_API_KEY` → 503 with a clear message otherwise |
| `PROGRAM_ID`, `SOLANA_KEYPAIR_JSON`, `SOLANA_RPC_URL` | Chain writes are no-ops (`chain.status = "disabled"`) |
| `CRON_SECRET` | `/jobs/*` return 503 (unless `DEV_AUTH=1`) |
| `OPS_EMAILS` | Nobody becomes `ops` on Google login |
| `TRIGGER_MODE` | `weather_only` (switchable at runtime via `POST /v1/ops/settings`) |

## Solana (programs/kavach_ledger is owned/deployed separately)
`app/services/chain.py` builds Anchor instructions by hand (`sha256("global:<ix>")[:8]` + Borsh LE args).
Account order it sends — the program's `#[derive(Accounts)]` structs must match:
* `anchor_policy`, `record_trigger`: `config`, `<target PDA>` (init, mut), `authority` (signer, mut), `system_program`
* `record_payout`: `config`, `policy`, `trigger`, `payout` (init, mut), `authority` (signer, mut), `system_program`
Seeds: `["config"]`, `["policy", uuid16]`, `["trigger", uuid16]`, `["payout", uuid16]`.
Writes are queued in `chain_receipts` and sent in a background thread; `/jobs/chain-retry` and `/jobs/daily` retry.
Only demo merchants' policies/payouts (+ every fired trigger) go on-chain.

## Deploy (Render free)
`render.yaml` (root dir `apps/api`). Set secrets in the dashboard. `ml/artifacts/` must be committed (≈4.5 MB).
GitHub Actions: `.github/workflows/ci.yml` (ruff, pytest incl. WAPE gate) and `cron.yml` (needs repo secrets
`API_URL`, `CRON_SECRET`).
