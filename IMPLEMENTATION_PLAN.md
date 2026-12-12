# Dukaan Kavach: Implementation Plan

**Hackathon:** Paytm Build for India AI Hackathon, Mumbai (offline round on Sun 20 Dec 2026; registration closes Wed 16 Dec 2026)
**Category:** 4. Insurance: from afterthought to default
**Problem statement:** Insurance for the merchant's business
**One-line pitch:** *We make insurance the default for every Paytm merchant, and that makes them lendable.*

---

## 0. Decisions to know before writing any code

| # | Decision | Why |
|---|---|---|
| 1 | **Use Groq (groq.com), not Grok (xAI).** Groq is the main LLM provider, with OpenRouter's free models as fallback. The LLM layer is provider-agnostic, so an xAI Grok key can be added later if you have one. | Groq has a free tier; xAI's Grok API is paid. All three expose OpenAI-compatible endpoints, so one client works for all of them. |
| 2 | **Solana devnet**, not testnet. | Devnet has a working faucet, is stable, and is where developer apps live. Testnet is for validator testing. |
| 3 | **Paytm merchant transactions are simulated; the rest of the data is real.** See §4. | No public source of real merchant sales exists. The simulator is driven by **real weather history**, so the backtest numbers come from real rain and heat days. Tell the judges this; it earns trust. |
| 4 | **Solana and Anchor are built inside WSL2 (Ubuntu) on Windows.** | The Anchor/Solana toolchain is only reliable on Linux or macOS. |
| 5 | **The free Render plan sleeps after about 15 minutes idle.** Scheduled jobs run from **GitHub Actions cron** calling protected endpoints, not an in-process scheduler. | A sleeping server can't run timers. GitHub Actions cron is free. |
| 6 | **No PyTorch or other heavy ML on Render** (512 MB RAM). Models are trained offline and loaded as small artifacts. Speech-to-text uses **Groq's hosted Whisper**. | Keeps the backend under the free tier's memory limit and fast to start. |
| 7 | **Text-to-speech is the browser's Web Speech API (hi-IN).** Pre-generated audio files are the fallback. | Free, needs no server, and Chrome ships Hindi voices. |
| 8 | **The blockchain stores only hashes and amounts. No tokens, no crypto payouts, no merchant wallets, no personal data.** | Keeps the RBI/IRDAI and DPDP story clean. Money moves only on simulated UPI/settlement rails. |
| 9 | **Real business names are never used.** Merchant locations come from real OpenStreetMap shop coordinates, but names are generated (e.g. "Kirana · M-1042 · Kurla W"). | Attaching made-up financial data to real, named businesses would be misleading. |

---

## 1. What we're building

Dukaan Kavach is **income-loss cover that pays automatically when a defined event happens** ("parametric" cover), for Paytm Soundbox/POS merchants. AI does three jobs that make up the product:

1. **Price it.** Predict each shop's normal daily income from its Paytm sales history and set a personal cover amount and premium.
2. **Detect it.** Spot a disruption across an area: real rainfall and heat thresholds, real news events, and a sales drop across that area.
3. **Pay it.** Work out the loss as the gap between forecast and actual sales, using the area's loss ratio. Pay the same day, cover that day's loan EMI, and announce the payout on the Soundbox in the merchant's language.

Every policy, trigger and payout is hashed and recorded on Solana, so it can be checked later.

**Remove-the-AI test:** without the income forecast there is no loss figure, so no payout and no product.

### Two trigger modes (one config flag: `TRIGGER_MODE`)
- **`weather_only` (the pilot mode, uses existing regulation).** The legal trigger is an IMD-style weather threshold, the kind of product insurers already file. AI sets the cover and calculates the payout. The area sales signal is computed and logged in **shadow mode** to build evidence.
- **`dual` (the full product, for after an IRDAI sandbox approval).** A payout fires only when a weather or news index **and** an area-wide sales drop both trigger.

The demo shows both modes and switches between them live.

---

## 2. Architecture

```
                         ┌───────────────────────────────────────────┐
                         │                Vercel (free)               │
                         │  Next.js app  (merchant PWA · ops console  │
                         │  · public proof page · Soundbox simulator) │
                         └───────┬──────────────────────┬────────────┘
                     REST (JWT)  │                      │ Supabase Realtime (read-only)
                                 ▼                      ▼
┌──────────────────────────────────────────┐   ┌──────────────────────────────┐
│            Render (free web service)     │   │        Supabase (free)        │
│  FastAPI                                  │◄─►│  Postgres + RLS · Auth (Google)│
│  ├─ ingest:   Open-Meteo, GDELT, RSS      │   │  Realtime · Storage (models)  │
│  ├─ ml:       forecaster, area detector,  │   └──────────────────────────────┘
│  │            pricing, anti-gaming        │
│  ├─ engine:   triggers → payouts → EMI    │   ┌──────────────────────────────┐
│  ├─ llm:      Groq / OpenRouter (events,  │──►│  Solana devnet                │
│  │            explanations, assistant)    │   │  Anchor program: kavach_ledger│
│  ├─ chain:    hash + record on Solana     │   └──────────────────────────────┘
│  └─ jobs:     /jobs/* (CRON_SECRET)       │
└───────────────▲──────────────────────────┘
                │  every 15–30 min
      ┌─────────┴─────────┐
      │  GitHub Actions    │   (free cron: ingest weather/news, run triggers,
      │  scheduled workflow│    deduct premiums, keep the service warm)
      └────────────────────┘
```

**Data flow for one disruption:**
Open-Meteo (real rain) + GDELT (real news) → `events` → trigger engine compares the area's expected and actual sales → `triggers` row → payouts calculated per policy → EMI covered → `payouts` rows → hash recorded on Solana → Supabase Realtime pushes to the dashboard, the merchant app and the Soundbox simulator → the Soundbox speaks.

---

## 3. Tech stack (all free)

