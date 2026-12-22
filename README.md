<div align="center">

<img src="apps/web/app/icon.svg" width="88" alt="Dukaan Kavach logo" />

# Dukaan Kavach

### Income cover that pays itself, for every Paytm Soundbox merchant

When heavy rain or a heatwave shuts a street's shops, the cover pays the same day, without a claim.<br/>
It pays that day's loan EMI first and announces the money on the shop's Soundbox in Hindi.

<br/>

[![Live app](https://img.shields.io/badge/Live_app-dukaan--kavach.vercel.app-111?style=for-the-badge&logo=vercel)](https://dukaan-kavach.vercel.app)
[![API](https://img.shields.io/badge/API_docs-Render-111?style=for-the-badge&logo=render)](https://dukaan-kavach-api.onrender.com/docs)
[![Models](https://img.shields.io/badge/Models-Hugging_Face-111?style=for-the-badge&logo=huggingface)](https://huggingface.co/JacellJamble/dukaan-kavach-models)
[![Solana](https://img.shields.io/badge/Proof-Solana_devnet-111?style=for-the-badge&logo=solana)](https://explorer.solana.com/address/2YGG7VoEx5FzF6BVe97fAz5WajynxPXcAEbonhqjnvnQ?cluster=devnet)

![Next.js](https://img.shields.io/badge/Next.js_16-000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React_19-20232a?logo=react&logoColor=61dafb)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Postgres](https://img.shields.io/badge/Supabase_Postgres-3ecf8e?logo=supabase&logoColor=white)
![LightGBM](https://img.shields.io/badge/LightGBM-9cf)
![scikit-learn](https://img.shields.io/badge/scikit--learn-f7931e?logo=scikitlearn&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-LLM_+_Whisper-f55036)
![Anchor](https://img.shields.io/badge/Anchor-Solana-9945ff?logo=solana&logoColor=white)

**Paytm Build for India AI Hackathon 2026** · Category 4: *Insurance, from afterthought to default*

</div>

---

## Contents

- [The problem](#the-problem)
- [What Dukaan Kavach does](#what-dukaan-kavach-does)
- [Try it](#try-it)
- [Features by role](#features-by-role)
- [How a payout happens](#how-a-payout-happens)
- [Architecture](#architecture)
- [The AI inside](#the-ai-inside)
- [The maths](#the-maths)
- [Backtest: four years of real Mumbai weather](#backtest-four-years-of-real-mumbai-weather)
- [AI calling agent](#ai-calling-agent)
- [On-chain proof](#on-chain-proof)
- [What is real and what is simulated](#what-is-real-and-what-is-simulated)
- [Tech stack](#tech-stack)
- [Repository layout](#repository-layout)
- [Run it locally](#run-it-locally)
- [Deployment and scheduled jobs](#deployment-and-scheduled-jobs)
- [Safety, privacy and compliance](#safety-privacy-and-compliance)

---

## The problem

A kirana in Kurla takes about ₹6,400 on a normal day. When 130 mm of rain floods the lane, nobody comes in, and
that day's sales are gone for good. The EMI on the shop's working-capital loan is still due, so one bad day can
become a bounced payment, a penalty and a worse credit record.

Business-interruption insurance exists, but it was built for factories. It needs a claim, an inspection, proof of
loss and weeks of waiting. For a shop that sells ₹200 at a time, a ₹2,000 loss isn't worth that effort, so the
shop goes uninsured, and lenders price that risk into every loan.

**Paytm already has the two things this needs:** each merchant's daily sales history (to know what a normal day
looks like) and a settlement rail (to pay instantly). Dukaan Kavach connects them.

## What Dukaan Kavach does

AI does the three jobs that make up the product:

| | Job | How |
|---|---|---|
| **1** | **Price it** | A LightGBM forecaster predicts each shop's *normal* day from its sales history. That sets a personal daily cover and a premium of ₹2–₹9/day, deducted from settlement. |
| **2** | **Detect it** | Official weather thresholds (IMD *very heavy rain* ≥ 115.6 mm; apparent max temperature ≥ 40 °C) are checked per ward. In parallel, a news agent and an area-wide sales-drop detector watch for disruption. |
| **3** | **Pay it** | Loss = normal-day sales × the area's loss ratio, capped at the daily cover. The payout covers that day's EMI first, then the rest goes to the shop's account the same day, announced on the Soundbox. |

> **If you remove the AI, the product stops working.** Without the income forecast there is no "normal day", so there's no
> loss figure and nothing to pay.

There are two trigger modes, set by the `TRIGGER_MODE` config flag:

- **`weather_only`** (the pilot, under existing regulation): the official weather index is the legal trigger. The
  area sales signal runs alongside it, logged but not used to decide payouts, to build evidence.
- **`dual`** (the full product, after an IRDAI sandbox approval): a payout fires only when the weather/news index
  **and** an area-wide sales drop agree. In the backtest this removes every false payout (see below).

---

## Try it

**Live app:** https://dukaan-kavach.vercel.app

All demo accounts use the password **`Jacell@100`**.

| Account | Role | What to look at |
|---|---|---|
| `merchant@example.com` | Merchant: Kirana · M-1253 · Kurla | Home, payouts, EMI shield, Hindi assistant, loan offer |
| `newshop@example.com` | Merchant with no policy yet | The 60-second onboarding and quote |
| `heatshop@example.com` | Merchant: Kirana · M-3001 · Sitabuldi, Nagpur | The heat-belt city: heatwave payouts |
| `ops@example.com` | Paytm operations | Triggers, replay, backtest, events, lender view, AI calls |
| `insurer@example.com` | Insurance partner | Portfolio, loss ratios, early warnings, call log (read-only) |

**Fastest demo path:** sign in as ops → **Replay** → replay the 5 July Kurla storm. Then switch to the merchant
account and see the payout, the covered EMI and the Soundbox announcement.

**Explainer film:** a sectioned walkthrough is attached to the
[`video-segments`](https://github.com/JACELL100/Dukaan-Kavach/releases/tag/video-segments) release (`Dukaan-Kavach-film.mp4`).

---

## Features by role

<details open>
<summary><b>Merchant app</b> (mobile-first PWA, Hindi and English)</summary>

- **Onboarding in under a minute:** shop details → AI forecast of the normal day → personal cover and daily premium → consent.
- **Home:** today's cover, tomorrow's AI *payout-day chance* for the ward, and recent payouts.
- **Payouts:** each payout explained in plain Hindi ("Kurla had 136.9 mm of rain, above the 115.6 mm line…") with a link to its on-chain proof.
- **EMI shield:** that day's loan EMI is paid from the payout first, so it never bounces.
- **Premium ledger:** every daily premium, including failed deductions on low-sales days; pause and resume the cover.
- **Kavach loan offer:** an insured shop is a safer borrower, so the lender offers a lower rate.
- **Hindi assistant:** ask by text or voice. Speech-to-text is Whisper on Groq; replies are read aloud with server-side Hindi text-to-speech.
- **3D Soundbox:** the payout is announced the way a real Paytm Soundbox would.
</details>

<details>
<summary><b>Ops console</b> (Paytm operations)</summary>

- **Ward map and triggers:** live weather per ward, threshold crossings and the payouts they caused.
- **Replay:** replay any historical day (real ERA5 weather) and watch triggers, payouts and EMIs happen.
- **Backtest:** precision and recall, loss ratios and premiums against payouts, per ward, from 2023 to today.
- **Events:** news-agent detections (GDELT and Google News, in English, Hindi and Marathi) waiting for human review.
- **Lender view:** every shop is offered a daily-EMI loan. Shows how many EMI bounces Kavach payouts prevent, and how default risk and approvals change.
- **City switch:** Mumbai (monsoon) and Nagpur (heat belt).
- **AI calls:** the calling console (see [AI calling agent](#ai-calling-agent)).
</details>

<details>
<summary><b>Insurer console</b></summary>

- Portfolio exposure, premiums, payouts and loss ratio by ward and peril.
- **AI early warning:** tomorrow's chance of a payout day per ward, from the Hugging Face nowcasters, refreshed at 19:00 IST.
- Read-only call log, with phone numbers masked.
</details>

<details>
<summary><b>Public pages</b></summary>

- **Landing page** with the pitch and a live demo.
- **Proof page:** check any policy, trigger or payout against its hash on Solana devnet.
- **Soundbox simulator:** the device-side view of a payout announcement.
</details>

---

## How a payout happens

```mermaid
sequenceDiagram
    autonumber
    participant W as Weather (Open-Meteo / IMD)
    participant T as Trigger engine
    participant F as Forecaster + area loss model
    participant P as Payout engine
    participant L as Loan ledger
    participant S as Solana devnet
    participant M as Merchant (app + Soundbox + call)

    W->>T: Kurla 136.9 mm (threshold 115.6 mm)
    T->>T: Threshold crossed, ward trigger opened
    T->>F: Normal-day sales for each insured shop, area loss ratio
    F-->>P: Baseline ₹6,407 × area loss 59.5% = ₹3,811, capped at cover ₹2,200
    P->>L: Pay today's EMI first (₹470)
    P->>M: ₹1,730 to the shop's account, same day
    P->>S: Record hash(trigger), hash(payout)
    M-->>M: Soundbox announces the payout in Hindi
```

Nobody files a claim, and nobody can speed up or change a payout. It follows only from the official reading and
the model.

---

## Architecture

```mermaid
flowchart LR
    subgraph Client["Vercel"]
        WEB["Next.js 16 app<br/>merchant PWA · ops · insurer<br/>proof page · Soundbox"]
    end

    subgraph API["Render: FastAPI (one service)"]
        direction TB
        R["REST API + JWT auth"]
        ENG["Trigger → payout → EMI engine"]
        ML["Forecaster · loss model<br/>pricing · anti-gaming"]
        LLM["LLM layer<br/>Groq → OpenRouter"]
        CALL["Calling line<br/>OpenLine gateway (Node)<br/>voice agent · call worker"]
    end

    subgraph Data["Supabase"]
        PG[("Postgres + RLS")]
        AUTH["Auth"]
    end

    EXT["Open-Meteo · ERA5 · GloFAS<br/>GDELT · Google News RSS"]
    HF["Hugging Face<br/>3 nowcast/news models"]
    SOL["Solana devnet<br/>kavach_ledger"]
    GH["GitHub Actions cron"]
    PHONE["Android phone<br/>real SIM"]
    TG["Telegram alerts"]

    WEB -- REST --> R
    WEB -- login --> AUTH
    R --- ENG --- ML
    R --- LLM
    API <--> PG
    ENG -- hashes --> SOL
    EXT --> ENG
    HF --> ML
    GH -- "/jobs/*" --> R
    CALL <-->|WebSocket audio| PHONE
    ENG --> TG
```

- **One backend service.** The FastAPI app also hosts the calling line: the OpenLine gateway runs as a child process,
  and the phone's routes are proxied through the API's single public port.
- **No in-process scheduler.** The free tier sleeps, so weather, news, triggers, early warnings and call sweeps are
  driven by GitHub Actions cron calling protected `/jobs/*` endpoints.
- **No heavy ML at runtime.** Models are trained offline and loaded as small `joblib` artifacts, which keeps the
  service inside 512 MB.

---

## The AI inside

| Model | Type | Trained on | Result (held out) | Used for |
|---|---|---|---|---|
| **Income forecaster** | LightGBM, 27 features (calendar, festivals, paydays, lags, rolling stats, category, ward) | 466,808 shop-days | **WAPE 8.4%** vs 12.6% for a same-weekday baseline · P10–P90 coverage 77.5% | Each shop's normal day: cover, premium and loss |
| **Area loss model** | Gradient boosting on weather and area features | 8,478 ward-events | **R² 0.72** · MAE 3.0 points (2.75 on heavy-rain days) | Share of sales lost across the area during an event |
| **Rain nowcaster** | HistGradientBoosting | 41,640 ward-days of real ERA5, 2003–2021 | **ROC-AUC 0.885** (test 2022 → today) | Tomorrow's chance of a ≥ 115.6 mm payout day |
| **Heat nowcaster** | HistGradientBoosting | same | **ROC-AUC 0.966** | Tomorrow's chance of a ≥ 40 °C payout day |
| **News classifier** | TF-IDF (word + char) + logistic regression | 1,113 real headlines in English, Hindi and Marathi, labelled by Llama on Groq | disruption F1 **0.77** | Offline fallback for the news agent |
| **LLM agents** | Groq `gpt-oss-120b` / Llama, OpenRouter fallback | n/a | n/a | News event extraction, Hindi explanations, assistant, calling-agent brain |
| **Speech** | Whisper large-v3-turbo (Groq) · edge-tts `hi-IN-SwaraNeural` | n/a | n/a | Voice assistant and phone calls |

The three nowcast and news models are public at
**[huggingface.co/JacellJamble/dukaan-kavach-models](https://huggingface.co/JacellJamble/dukaan-kavach-models)**.

**Guardrails:**
- The nowcasters only inform; payouts always use the official threshold.
- News detections from the classifier fallback have confidence capped at 0.7, so they always go to human review.
- **Anti-gaming:** an Isolation Forest plus rules flags shops whose sales fall out of line with their area, or whose
  Paytm share keeps dropping. Flags block renewal and show up for ops. Payouts depend on the *area's* loss ratio,
  never on one shop's own drop, so a shop can't raise its payout by under-reporting sales.

---

## The maths

All amounts are stored in paise. Full formulas are in
[`apps/api/app/services/pricing.py`](apps/api/app/services/pricing.py) and
[`payout_engine.py`](apps/api/app/services/payout_engine.py).

```text
baseline        = the shop's normal day: median of its forecaster predictions over the last 28 days

daily cover     = clamp( round_to_₹100( 35% × baseline ), ₹1,000 … ₹5,000 )

λ (lambda)      = trigger days per year for the ward, from 20+ years of real ERA5 weather
E[loss]         = average over historical events of  min( cover, baseline × area_loss_ratio )
annual expected = λ × E[loss] × min(1, 5 / λ)              ← at most 5 payout days a year

daily premium   = clamp( ceil_to_₹1( annual expected × (1 + 40% loading) / 365 ), ₹2 … ₹9 )

payout          = min( daily cover, baseline × area_loss_ratio )
                  → today's EMI first, the rest to the shop's account
```

**Worked example (Kurla, 5 July):** baseline ₹6,407 × area loss 59.5% = ₹3,812, capped at the ₹2,200 cover.
₹470 goes to the EMI and ₹1,730 to the shop.

A premium is marked **failed**, not deducted, when the previous day's sales were under twice the premium. The cover
stays on, and the AI calling agent offers to retry the deduction or pause the cover.

---

## Backtest: four years of real Mumbai weather

`ml/04_backtest.py` replays **29 Jan 2023 → 11 Dec 2026** over 6 Mumbai wards (Kurla, Sion/Matunga, Dharavi,
Andheri East, Chembur, Malad) and 366 shops.

| Signal | Precision | Recall | F1 |
|---|---:|---:|---:|
| Weather index alone | 0.82 | 0.48 | 0.61 |
| Area sales-drop signal | **1.00** | 0.81 | **0.90** |
| **Dual trigger** (index **and** area signal) | **1.00** | 0.48 | 0.65 |

| Portfolio | Premiums | Payouts | Loss ratio |
|---|---:|---:|---:|
| `weather_only` | ₹36.0 L | ₹37.2 L | 1.03 |
| `dual` | ₹36.0 L | ₹34.1 L | **0.95** |

The dual trigger removes **every** false payout. The area signal also catches disruption the weather index misses
(waterlogging below the rain threshold, bandhs), which is the case for adding it once regulation allows.

> Weather is real. Merchant sales are simulated *from* that weather, so precision and recall are measured against the
> simulator's ground truth. See [What is real and what is simulated](#what-is-real-and-what-is-simulated).

---

## AI calling agent

An AI voice agent calls shopkeepers in Hindi (or English) over a **real SIM**: a paired Android phone running
[OpenLine](https://github.com/Manohar-k-Reddy/openline).

| Purpose | When it calls |
|---|---|
| **Storm warning** | The early-warning model sees a likely payout day tomorrow |
| **Payout follow-up** | After a payout: explains the amount, the EMI part and the account part, and answers "why this much?" |
| **Failed premium** | Sales were too low to deduct the premium: retry from the next settlement, or pause the cover |
| **Renewal** | The policy is about to end |

```text
phone audio ─► VAD endpointing (webrtcvad) ─► Whisper (Groq) ─► LLM brain (JSON: say / choice / end)
            ◄─ PCM 16 kHz ◄─ edge-tts Hindi voice ◄──────────────────────────────┘
```

- **Understands noisy phone speech.** Transcripts are read by how they sound ("पिसे जप लोगो" is understood as
  "पैसे कब आएँगे", when will the money come). The agent asks the caller to repeat at most once, then sums up.
- **Hard rules, enforced in code and the prompt:**
  - It says it's an AI in the first sentence.
  - It never asks for OTP, PIN, card or bank details, and never asks for money.
  - It cannot start, change or speed up a payout.
- **Automatic calls** go only to shops that opted in and have a saved phone number, between 09:00 and 20:00 IST,
  with at most 2 attempts.
- **Every call is logged** with its transcript and outcome. Ops can place calls and end them live from **AI calls**
  in the console; insurers get a read-only view.
- **Runs in the cloud** inside the API service. The phone pairs **once** with a QR code (**Calls → Pair phone**).
  The pairing is backed up to Postgres, so redeploys don't break it.

Code: [`apps/api/app/calling/`](apps/api/app/calling) · console: [`apps/web/app/calls/`](apps/web/app/calls)

---

## On-chain proof

An Anchor program, [`programs/kavach_ledger`](programs/kavach_ledger), is deployed on **Solana devnet** at
[`2YGG7VoEx5FzF6BVe97fAz5WajynxPXcAEbonhqjnvnQ`](https://explorer.solana.com/address/2YGG7VoEx5FzF6BVe97fAz5WajynxPXcAEbonhqjnvnQ?cluster=devnet).

| Instruction | Records |
|---|---|
| `anchor_policy` | Hash of the policy terms (cover, premium, thresholds) |
| `record_trigger` | Ward, peril, index value, threshold, hash of the trigger evidence |
| `record_payout` | Payout amount, EMI share, hash of the payout record |

Anyone can recompute a hash on the **proof page** and check it against the chain, which shows the payout matched
the rules that were filed. Only **hashes and amounts** go on-chain: no tokens, no crypto payouts, no wallets, no
personal data. Each record costs a fraction of a cent in fees.

---

## What is real and what is simulated

| Real (free public sources) | Simulated (no public source exists) |
|---|---|
| Daily weather 2003 → today, Open-Meteo / ERA5 archive, GloFAS flood | Merchant daily sales (seeded, **driven by the real weather**) |
| News: GDELT DOC 2.0, Google News RSS (English, Hindi, Marathi) | Paytm share of sales, loans and EMIs |
| Shop locations: OpenStreetMap (names are generated, never real) | Premium deductions, payouts, settlement |
| BMC ward boundaries (DataMeet), India Post pincodes, holidays | |

Simulated values are labelled `"simulated": true` in API responses. Real business names are never used: shops are
named like `Kirana · M-1253 · Kurla`.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React 19, Tailwind CSS v4, Framer Motion, Three.js (3D Soundbox), SVG ward maps |
| Backend | FastAPI (Python 3.11), Pydantic, SlowAPI rate limits, psycopg |
| Data | Supabase Postgres with RLS, Supabase Auth (email/password); SQLite fallback for local runs |
| ML | LightGBM, scikit-learn 1.9, pandas, joblib; models on Hugging Face |
| LLM and speech | Groq (`gpt-oss-120b`, Llama, Whisper large-v3-turbo), OpenRouter fallback, edge-tts Hindi voices |
| Calling | OpenLine SIM gateway (Node 22), WebSockets, webrtcvad, miniaudio |
| Chain | Solana devnet, Anchor (Rust) |
| Ops | Vercel, Render, GitHub Actions (cron jobs, video rendering), Telegram alerts |

---

## Repository layout

```text
.
├── apps/
│   ├── web/                 Next.js app: merchant (/m), ops (/ops), insurer (/insurer), calls (/calls), public pages
│   └── api/                 FastAPI service
│       ├── app/routers/     merchant · ops · insurer · calls · proof · assistant · jobs · openline_proxy
│       ├── app/services/    trigger_engine · payout_engine · pricing · forecaster · area_detector · emi_shield
│       │                    early_warning · event_agent · explainer · anti_gaming · chain · llm · tts · calls …
│       ├── app/calling/     voice agent, brain, audio (VAD/STT/TTS), worker, embedded gateway runner
│       └── build.sh         Render build: Python deps + Node 22 + OpenLine gateway
├── ml/                      01_fetch_real_data → 09_add_heat_city: data, training, backtest, pricing, HF publish
├── programs/kavach_ledger/  Anchor program (Rust) + tests
├── supabase/migrations/     Postgres schema and migrations
├── calling/                 Local calling-line scripts (optional; production runs in the API)
├── video/ · video2/         Explainer-film pipeline (Playwright recording + narration, rendered in Actions)
├── docs/policy-wording.md   Draft policy wording
└── IMPLEMENTATION_PLAN.md   Full design document
```

---

## Run it locally

**Prerequisites:** Python 3.11, Node 22+, and optionally a Supabase project and a Groq API key. Every external key is
optional: without them the app falls back to SQLite and template text.

<details open>
<summary><b>1. Data and models</b> (one time, about 10 minutes; real-data fetches are cached in <code>ml/data/</code>)</summary>

```bash
cd ml
python 01_fetch_real_data.py     # wards, OSM shops, pincodes, Open-Meteo 2003→today, holidays, GDELT
python 02_generate_sales.py      # seeded, weather-driven simulated sales and loans
python 03_train_forecaster.py    # LightGBM forecaster + area loss model → ml/artifacts/metrics.json
python 05_pricing_tables.py      # per-ward λ from 20+ years of ERA5
python 04_backtest.py            # → ml/artifacts/backtest.json
python 06_load_db.py             # → Supabase if DATABASE_URL is set, else apps/api/data/local.db
python 07_train_hf_models.py     # rain/heat nowcasters + news classifier
python 09_add_heat_city.py       # Nagpur heat-belt city
```
</details>

<details open>
<summary><b>2. API</b></summary>

```bash
cd apps/api
pip install -r requirements-dev.txt
cp .env.example .env             # fill in what you have
uvicorn app.main:app --reload --port 8000
# docs at http://localhost:8000/docs · tests: python -m pytest -q
```
</details>

<details open>
<summary><b>3. Web app</b></summary>

```bash
cd apps/web
npm install
cp .env.example .env.local       # NEXT_PUBLIC_API_URL=http://localhost:8000, NEXT_PUBLIC_DEV_AUTH=1 for local roles
npm run dev                      # http://localhost:3000
```
</details>

<details>
<summary><b>4. Calling line</b> (optional)</summary>

In production the calling line runs inside the API (`CALL_EMBEDDED=true`). To run it on a laptop instead:

```bash
pip install -r apps/api/requirements-calling.txt
# OpenLine gateway (Node 22): clone github.com/Manohar-k-Reddy/openline into calling/openline, then
cd calling/openline/server && npm ci && npm run build && node --env-file=.env dist/index.js
# voice agent + worker
cd apps/api && python -m app.calling
# dial a number right away
python -m app.calling.dial +91XXXXXXXXXX --purpose payout
```
</details>

<details>
<summary><b>5. Solana program</b> (optional)</summary>

```bash
cd programs/kavach_ledger
anchor build && anchor test
anchor deploy --provider.cluster devnet
```
Set `PROGRAM_ID` and `SOLANA_KEYPAIR_JSON` in `apps/api/.env` to record hashes on-chain. Without them, the chain
layer is skipped.
</details>

### Key environment variables

| Variable | Where | Purpose |
|---|---|---|
| `DATABASE_URL` | API | Supabase Postgres (falls back to SQLite when unset) |
| `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` | API, web | Auth |
| `GROQ_API_KEY`, `OPENROUTER_API_KEY` | API | LLMs and Whisper |
| `HF_API_TOKEN` | API | Hugging Face model downloads |
| `TRIGGER_MODE` | API | `weather_only` or `dual` |
| `CRON_SECRET` | API, Actions | Protects `/jobs/*` |
| `PROGRAM_ID`, `SOLANA_KEYPAIR_JSON` | API | On-chain proof |
| `CALL_EMBEDDED`, `OPENLINE_API_KEY`, `OPENLINE_PUBLIC_URL` | API | Cloud calling line |
| `NEXT_PUBLIC_API_URL` | web | Backend URL |

Secrets live only in `.env` files (git-ignored) and in the Vercel and Render dashboards.

---

## Deployment and scheduled jobs

Every push to `main` deploys automatically:

- **Web** → Vercel: https://dukaan-kavach.vercel.app
- **API** (and the calling line) → Render, Singapore: https://dukaan-kavach-api.onrender.com

**Cron** (`.github/workflows/cron.yml`) calls the API's protected job endpoints:

| Schedule (IST) | Job |
|---|---|
| Every 15 min | Weather ingest, live sales tick, trigger evaluation |
| Every 30 min | News agent (GDELT + RSS) |
| 00:30 daily | Daily close: premiums, settlement, ledger |
| 19:00 daily | AI early warning for tomorrow (and storm-warning calls) |
| 10:30 daily | Calls for failed premiums and upcoming renewals |

---

## Safety, privacy and compliance

- **Regulation-ready pilot:** `weather_only` mode uses the kind of weather-index product insurers already file. The
  area-sales trigger runs in shadow mode until a sandbox approval.
- **No claims, no discretion:** payouts follow only from official readings and published formulas, and each one is
  hashed on-chain.
- **Privacy (DPDP):** no personal data on-chain, phone numbers masked for insurers, calls only to shops that opted
  in, and consent recorded with a timestamp.
- **Explainable:** every payout carries a plain-language reason in Hindi and English.
- **Honest data:** anything simulated is labelled `"simulated": true`.

Draft policy wording: [`docs/policy-wording.md`](docs/policy-wording.md) · full design:
[`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md)

---

<div align="center">

**Dukaan Kavach** (दुकान कवच, "shop shield")<br/>
<sub>Built for the Paytm Build for India AI Hackathon 2026.</sub>

</div>