| Layer | Choice | Notes |
|---|---|---|
| Frontend | **Next.js (latest stable, App Router) + TypeScript** | Deployed on Vercel Hobby |
| UI | **Tailwind CSS, shadcn/ui, Radix, Framer Motion, lucide-react** | Apple-like look and feel (see §9) |
| Font | **Geist Sans/Mono** (free) with `-apple-system` first in the font stack | Apple devices get SF Pro automatically |
| Maps | **MapLibre GL JS + OpenFreeMap tiles** (free, no key) | Clean "positron"-style basemap |
| Charts | **Recharts** (or Tremor) | Restrained, single accent colour |
| i18n | **next-intl**: English, Hindi, Marathi | Merchant app defaults to Hindi |
| Auth | **Supabase Auth, Google provider** | Google Cloud OAuth client (free) |
| Backend | **FastAPI, Pydantic v2, httpx, uvicorn** | Deployed on Render free tier |
| Database | **Supabase Postgres + RLS + Realtime + Storage** | Migrations via Supabase CLI |
| ML | **pandas, numpy, scikit-learn, LightGBM, joblib** | Trained offline; artifacts in Supabase Storage |
| Holidays | **`holidays` Python package (India)** + a hand-made festival list (Diwali, Eid, Ganesh Chaturthi…) | Offline, free |
| LLM | **Groq** (Llama-family models), **OpenRouter** `:free` models as fallback | Model names live in config; check current free lists |
| Speech-to-text | **Groq Whisper** (`whisper-large-v3-turbo` or current equivalent) | Free tier |
| Text-to-speech | **Browser Web Speech API (hi-IN, mr-IN)**; fallback MP3s pre-generated with AI4Bharat Indic Parler-TTS (open source, on Colab or a Hugging Face Space) | |
| Blockchain | **Solana devnet, Anchor (Rust)**; Python client `solana` + `solders`; web client `@solana/web3.js` | Explorer: explorer.solana.com `?cluster=devnet` |
| CI/cron | **GitHub Actions** | Tests, plus a scheduled workflow for jobs |
| Testing | **pytest, Anchor tests (TypeScript/Mocha), Playwright** (demo-path smoke test) | |

---

## 4. Real data sources (all free)

| Data | Source | Key? | What we use it for |
|---|---|---|---|
| Live weather (hourly, 16-day forecast) | **Open-Meteo Forecast API** `api.open-meteo.com/v1/forecast` | No | Live trigger checks, "rain expected this week" banner |
| Historical weather (1940 → present) | **Open-Meteo Historical API** `archive-api.open-meteo.com/v1/archive` (ERA5) | No | 20+ years of trigger frequency per ward for **pricing**; the backtest; drives the sales simulator |
| River/flood discharge | **Open-Meteo Flood API** `flood-api.open-meteo.com/v1/flood` (GloFAS) | No | Extra flood signal on the risk map |
| News and disruption events | **GDELT DOC 2.0 API** `api.gdeltproject.org/api/v2/doc/doc` | No | Real news about bandhs, waterlogging, power cuts and curfews in Mumbai; classified by the LLM |
| News (backup) | **Google News RSS** search feeds | No | Second source for event detection |
| Disaster reports | **ReliefWeb API** `api.reliefweb.int` | No (needs `appname` parameter) | Large flood events, for the case study |
| Shop locations | **OpenStreetMap Overpass API** `overpass-api.de/api/interpreter` | No | Real coordinates of convenience, supermarket, chemist, bakery and tea shops in the chosen wards |
| Ward boundaries | **DataMeet Municipal Spatial Data** (GitHub, Mumbai/BMC wards GeoJSON); check the file exists, otherwise draw polygons from OSM admin boundaries | No | Map polygons, joining shops to wards |
| Pincodes → localities | **India Post pincode API** `api.postalpincode.in/pincode/{pin}` | No | Matching news locations ("Kurla", "Sion") to wards |
| Public holidays and festivals | `holidays` package + a curated festival calendar | No | Forecaster features |
| Official thresholds | **IMD definitions:** heavy rain 64.5–115.5 mm/day, very heavy 115.6–204.4 mm, extremely heavy ≥204.5 mm. Heatwave: max ≥40 °C with ≥4.5 °C above normal, or max ≥45 °C | — | Trigger thresholds |
| Market figures for the case study | Paytm investor-relations releases (device merchants, financial-services revenue) | — | Size of the prize |

**Simulated (said openly in the demo and the case study):**
- Merchant daily and hourly sales, and their Paytm share
- Settlement, premium deductions and payouts (a ledger in Postgres)
- Loans and EMIs
- Insurer underwriting decisions

Open-Meteo is free for non-commercial use, which covers a hackathon. Add a small attribution line in the footer for Open-Meteo, OpenStreetMap, OpenFreeMap and GDELT.

---

## 5. Repository structure (monorepo)

```
paytmwin/
├─ IMPLEMENTATION_PLAN.md
├─ README.md
├─ .github/workflows/
│  ├─ ci.yml                 # lint + tests (web, api, program)
│  └─ cron.yml               # scheduled calls to /jobs/* (+ keep-warm)
├─ apps/
│  ├─ web/                   # Next.js (Vercel root dir)
│  │  ├─ app/
│  │  │  ├─ (marketing)/page.tsx          # landing
│  │  │  ├─ m/…                           # merchant PWA
│  │  │  ├─ ops/…                         # insurer / lender console
│  │  │  ├─ proof/[kind]/[id]/page.tsx    # public verification
│  │  │  ├─ soundbox/page.tsx             # Soundbox simulator
│  │  │  └─ auth/callback/route.ts        # Supabase OAuth callback
│  │  ├─ components/ (ui/, charts/, map/, motion/)
│  │  ├─ lib/ (api.ts, supabase.ts, solana.ts, hash.ts, i18n.ts)
│  │  ├─ messages/ (en.json, hi.json, mr.json)
│  │  └─ public/audio/        # fallback TTS clips
│  └─ api/                   # FastAPI (Render root dir)
│     ├─ app/
│     │  ├─ main.py
│     │  ├─ config.py
│     │  ├─ deps.py           # auth (Supabase JWT via JWKS), db client
│     │  ├─ routers/ (merchant.py, ops.py, events.py, proof.py, assistant.py, jobs.py)
│     │  ├─ services/
│     │  │  ├─ ingest_weather.py, ingest_news.py
│     │  │  ├─ forecaster.py, area_detector.py, pricing.py, anti_gaming.py
│     │  │  ├─ trigger_engine.py, payout_engine.py, emi_shield.py
│     │  │  ├─ llm.py (provider-agnostic), event_agent.py, assistant.py, explainer.py
│     │  │  ├─ chain.py (Solana client), hashing.py (canonical JSON + SHA-256)
│     │  │  └─ simulator.py (live sales ticks)
│     │  └─ models/ (pydantic schemas)
│     ├─ tests/
│     ├─ requirements.txt
│     └─ render.yaml
├─ programs/
│  └─ kavach_ledger/          # Anchor workspace (built in WSL2)
│     ├─ Anchor.toml
│     ├─ programs/kavach_ledger/src/lib.rs
│     └─ tests/kavach_ledger.ts
├─ ml/
│  ├─ 01_fetch_real_data.py   # wards, OSM shops, Open-Meteo archive, holidays
│  ├─ 02_generate_sales.py    # weather-driven synthetic sales (seeded)
│  ├─ 03_train_forecaster.py
│  ├─ 04_backtest.py          # trigger precision/recall, loss ratio
│  ├─ 05_pricing_tables.py    # per-ward trigger frequency from 20+ yrs ERA5
│  └─ artifacts/              # forecaster.joblib, metrics.json (uploaded to Storage)
├─ supabase/
│  ├─ migrations/             # SQL schema + RLS
│  └─ seed/                   # demo users, demo merchants
└─ docs/
   ├─ case-study.md
   ├─ interview-kit.md
   ├─ demo-runbook.md
   └─ policy-wording.md       # the plain-language policy (also fed to the assistant)
```

---

## 6. Database schema (Supabase Postgres)

All money is stored as **integer paise** (`bigint`). All timestamps are `timestamptz` in UTC and shown in IST.

```sql
-- identity
profiles (id uuid pk references auth.users, role text check (role in ('merchant','ops')),
          merchant_id uuid null, full_name text, language text default 'hi', created_at)

-- geography
wards (code text pk, name text, geojson jsonb, centroid_lat float8, centroid_lon float8,
       flood_risk numeric, heat_risk numeric, trigger_freq_per_year numeric)

-- merchants & sales (simulated)
merchants (id uuid pk, display_name text, category text, ward_code text fk, lat float8, lon float8,
           pincode text, owner_user_id uuid null, is_demo bool, created_at)
daily_sales (merchant_id uuid fk, date date, amount_paise bigint, txn_count int,
             paytm_share numeric, primary key (merchant_id, date))
hourly_sales (merchant_id uuid fk, ts timestamptz, amount_paise bigint, primary key (merchant_id, ts))

-- real external data
weather_daily (ward_code text, date date, precip_mm numeric, tmax_c numeric, tmin_c numeric,
               apparent_tmax_c numeric, source text, primary key (ward_code, date))
weather_hourly (ward_code text, ts timestamptz, precip_mm numeric, temp_c numeric,
                apparent_temp_c numeric, primary key (ward_code, ts))
news_items (id uuid pk, source text, url text unique, title text, published_at timestamptz,
            raw jsonb, processed bool default false)

-- detected disruption events
events (id uuid pk, ward_code text, peril text check (peril in ('rain','heat','bandh','power','flood','other')),
        starts_at timestamptz, ends_at timestamptz, source text, confidence numeric,
        status text check (status in ('detected','confirmed','rejected')),
        details jsonb, explanation_en text, explanation_hi text, created_at)

-- ML outputs
forecasts (merchant_id uuid, date date, expected_paise bigint, p10_paise bigint, p90_paise bigint,
           model_version text, primary key (merchant_id, date, model_version))
fraud_flags (merchant_id uuid, date date, score numeric, reason text, primary key (merchant_id, date))

-- insurance
quotes (id uuid pk, merchant_id uuid, baseline_paise bigint, daily_cover_paise bigint,
        premium_daily_paise bigint, max_days int, risk_score numeric,
        explanation_hi text, explanation_en text, created_at, expires_at)
policies (id uuid pk, merchant_id uuid, quote_id uuid, status text, start_date date,
          waiting_until date, end_date date, daily_cover_paise bigint, premium_daily_paise bigint,
          max_days int, days_used int default 0, terms_hash text, chain_signature text, chain_pda text)
premiums (policy_id uuid, date date, amount_paise bigint, status text, primary key (policy_id, date))
triggers (id uuid pk, event_id uuid null, ward_code text, date date, mode text,
          index_name text, index_value numeric, threshold numeric,
          area_expected_paise bigint, area_actual_paise bigint, area_loss_ratio numeric,
          n_merchants int, fired bool, shadow bool, evidence_hash text, chain_signature text, chain_pda text)
payouts (id uuid pk, policy_id uuid, trigger_id uuid, baseline_paise bigint, area_loss_ratio numeric,
         amount_paise bigint, emi_covered_paise bigint, net_to_merchant_paise bigint,
         status text, calc_hash text, chain_signature text, chain_pda text, announced_at timestamptz)

-- lending (simulated)
loans (id uuid pk, merchant_id uuid, lender text, principal_paise bigint, daily_emi_paise bigint,
       outstanding_paise bigint, status text, created_at)
emi_ledger (loan_id uuid, date date, amount_paise bigint,
            status text check (status in ('paid','bounced','covered_by_kavach')), primary key (loan_id, date))

-- misc
chain_receipts (id uuid pk, kind text, ref_id uuid, signature text, pda text, cluster text, created_at)
chat_messages (id uuid pk, user_id uuid, role text, content text, lang text, created_at)
audit_log (id bigserial pk, actor text, action text, payload jsonb, created_at)
```

**Row-level security**
- `merchant` role: can `select` only rows where `merchant_id = (select merchant_id from profiles where id = auth.uid())`.
- `ops` role: can `select` everything.
- **Writes only from the backend** (service-role key). The browser never writes business data.
- Public proof page: a `security definer` view or an API endpoint exposes only the hashed fields.

**Realtime:** enable on `events`, `triggers`, `payouts`, `emi_ledger` and `hourly_sales` (demo wards only).

**Indexes:**
- `daily_sales (merchant_id, date desc)`
- `weather_daily (ward_code, date desc)`
- `payouts (policy_id)`
- `events (ward_code, starts_at desc)`

---

## 7. AI / ML design

### 7.1 Weather-driven sales simulator (`ml/02_generate_sales.py`)
- **Wards (6):** Kurla (L), Sion/Matunga (F-North), Dharavi (G-North), Andheri East (K-East), Chembur (M-West), Malad (P-North). This mixes known flood-prone and less flood-prone areas.
- **Merchants (~500):** coordinates taken from OSM shops in those wards. Categories: kirana, chemist, bakery/sweets, tea/snacks, mobile/recharge.
- **Base daily sales:** lognormal by category (e.g. kirana median ₹7,500).
- **Patterns:**
  - weekday effect
  - payday lift (days 1–7 of the month)
  - festival lifts (Diwali, Ganesh Chaturthi, Eid, Navratri)
  - slow trend
  - noise
- **Disruption effect, driven by real data:** for each ward and day, take the **real Open-Meteo rainfall and apparent temperature** (2023-01-01 → today). Apply an area-wide sales drop with a sigmoid curve, e.g. ~10% at 64 mm, ~45% at 115 mm, ~75% at 200 mm+. Heat reduces afternoon hourly sales. Each merchant gets some random variation around the area effect.
- **Realism extras:**
  - **Idiosyncratic closures:** about 1% of merchant-days (illness, a wedding).
  - **"Gamers":** about 2% of merchants who quietly move payments to another QR.
  - **Paytm share drift.**
- Fixed random seed for reproducibility. Writes to `daily_sales`, and `hourly_sales` for the last 14 days of the demo wards.
- **Live mode** (`services/simulator.py`): each job run appends hourly sales for "today" using **the real current weather**, so the live dashboard reacts to actual Mumbai conditions.

### 7.2 Income forecaster, the "loss adjuster" (`03_train_forecaster.py`)
- **Model:** one LightGBM model across all merchants, target `log1p(daily_sales)`. Also train quantile models for p10 and p90.
- **This is a counterfactual model:** it predicts what the shop would have sold *if nothing had gone wrong*.
  - Train **only on days without a disruption**.
  - **Same-day weather is not a feature.**
- **Features:**
  - day of week, day of month, payday flag
  - days to/after each major festival, holiday flag
  - merchant-level statistics: 28-day mean and median, same weekday's mean over the last 4 weeks, coefficient of variation
  - category and ward (one-hot)
  - lags 7, 14 and 28
- **Evaluation:** WAPE and MAPE on a time-based holdout (last 60 days). **Target: WAPE ≤ 15%.** Coverage of the p10–p90 band ≈ 80%.
- **Artifacts:** `forecaster.joblib` and `metrics.json`, uploaded to Supabase Storage `models/`, tagged with a `model_version` like `fc-2026-12-11-a`.
- The backend loads the model once at startup. A nightly job writes tomorrow's `forecasts`.

### 7.3 Area disruption detector (`services/area_detector.py`)
- For each ward and day: **area loss ratio (ALR)** = `1 − Σ actual / Σ expected` over merchants with a valid forecast.
- Robust z-score of the ALR against that ward's own history, using median and MAD.
- **Area signal fires** when: ALR ≥ 0.30, z ≥ 3, and at least 20 merchants are reporting.
- Intra-day version for the live demo: compare cumulative hourly actual sales against the expected curve.

### 7.4 Loss model for `weather_only` mode
- Fit the area loss ratio from rainfall (mm) and apparent max temperature with a gradient-boosting model over past ward-days.
- In the hackathon the training data is simulated. In the case study, explain that in production it would be fitted on Paytm's real data.
- Payout in this mode: `min(daily_cover, baseline × predicted_ALR)`. The AI still produces the loss figure.

### 7.5 Pricing (`05_pricing_tables.py`, `services/pricing.py`)
1. For each ward, use **20+ years of ERA5 daily weather** (real data, Open-Meteo archive) to count days per year over the trigger thresholds → λ (expected trigger days per year).
2. For each merchant: `baseline` = forecast median for a typical day. `daily_cover` = round to ₹100 of `0.35 × baseline`, capped between ₹1,000 and ₹5,000.
3. `expected_annual_payout = λ × E[min(cover, baseline × ALR | trigger)] × min(1, max_days/λ)`
4. `premium_daily = expected_annual_payout × (1 + loading) / 365`, with loading = 0.40, rounded up to ₹1 and kept between ₹2 and ₹9 a day.
5. The LLM writes a two-line explanation of the price in Hindi and English, using only the numbers given to it.

### 7.6 Anti-gaming model (`services/anti_gaming.py`)
- **Features:**
  - the merchant's actual/expected ratio against the ward's ratio, over 7 and 28 days
  - trend in Paytm share
  - number of days the merchant was down while the ward was normal
- **Model:** Isolation Forest plus simple rules. Writes `fraud_flags`.
- Gaming already can't raise a payout, because payouts use the **area** ALR. The flag stops a policy from being renewed and appears in the ops console.

### 7.7 LLM event agent (`services/event_agent.py`)
- **Every 30 minutes:**
  - Query GDELT DOC API and Google News RSS for Mumbai + (flood | waterlogging | bandh | curfew | power cut | heatwave | "heavy rain"), in English, Hindi and Marathi.
  - Store results in `news_items`.
  - Run the LLM with **strict JSON output**:
    ```json
    {"is_disruption": true, "peril": "bandh", "locations": ["Kurla","Sion"],
     "starts_at": "2026-12-12T09:00:00+05:30", "ends_at": "…", "severity": "high",
     "confidence": 0.86, "evidence": "one-sentence quote"}
    ```
- **Location matching:** a list of ward names plus locality names from OSM and India Post, then fuzzy matching (`rapidfuzz`).
- **Routing:** confidence ≥ 0.8 → `status='confirmed'`. 0.5–0.8 → a **human review queue** in the ops console. Below 0.5 → dropped.
- Responses are validated with Pydantic. Invalid JSON is retried once and then dropped.

### 7.8 Explainer and assistant (`services/explainer.py`, `assistant.py`)
- **Explainer:** turns a trigger or payout calculation into a two-sentence message in the merchant's language. The prompt receives only structured numbers and must not invent any.
- **Assistant (text and voice):**
  - Speech goes to Groq Whisper, which returns text and the detected language.
  - The LLM gets a system prompt containing the **full plain-language policy** (`docs/policy-wording.md`). It's short, so it fits in the context window and no vector search is needed.
  - It also gets the merchant's context: policy, last 5 payouts and triggers, loan.
  - It answers in the user's language and must say "I don't know" for anything outside the policy.
  - The browser reads the answer aloud with Web Speech.
- **LLM client (`services/llm.py`):**
  - One OpenAI-compatible client with an ordered provider list `LLM_PROVIDERS=groq,openrouter[,xai]`.
  - Timeouts: 15 s. Retries: 2 per provider, then fall through to the next provider.
  - Responses cached in memory by prompt hash, so demo replays are instant.

### 7.9 Trigger engine and payouts (`trigger_engine.py`, `payout_engine.py`, `emi_shield.py`)
```
for each ward, date:
  index_fired   = precip_mm ≥ 115.6  (IMD "very heavy")  OR heat rule  OR confirmed bandh/curfew event
  area_fired    = ALR ≥ 0.30 AND z ≥ 3 AND n ≥ 20
  fired = index_fired                     if TRIGGER_MODE = weather_only   (area_fired logged as shadow)
        = index_fired AND area_fired      if TRIGGER_MODE = dual
  write triggers row (+ evidence_hash) → record on chain

for each active policy in ward, past waiting period, days_used < max_days:
  alr      = area ALR (dual)  or  predicted ALR from loss model (weather_only)
  amount   = min(daily_cover, baseline × alr)   (rounded down to ₹10)
  emi      = today's EMI if merchant has an active loan (merchant consented to "EMI first")
  net      = amount − emi
  write payouts row (+ calc_hash) → mark emi_ledger 'covered_by_kavach' → record on chain
  → Realtime push → Soundbox announcement + explanation in merchant language
```
- **Idempotent:** a unique key on `(policy_id, trigger_id)`, so running the job twice can't pay twice.
- **Waiting period:** 7 days after purchase, so merchants can't buy cover the day before a forecast storm.
- **Caps:** `max_days` per policy year, and a per-event cap per ward (reinsurance-style; a config value).

---

## 8. Blockchain: `kavach_ledger` (Anchor, Solana devnet)

### 8.1 Purpose
A record that the insurer, the lender, the merchant and the regulator can all check, showing that:
1. the policy terms weren't changed after purchase,
2. the trigger fired on recorded evidence, and
3. the payout followed the published formula with a known model version.

### 8.2 Accounts (PDAs)
```rust
#[account] pub struct Config  { pub authority: Pubkey, pub bump: u8 }                         // seeds: ["config"]
#[account] pub struct PolicyAnchor {                                                          // seeds: ["policy", policy_id]
    pub policy_id: [u8; 16], pub terms_hash: [u8; 32], pub daily_cover_paise: u64,
    pub start_ts: i64, pub end_ts: i64, pub recorded_at: i64, pub bump: u8 }
#[account] pub struct TriggerRecord {                                                         // seeds: ["trigger", trigger_id]
    pub trigger_id: [u8; 16], pub ward: [u8; 8], pub peril: u8, pub mode: u8,
    pub index_value_milli: i64, pub threshold_milli: i64, pub area_loss_ratio_bps: u16,
    pub evidence_hash: [u8; 32], pub model_version: [u8; 16], pub recorded_at: i64, pub bump: u8 }
#[account] pub struct PayoutRecord {                                                          // seeds: ["payout", payout_id]
    pub payout_id: [u8; 16], pub policy: Pubkey, pub trigger: Pubkey,
    pub amount_paise: u64, pub calc_hash: [u8; 32], pub recorded_at: i64, pub bump: u8 }
```

### 8.3 Instructions
| Instruction | Who can call | Checks |
|---|---|---|
| `initialize()` | deployer | Creates `Config` with the backend's oracle key as `authority` |
| `anchor_policy(policy_id, terms_hash, daily_cover_paise, start_ts, end_ts)` | `authority` | `has_one = authority`; `start_ts < end_ts` |
| `record_trigger(trigger_id, ward, peril, mode, index_value_milli, threshold_milli, alr_bps, evidence_hash, model_version)` | `authority` | `alr_bps ≤ 10000` |
| `record_payout(payout_id, amount_paise, calc_hash)` | `authority` | `policy` and `trigger` accounts exist; `amount_paise ≤ policy.daily_cover_paise` (enforced on-chain) |

Each instruction emits an Anchor `event` for indexers. Records can't be changed: there are no update instructions, and each PDA can be created only once.

### 8.4 Hashing (same in Python and TypeScript)
- **Canonical JSON:** UTF-8, keys sorted, no whitespace, numbers as integers (paise, milli-units, basis points), timestamps as ISO-8601 UTC strings.
- `hash = SHA-256(canonical_json)`.
- The **public proof page** (`/proof/[kind]/[id]`):
  1. fetches the record from the API,
  2. **recomputes the hash in the browser**,
  3. reads the PDA directly from devnet with `@solana/web3.js`,
  4. shows ✅ when the two hashes match, with a link to Solana Explorer.

### 8.5 Python client (`services/chain.py`)
- Uses `solana` + `solders`. Builds Anchor instructions by hand:
  - discriminator = `sha256("global:<ix_name>")[:8]` + Borsh-encoded arguments (`struct.pack`, little-endian).
  - PDAs via `Pubkey.find_program_address`.
- The oracle keypair is loaded from the env var `SOLANA_KEYPAIR_JSON`, as a JSON array.
- **Failure handling:** if devnet is slow or down, the database write still succeeds with `chain_signature = null`. A retry job records it on chain later. The demo never blocks on the chain.

### 8.6 Build and deploy (in WSL2 Ubuntu)
```bash
# one-time toolchain (follow current official Solana/Anchor install docs)
sh -c "$(curl -sSfL https://release.anza.xyz/stable/install)"     # Solana CLI (Agave)
cargo install --git https://github.com/coral-xyz/anchor avm --force && avm install latest && avm use latest

solana config set --url devnet
solana-keygen new -o ~/.config/solana/deployer.json
solana airdrop 2   # or https://faucet.solana.com (rate-limited; repeat across days)
solana-keygen new -o oracle.json       # backend signer; fund with ~1 SOL

cd programs/kavach_ledger
anchor build && anchor keys sync && anchor build
anchor test                            # local validator
anchor deploy --provider.cluster devnet
# then call initialize() with oracle pubkey as authority; copy IDL to apps/web/lib/idl/
```
**Cost on devnet:** each record costs about 0.0015–0.003 SOL in rent. ~200 policies plus triggers and payouts fit within about 1 SOL. Record on-chain only the **demo merchants'** policies (~30) plus every trigger and payout.

*Production note for the case study:* at scale, write one daily **Merkle root** of all policies and payouts to the chain, and give each merchant a Merkle proof. The design doesn't depend on Solana and could move to a private (permissioned) ledger if partners require it.

---

## 9. Frontend: Apple-like design system

### 9.1 Principles
- **Quiet, confident, spacious.** Lots of white space, one accent colour, large clear numbers, nothing decorative that doesn't carry meaning.
- **Content first:** each screen answers one question, e.g. "Am I protected today?" or "What happened in Kurla?".
- **Motion has a purpose:** spring transitions of 200–400 ms. Numbers count up. Cards rise in on scroll. Respect `prefers-reduced-motion`.

### 9.2 Tokens
| Token | Light | Dark |
|---|---|---|
| Background | `#FBFBFD` | `#000000` |
| Surface (card) | `#FFFFFF` + `shadow: 0 1px 2px rgb(0 0 0/.04), 0 8px 24px rgb(0 0 0/.06)` | `#1C1C1E` |
| Text primary / secondary | `#1D1D1F` / `#6E6E73` | `#F5F5F7` / `#A1A1A6` |
| Accent (single) | `#0071E3` | `#2997FF` |
| Status | success `#34C759`, warning `#FF9F0A`, danger `#FF3B30` (used sparingly) | same |
| Radius | cards 24px, buttons 980px (pill), inputs 12px | |
| Type | Geist / SF: hero 56–80px `tracking-tight`, H2 32–40px, body 17px, captions 13px, numbers `tabular-nums` | |
| Glass | sticky nav `backdrop-blur-xl bg-white/70` | `bg-black/60` |

Use your own "Dukaan Kavach" brand: a wordmark and a shield glyph. Don't copy Paytm logos or brand assets; just write "Built for Paytm merchants".

### 9.3 Screens

**Public**
- `/`: landing page.
  - Hero line: *"When the shop shuts, the money doesn't."*
  - A live counter ("₹ protected today", from the database).
  - Three-step explainer with scroll animation.
  - "See it live" buttons for the demo personas.
- `/proof/[kind]/[id]`: verification card showing the hash match, Explorer link and plain-language explanation.
- `/soundbox`: a realistic Soundbox shown in CSS/SVG.
  - Subscribes to Realtime `payouts` for the demo merchant and speaks in Hindi via Web Speech.
  - Has a big "Enable sound" button, because browsers block audio until the user interacts.

**Merchant PWA (`/m`, mobile-first; shown inside a phone frame on desktop)**
- `/m/onboard`: 3 steps:
  1. "We studied your last 6 months" (animated sales chart)
  2. "Your cover" (cover per day, days per year, ₹/day, AI explanation in Hindi)
  3. One tap to accept, a consent checkbox (DPDP), then the "recorded on chain" tick.
- `/m`: home.
  - Big status card ("Protected today ✓ · Kurla · Rain risk: Low").
  - **"Shop pulse"** chart: expected vs actual sales today (live).
  - Latest payout. Weather strip (real Open-Meteo forecast).
- `/m/payouts`: timeline of payouts, each with an explanation and a **Proof** link.
- `/m/loan`: loan card and EMI calendar, with days marked **"Kavach ne bhari"** ("paid by Kavach").
- `/m/assistant`: chat with a hold-to-talk mic. Answers are spoken back.
- `/m/policy`: plain-language policy, with a language toggle.

**Ops console (`/ops`, desktop)**
- `/ops`: overview.
  - KPI row: active policies, premium written, payouts, loss ratio, failed EMIs avoided.
  - **Full-width MapLibre map** of ward polygons, shaded by live risk, with pulsing event markers.
- `/ops/events`: real-time event feed (weather, news, area signal) and the **review queue** with confirm/reject buttons.
- `/ops/triggers/[id]`: the decision screen.
  - Index value vs threshold.
  - Area expected vs actual chart.
  - ALR, list of merchants, payouts.
  - The LLM explanation and the chain record.
- `/ops/replay`: pick a **real past date** (a list of the top 10 heaviest-rain days found by querying the archive) and a ward, then "Replay". This streams the day hour by hour so the whole flow happens live.
- `/ops/backtest`: 2–3 years of real weather.
  - Trigger days per ward.
  - Precision/recall of the area signal against simulated "truth".
  - Premiums vs payouts (loss ratio).
- `/ops/lender`: lender simulation.
  - Approval rate and expected loss for flood-prone wards, with and without Kavach (labelled "simulated").
- `/ops/settings`: switch `TRIGGER_MODE`, thresholds, model version (read-only in production).

**Common quality bar:**
- Skeleton loaders; no layout shift.
- Keyboard focus rings.
- Light and dark mode.
- Lighthouse ≥ 90 on landing and merchant home.
- Every number in the UI comes from the API, with nothing hard-coded, except labels marked "simulated".

---

## 10. Backend API (FastAPI, `/v1`)

**Auth:**
- The frontend sends the Supabase access token (`Authorization: Bearer`).
- The backend verifies it with **Supabase's JWKS** (`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`), or falls back to `supabase.auth.get_user(token)`.
- Role comes from `profiles`. Emails listed in `OPS_EMAILS` are made `ops` on first login.

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/health` | public | Status, model version, chain reachability |
| GET | `/v1/me` | any | Profile + linked merchant |
| POST | `/v1/merchants/claim-demo` | merchant | Link the logged-in Google user to a demo merchant (for judges trying it) |
| GET | `/v1/merchants/{id}/pulse?date=` | owner/ops | Expected vs actual (hourly) |
| GET | `/v1/merchants/{id}/history?days=180` | owner/ops | Daily sales + forecasts |
| POST | `/v1/quotes` | merchant | Generate quote (pricing + explanation) |
| POST | `/v1/policies` | merchant | Accept quote → policy → record on chain |
| GET | `/v1/policies/{id}` | owner/ops | Policy details |
| GET | `/v1/payouts?merchant_id=` | owner/ops | Payout timeline |
| GET | `/v1/loans?merchant_id=` | owner/ops | Loan + EMI ledger |
| POST | `/v1/assistant/chat` | merchant | Text Q&A |
| POST | `/v1/assistant/voice` | merchant | Audio (webm) → Whisper → answer text |
| GET | `/v1/weather/{ward}` | any | Live + 7-day forecast (cached 15 min) |
| GET | `/v1/ops/kpis` | ops | KPI row |
| GET | `/v1/ops/map` | ops | Ward GeoJSON + live risk + events |
| GET | `/v1/events?status=` | ops | Event feed |
| POST | `/v1/events/{id}/review` | ops | Confirm / reject |
| GET | `/v1/triggers/{id}` | ops | Decision details |
| POST | `/v1/ops/replay` | ops | `{date, ward_code, speed}` → streams a historical day |
| GET | `/v1/ops/backtest` | ops | Precomputed backtest JSON |
| GET | `/v1/ops/lender-sim` | ops | With/without Kavach approval curves |
| GET | `/v1/proof/{kind}/{id}` | public | Canonical JSON, hash, PDA, signature |
| POST | `/jobs/ingest-weather` | `CRON_SECRET` | Open-Meteo hourly → `weather_hourly/daily` |
| POST | `/jobs/ingest-news` | `CRON_SECRET` | GDELT/RSS → `news_items` → event agent |
| POST | `/jobs/tick-sales` | `CRON_SECRET` | Live simulator tick |
| POST | `/jobs/run-triggers` | `CRON_SECRET` | Trigger engine → payouts → chain |
| POST | `/jobs/daily` | `CRON_SECRET` | Forecasts for tomorrow, premium deduction, anti-gaming, chain retries |

Plus: CORS allow-list (the Vercel domain and localhost), `slowapi` rate limits on LLM endpoints, structured JSON logs, and a global exception handler that never leaks stack traces.

---

## 11. Deployment (all free tiers)

### 11.1 Supabase
1. Create a project (Mumbai region `ap-south-1` if offered).
2. `supabase link` → `supabase db push` (migrations). Run `supabase/seed` once.
3. **Google Auth:**
   - In Google Cloud Console, create an OAuth client (Web).
   - Authorized redirect URI: `https://<project-ref>.supabase.co/auth/v1/callback`.
   - In Supabase → Auth → Providers → Google, paste the client ID and secret.
   - Add the Vercel URL and `http://localhost:3000` to **Redirect URLs**.
4. Enable Realtime on the tables in §6. Create the Storage bucket `models` (private).
5. The free project pauses after a week without activity. The cron workflow keeps it active.

### 11.2 Render (FastAPI)
- `apps/api/render.yaml`: runtime Python, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/health`, plan free, region Singapore.
- Env vars in §11.5. A cold start takes ~30–60 s: open `/health` **10 minutes before presenting**.
- The cron workflow also pings `/health` every 14 minutes during the event week. One always-on free service fits within Render's monthly free hours.

### 11.3 Vercel (Next.js)
- Import the repo. Root directory `apps/web`. Framework Next.js. Add env vars. Production branch `main`.
- After the first deploy, add the production URL to Supabase redirect URLs and to the backend's `CORS_ORIGINS`.

### 11.4 GitHub Actions
- `ci.yml`: on every PR/push run `ruff` + `pytest` (api), `tsc` + `eslint` + `next build` (web), and the Anchor build/test (Ubuntu runner).
- `cron.yml`:
  ```yaml
  on:
    schedule: [{ cron: "*/15 * * * *" }]   # GitHub may delay a few minutes; fine for us
    workflow_dispatch: {}
  jobs:
    tick:
      runs-on: ubuntu-latest
      steps:
        - run: |
            for p in ingest-weather tick-sales run-triggers; do
              curl -fsS -X POST -H "X-Cron-Secret: ${{ secrets.CRON_SECRET }}" "${{ secrets.API_URL }}/jobs/$p"
            done
  ```
  Add separate schedules: `ingest-news` every 30 minutes, `daily` at 00:30 IST (19:00 UTC).

### 11.5 Environment variables
**Web (Vercel):**

`NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (or publishable key), `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SOLANA_RPC=https://api.devnet.solana.com`, `NEXT_PUBLIC_PROGRAM_ID`, `NEXT_PUBLIC_DEMO_MERCHANT_ID`

**API (Render):**

`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` (secret), `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `XAI_API_KEY` (optional), `LLM_PROVIDERS=groq,openrouter`, `LLM_MODEL_FAST`, `LLM_MODEL_SMART`, `SOLANA_RPC_URL`, `SOLANA_KEYPAIR_JSON`, `PROGRAM_ID`, `CRON_SECRET`, `CORS_ORIGINS`, `TRIGGER_MODE=weather_only`, `OPS_EMAILS`, `MODEL_VERSION`

Never commit `.env*` or keypairs. Keep `.env.example` files with empty values.

---

## 12. Testing and verification

- **Unit (pytest):**
  - payout formula (caps, rounding, max days, waiting period, idempotency)
  - pricing bounds
  - ALR and z-score
  - canonical-JSON hashing: the **same vectors are tested in Python and TypeScript**
  - LLM JSON validation
- **Program (Anchor tests):**
  - unauthorised signer rejected
  - duplicate PDA rejected
  - `amount_paise > daily_cover` rejected
  - records read back match the inputs
- **ML:**
  - `metrics.json` saved with every training run
  - CI fails if WAPE > 20%
  - the backtest notebook writes `backtest.json` for `/ops/backtest`
- **End-to-end (Playwright):** the exact demo path. Landing → Google login (test user) → onboard → accept → replay a rain day → payout appears → Soundbox page receives it → proof page shows ✅.
- **Load sanity:** the replay of 500 merchants × 24 hours finishes in < 60 s on Render's free tier.

---

## 13. Build schedule (today is Mon 7 Dec 2026)

**Non-code track, running in parallel (owned by the pitch lead):**
- **Mon 7:** register the team on devSemble (team lead's email). Write the one-page idea.
- **Wed 9:** **submit the one-page idea** (well before the 16 Dec deadline).
- **8–13 Dec:** **20 shopkeeper interviews** (Kurla, Sion, Andheri E) using `docs/interview-kit.md`, plus one consented video clip.
- **14–18 Dec:** `docs/case-study.md`: customer and evidence, market, why Paytm, regulatory route, business case, risks, pilot.
- **19 Dec:** pitch rehearsals.

**Engineering track:**

| Day | Date | Deliverable (each day ends deployed) |
|---|---|---|
| 1 | Tue 8 | Monorepo, Next.js + FastAPI skeletons **deployed** to Vercel/Render. Supabase project + migrations + Google Auth working end-to-end. CI green |
| 2 | Wed 9 | `01_fetch_real_data.py`: wards, OSM shops, Open-Meteo archive (2003→today), holidays → Supabase. Weather ingest job live |
| 3 | Thu 10 | `02_generate_sales.py` (weather-driven, seeded) loaded. Top-10 rain days list. Pricing tables from ERA5 |
| 4 | Fri 11 | Forecaster trained (WAPE ≤ 15%), area detector, loss model, anti-gaming. Artifacts in Storage. `backtest.json` |
| 5 | Sat 12 | Trigger engine, payout engine, EMI shield, jobs + GitHub cron. Anchor program written + tests passing locally (WSL2) |
| 6 | Sun 13 | Program **deployed to devnet**, `initialize` done. Python chain client. `/proof` API. Chain retry job |
| 7 | Mon 14 | Design system + landing + merchant onboarding/home (Hindi default) |
| 8 | Tue 15 | Ops console: map, events, trigger details, **replay**. Realtime wiring |
| 9 | Wed 16 | LLM event agent (GDELT/RSS + review queue), explainer, assistant (text + voice), **Soundbox simulator** |
| 10 | Thu 17 | Loan/EMI screens, lender sim, backtest page, proof page with hash checked in the browser, dark mode, polish |
| 11 | Fri 18 | Playwright demo path, bug bash, performance, recorded backup video, fallback audio, demo runbook |
| 12 | Sat 19 | **Code freeze at noon.** 5 full rehearsals on the deployed stack + 1 on localhost (fallback) |
| — | Sun 20 | Event. Warm up Render 10 minutes before. Hotspot ready. Video ready |

**Suggested split for a team of four:**
- **A (ML):** §7.1–7.6 + backtest.
- **B (backend):** §7.7–7.9, §10, jobs.
- **C (frontend):** §9.
- **D (chain + DevOps + pitch):** §8, §11, interviews, case study.

With a smaller team, merge C+D and drop the stretch goals.

---

## 14. Demo script (3 minutes) and fallbacks

1. **Landing (10 s):** the live "₹ protected today" counter, then "See it live".
2. **Merchant onboarding (40 s):**
   - Persona *Kirana · Kurla W*; the app is in Hindi.
   - AI studies 6 months of sales, then the quote appears: "₹2,000/day protected, up to 5 days a year, ₹3/day".
   - Accept → the "recorded on Solana" tick.
3. **Ops replay (50 s):**
   - Choose a **real past very-heavy-rain day** in Kurla and click Replay.
   - The map pulses and the area's actual sales fall below expected through the day.
   - A real news headline arrives in the event feed (the LLM classifies it: "waterlogging, Kurla, 0.88").
4. **Trigger decision (30 s):** rain 1xx mm ≥ 115.6 → fired. ALR 0.68 (shadow → dual). Payout calculated. The plain-language explanation is shown.
5. **Soundbox (15 s):** the simulator says, in Hindi: *"Dukaan Kavach: baarish se hue nuksaan ke liye ₹2,000 aapke khaate mein bheje gaye. Aaj ki EMI bhi bhar di gayi hai."*
6. **Merchant loan screen (15 s):** "Aaj ki EMI Kavach ne bhari". Then the lender view: approval rate in flood-prone wards with and without Kavach (simulated).
7. **Proof (10 s):** tap Proof → the hash matches in the browser → Solana Explorer.
8. **Anti-gaming (10 s):** a merchant switches off their QR on a normal day → no area trigger → no payout, and the merchant is flagged.

**Fallbacks:**
- If the internet is slow, run localhost (`uvicorn` + `next start`) against the same Supabase.
- If Supabase is unreachable, use the local Postgres dump (`supabase start`).
- If an LLM is slow, the cached responses for the replay day are used automatically.
- If devnet is slow, the proof page shows the pending state, with an earlier confirmed record to show instead.
- If audio is blocked, play the pre-generated MP3.
- If everything fails, play the 3-minute recorded video.

---

## 15. Case-study content (what the panel asked for → where it comes from)

| Requirement | Source in this project |
|---|---|
| Customer and problem **with evidence** | 20 interviews (quotes, % who missed income or EMI, willingness to pay), real IMD-threshold rain/heat day counts per ward from ERA5 |
| Market and capture | Paytm device-merchant base (latest IR release) × premium; 3% capture in 24 months; plus lending and payment-share effects |
| Why Paytm | Live sales data, control of settlement, Soundbox voice channel, merchant lending book, insurance distribution arm |
| Regulatory and partner route | Partner general insurer + Paytm's insurance broking arm (confirm licence). Pilot on a weather-index trigger (an existing product type). IRDAI sandbox for the dual trigger. Merchant mandate for premium deductions from settlement and for "EMI first" payouts. DPDP consent. No crypto; only hashes on-chain |
| Business case | Premium economics from `/ops/backtest`, retention, payment share, lender credit-cost reduction from `/ops/lender` |
| Key risks | Basis risk, adverse selection (waiting period), fraud (area ALR), data/consent, partner appetite, model drift |
| Pilot | Backtest on Paytm history first. Then 60 days with 2,000 Soundbox merchants in a heat-belt city, Apr–May 2027. **One metric: % of offered merchants still paying on day 60. Target ≥ 5%; below 2% kills the idea.** Guardrail: trigger precision ≥ 90% |

---

## 16. Risks and mitigations (engineering)

| Risk | Mitigation |
|---|---|
| Render cold start or 512 MB limit | Small models, lazy imports, warm-up ping, localhost fallback |
| LLM rate limits on free tiers | Provider fallback chain, response cache, prompts kept short, events processed in batches |
| Devnet faucet limits / RPC hiccups | Fund early (days 1–6), record only demo merchants on-chain, retry queue, non-blocking writes |
| GDELT returns nothing relevant on demo day | Replay uses stored real headlines for that historical date (fetched in advance from GDELT) |
| ERA5 is coarse (~25 km): wards look alike | Also use Open-Meteo's higher-resolution historical-forecast models where available. Ward differences also come from the flood-risk layer (GloFAS + elevation). Explain this openly |
| Judges question the simulated sales | Say so up front. Show that it's driven by real weather, and that the pipeline is built to take Paytm's real data unchanged |
| Scope creep | Stretch goals only after Day 10 |

## 17. Stretch goals (only if ahead of schedule)
- Daily Merkle-root batching + per-merchant Merkle proof (§8.6 note)
- Photo-based stock-damage add-on claim (vision LLM triage) for losses the trigger misses
- WhatsApp-style chat UI and a full Marathi voice flow
- Heat cover with hourly afternoon-sales modelling for street vendors
- Installable PWA (offline policy card)

---

## 18. Definition of done
- [ ] Vercel, Render, Supabase and the devnet program are all live; Google login works on the production URL
- [ ] Real weather and news are ingested on schedule; the replay works for at least 3 real historical days
- [ ] Forecaster WAPE ≤ 15% on holdout; backtest page populated
- [ ] Quote → policy → trigger → payout → EMI covered → Soundbox speaks → proof ✅ works end-to-end on production
- [ ] Hindi works across the merchant app and the assistant (voice in and out)
- [ ] Playwright demo-path test is green; backup video recorded
- [ ] Case study, interview evidence and one-page idea are complete; the team has rehearsed ≥ 5 times
