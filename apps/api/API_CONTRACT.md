# Dukaan Kavach API contract (v1)

Base URL (local): `http://localhost:8000`. All JSON. All money is **integer paise** (`*_paise`).
All timestamps are ISO-8601 UTC (`2026-12-12T09:00:00+00:00`); dates are `YYYY-MM-DD` (IST calendar day).
Anything derived from merchant sales, loans, EMIs, premiums or settlement is **simulated** and responses
carry `"simulated": true` where that applies. Weather, news, ward polygons, shop coordinates and holidays are real.

## Conventions

### Auth
| Mode | How |
|---|---|
| Production | `Authorization: Bearer <supabase access_token>`. Verified with Supabase JWKS (`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`); falls back to `SUPABASE_JWT_SECRET` (HS256) and then to `GET /auth/v1/user`. Role comes from `profiles`; emails in `OPS_EMAILS` become `ops` on first login, everyone else `merchant`. |
| Local dev | Server env `DEV_AUTH=1`. Send header `X-Dev-User: merchant` or `X-Dev-User: ops`. The dev merchant is auto-linked to the first demo merchant (Kurla kirana). |
| SSE / `<audio>` / `EventSource` (cannot set headers) | Pass `?access_token=<jwt>` or, in dev, `?dev_user=ops` as a query parameter. |

Roles: `merchant` (sees only own merchant), `ops` (sees everything). "owner/ops" = merchant who owns the resource, or ops.

### Errors
Always `{"error": {"code": "string", "message": "human readable"}}` with an HTTP status.
Codes: `method_not_allowed` (405), `unauthorized` (401), `forbidden` (403), `not_found` (404), `validation_error` (422),
`conflict` (409), `rate_limited` (429), `upstream_unavailable` (502/503), `internal` (500, never a stack trace).

### Idempotency
`POST /v1/policies` and all `/jobs/*` accept an optional `Idempotency-Key` header. A repeated key returns the
first response. Payouts are also unique on `(policy_id, trigger_id)` so the trigger job can never pay twice.

### Chain block (appears on policies, triggers, payouts)
```json
"chain": {"status": "recorded|pending|disabled", "signature": "5Kx..."|null, "pda": "9abc..."|null,
          "cluster": "devnet", "program_id": "..."|null, "explorer_url": "https://explorer.solana.com/tx/5Kx...?cluster=devnet"|null}
```
`disabled` = `PROGRAM_ID` not configured on the server. `pending` = DB write done, chain write queued for retry.

---

## Public

### GET /health
```json
{"status":"ok","time":"2026-12-12T10:00:00+00:00","model_version":"fc-2026-12-12-a",
 "db":"sqlite","trigger_mode":"weather_only",
 "chain":{"enabled":false,"reachable":null,"cluster":"devnet","program_id":null},
 "llm":{"providers":["groq","openrouter"],"configured":[]},"stt":{"configured":false}}
```

### GET /v1/public/stats  (landing page live counter)
```json
{"protected_today_paise": 412300000, "active_policies": 2061, "merchants": 500,
 "payouts_paise_30d": 1250000, "simulated": true, "as_of": "..."}
```

### GET /v1/public/demo-merchants  (persona buttons)
```json
{"items":[{"id":"uuid","display_name":"Kirana · M-1001 · Kurla","category":"kirana","ward_code":"L","ward_name":"Kurla","lat":19.07,"lon":72.88}]}
```

### GET /v1/proof/{kind}/{id}
`kind` = `policy` | `trigger` | `payout`.
```json
{"kind":"payout","id":"uuid",
 "record": {"payout_id":"uuid","policy_id":"uuid","trigger_id":"uuid","baseline_paise":800000,
            "area_loss_ratio_bps":6800,"amount_paise":200000,"emi_covered_paise":45000,
            "net_to_merchant_paise":155000,"model_version":"fc-2026-12-12-a","formula":"min(daily_cover, baseline*alr) floor 1000"},
 "canonical_json": "{\"amount_paise\":200000,...}",
 "hash": "e3b0...hex sha256 of canonical_json",
 "stored_hash": "e3b0...",
 "match": true,
 "explanation_en":"...", "explanation_hi":"...",
 "chain": { ...chain block... , "account_layout": "PayoutRecord"}}
```
Canonical JSON = UTF-8, keys sorted, separators `,` and `:` with no whitespace, integers only (paise, milli-units,
basis points), timestamps ISO-8601 UTC strings. `hash = sha256(canonical_json)` hex lowercase. The browser should
recompute `sha256(record → canonical JSON)` and compare to `hash`; then read the PDA from devnet.
Hash field by kind: policy → `terms_hash`, trigger → `evidence_hash`, payout → `calc_hash`.
Test vectors: `apps/api/tests/hash_vectors.json` (same vectors must pass in TypeScript).

---

## Identity

### GET /v1/me  (any role)
```json
{"user":{"id":"uuid","email":"a@b.com","role":"merchant"},
 "profile":{"id":"uuid","role":"merchant","merchant_id":"uuid|null","full_name":"...","language":"hi"},
 "merchant": {Merchant}|null,
 "active_policy": {Policy}|null}
```
Merchant object:
```json
{"id":"uuid","display_name":"Kirana · M-1001 · Kurla","category":"kirana","ward_code":"L","ward_name":"Kurla",
 "lat":19.07,"lon":72.88,"pincode":"400070","is_demo":true,"simulated":true}
```

### POST /v1/merchants/claim-demo  (merchant)
Body `{"merchant_id": "uuid"}` (optional; default = first unclaimed demo merchant). Returns `{"merchant": {Merchant}}`.
409 `conflict` if already claimed by another user.

### GET /v1/merchants?ward_code=&demo=&limit=50  (ops)
`{"items":[Merchant], "total": 500}`

---

## Merchant data (owner/ops)

### GET /v1/merchants/{id}/pulse?date=YYYY-MM-DD
Default date = latest date with hourly data (today in live mode).
```json
{"merchant_id":"uuid","date":"2026-12-12","simulated":true,"model_version":"...",
 "hours":[{"hour":9,"ts":"2026-12-12T03:30:00+00:00","expected_paise":52000,"actual_paise":48000,
           "cum_expected_paise":120000,"cum_actual_paise":110000}],
 "totals":{"expected_paise":800000,"actual_paise":610000,"ratio":0.7625},
 "weather_now":{"precip_mm":0.0,"temp_c":29.1}}
```
`actual_paise` is `null` for hours in the future.

### GET /v1/merchants/{id}/history?days=180
```json
{"merchant_id":"uuid","simulated":true,"model_version":"...",
 "days":[{"date":"2026-06-01","actual_paise":712300,"txn_count":143,"paytm_share":0.62,
          "expected_paise":735000,"p10_paise":600000,"p90_paise":860000,"precip_mm":12.4,"disrupted":false}],
 "summary":{"mean_paise":710000,"median_paise":705000,"cv":0.18}}
```

---

## Insurance

### POST /v1/quotes  (merchant; ops may pass any merchant_id)
Body `{"merchant_id":"uuid"}` (optional for merchants: defaults to own merchant).
```json
{"id":"uuid","merchant_id":"uuid","baseline_paise":780000,"daily_cover_paise":270000,"premium_daily_paise":300,
 "max_days":5,"risk_score":0.42,"lambda_per_year":2.1,"loading":0.4,
 "expected_annual_payout_paise":78000,
 "explanation_en":"...","explanation_hi":"...","explanation_source":"llm|template",
 "created_at":"...","expires_at":"...","simulated":true}
```

### POST /v1/policies  (merchant)
Headers: optional `Idempotency-Key`. Body `{"quote_id":"uuid","consent":true,"emi_first":true}`.
`consent` must be `true` (422 otherwise). Quote must not be expired (409).
Returns `201` with Policy:
```json
{"id":"uuid","merchant_id":"uuid","quote_id":"uuid","status":"active","start_date":"2026-12-12",
 "waiting_until":"2026-12-19","end_date":"2027-12-11","daily_cover_paise":270000,"premium_daily_paise":300,
 "max_days":5,"days_used":0,"emi_first":true,"terms_hash":"hex","terms":{...canonical terms...},
 "chain":{...}}
```

### GET /v1/policies/{id}  (owner/ops) → Policy (+ `"premiums":[{"date","amount_paise","status"}]` last 30)
### GET /v1/policies?merchant_id=  (owner/ops) → `{"items":[Policy]}`

### GET /v1/payouts?merchant_id=  (owner/ops; ops may omit merchant_id for all)
```json
{"simulated":true,"items":[{"id":"uuid","policy_id":"uuid","trigger_id":"uuid","merchant_id":"uuid",
  "date":"2026-12-12","peril":"rain","ward_code":"L","index_value":142.3,"threshold":115.6,
  "baseline_paise":780000,"area_loss_ratio":0.68,"amount_paise":270000,"emi_covered_paise":45000,
  "net_to_merchant_paise":225000,"status":"paid","calc_hash":"hex","announced_at":"...",
  "explanation_en":"...","explanation_hi":"...","soundbox_text_hi":"...","chain":{...}}]}
```

### GET /v1/loans?merchant_id=  (owner/ops)
```json
{"simulated":true,"items":[{"id":"uuid","merchant_id":"uuid","lender":"Paytm partner NBFC (simulated)",
  "principal_paise":20000000,"daily_emi_paise":45000,"outstanding_paise":12000000,"status":"active",
  "created_at":"...","emi_ledger":[{"date":"2026-12-12","amount_paise":45000,"status":"paid|bounced|covered_by_kavach"}]}]}
```

---

## Assistant (merchant; rate limited 20/min)

### POST /v1/assistant/chat
Body `{"message":"Baarish mein paisa kab milega?","lang":"hi"}` (`lang` optional: `hi|en|mr`, auto-detected otherwise).
```json
{"answer":"...","lang":"hi","source":"llm|template","provider":"groq|openrouter|xai|null","model":"..."}
```
### POST /v1/assistant/voice
`multipart/form-data` with field `audio` (webm/ogg/wav/mp3, ≤ 10 MB), optional field `lang`.
```json
{"transcript":"...","lang":"hi","answer":"...","source":"llm|template","provider":"groq","model":"..."}
```
503 `upstream_unavailable` with a clear message if `GROQ_API_KEY` is not set (speech-to-text needs it).

### POST /v1/assistant/tts  (optional server TTS)
Body `{"text":"...","lang":"hi|mr|en"}` → `audio/*` bytes (Hugging Face MMS-TTS). 503 `upstream_unavailable` if
`HF_API_TOKEN` is unset or HF has no credit. **Primary TTS is the browser's Web Speech API** — use this only as fallback.

---

## Weather (any role)

### GET /v1/weather/{ward_code}
Live Open-Meteo forecast + GloFAS flood, cached 15 min.
```json
{"ward_code":"L","ward_name":"Kurla","lat":19.07,"lon":72.88,"source":"open-meteo","fetched_at":"...",
 "current":{"time":"...","temp_c":29.4,"apparent_temp_c":33.0,"precip_mm":0.0},
 "hourly_next_24h":[{"ts":"...","precip_mm":0.0,"temp_c":29.1,"precip_prob":5}],
 "daily":[{"date":"2026-12-12","precip_mm":0.0,"tmax_c":32.1,"tmin_c":21.0,"apparent_tmax_c":34.2,"precip_prob_max":10,
           "risk":"low|medium|high"}],
 "flood":{"river_discharge_m3s":[{"date":"...","value":1.2}]}|null,
 "rain_risk":"low|medium|high"}
```

---

## Ops (ops role)

### GET /v1/ops/kpis
```json
{"active_policies":120,"premium_written_paise":3600000,"payouts_paise":5400000,"payouts_count":20,
 "loss_ratio":1.5,"emis_covered":12,"emi_covered_paise":540000,"failed_emis_avoided":12,
 "merchants":500,"open_review_items":2,"trigger_mode":"weather_only","simulated":true}
```

### GET /v1/ops/map
GeoJSON FeatureCollection of the 6 pilot wards (real DataMeet BMC boundaries) + events.
```json
{"type":"FeatureCollection","features":[{"type":"Feature","geometry":{...MultiPolygon...},
  "properties":{"code":"L","name":"Kurla","risk":0.31,"risk_level":"low|medium|high","flood_risk":0.8,"heat_risk":0.2,
                "trigger_freq_per_year":2.4,"today_precip_mm":0.0,"forecast_max_precip_mm":3.1,
                "merchants":84,"active_policies":20,"active_events":0,"centroid":[72.88,19.07]}}],
 "events":[{Event}]}
```

### GET /v1/events?status=detected|confirmed|rejected&ward_code=&limit=50
`status=review` = detected events with confidence in [0.5, 0.8) (the human review queue).
```json
{"items":[{"id":"uuid","ward_code":"L","peril":"rain|heat|bandh|power|flood|other","starts_at":"...","ends_at":"...",
  "source":"open-meteo|gdelt|google-news|area-signal|replay","confidence":0.86,"status":"detected",
  "details":{"title":"...","url":"...","evidence":"...","locations":["Kurla"],"severity":"high"},
  "explanation_en":"...","explanation_hi":"...","created_at":"...","needs_review":true}]}
```

### POST /v1/events/{id}/review
Body `{"action":"confirm"|"reject","note":"optional"}` → Event (updated).

### GET /v1/triggers?ward_code=&limit=50 → `{"items":[Trigger]}`
### GET /v1/triggers/{id}
```json
{"trigger":{"id":"uuid","event_id":null,"ward_code":"L","date":"2024-07-08","mode":"weather_only",
   "index_name":"precip_mm","index_value":142.3,"threshold":115.6,"area_expected_paise":61000000,
   "area_actual_paise":19500000,"area_loss_ratio":0.68,"area_z":5.2,"n_merchants":84,"fired":true,"shadow":false,
   "area_fired":true,"evidence_hash":"hex","evidence":{...},"chain":{...}},
 "event":{Event}|null,
 "merchants":[{"merchant_id":"uuid","display_name":"...","expected_paise":700000,"actual_paise":210000}],
 "payouts":[{Payout}],
 "explanation_en":"...","explanation_hi":"...","simulated":true}
```

### GET /v1/ops/replay/days?ward_code=L
Top 10 heaviest real-rain days for the ward from the Open-Meteo ERA5 archive (2023 → today).
`{"ward_code":"L","items":[{"date":"2024-07-08","precip_mm":186.4,"apparent_tmax_c":31.2}]}`

### POST /v1/ops/replay
Body `{"date":"2026-07-05","ward_code":"L","speed":3600}` (`speed` = simulated seconds per real second;
3600 → 1 simulated hour per second, i.e. a 24 s replay; 72000 → ~1.2 s). Minimum 0.05 s per hour.
Payouts from a replay carry `"replay": true` (a past day is treated as "today" for currently active policies, so the
waiting period is bypassed for the demo only).
```json
{"replay_id":"uuid","stream_url":"/v1/ops/replay/stream?replay_id=uuid","date":"2024-07-08","ward_code":"L","hours":24}
```
### GET /v1/ops/replay/stream?replay_id=...  (or `?date=&ward_code=&speed=`) — Server-Sent Events
`text/event-stream`. Auth via `?access_token=` or `?dev_user=ops` (EventSource cannot send headers).
Events, in order:
```
event: start    data: {"replay_id","date","ward_code","n_merchants","threshold":115.6,"mode":"weather_only"}
event: hour     data: {"hour":7,"ts":"...","precip_mm":18.2,"cum_precip_mm":64.0,"temp_c":27.1,
                       "expected_paise":4100000,"actual_paise":1900000,"cum_expected_paise":..,"cum_actual_paise":..,"alr":0.54}
event: event    data: {Event}            # weather threshold crossed / stored real headline for that date
event: trigger  data: {Trigger}          # emitted once the day's index is known
event: payout   data: {Payout}           # one per eligible demo policy (written to DB, idempotent)
event: done     data: {"trigger_id":"uuid","payouts":3,"total_paise":600000}
event: error    data: {"code","message"}
```
Replay writes real rows (event, trigger, payouts, emi_ledger) with `source="replay"` so Realtime subscribers
(Soundbox, merchant app) receive them. Replaying the same date+ward twice is idempotent.

### GET /v1/ops/backtest → contents of `ml/artifacts/backtest.json`
```json
{"generated_at":"...","period":{"start":"2023-01-01","end":"2026-12-06"},"model_version":"...",
 "forecaster":{"wape":0.09,"mape":0.11,"p10_p90_coverage":0.79,"holdout_days":60},
 "wards":[{"ward_code":"L","name":"Kurla","trigger_days":7,"trigger_days_per_year":1.8,"lambda_era5":2.1,
           "precision":0.9,"recall":0.8,"premiums_paise":...,"payouts_paise":...,"loss_ratio":0.62}],
 "area_signal":{"precision":0.92,"recall":0.81,"f1":0.86,"tp":..,"fp":..,"fn":..},
 "portfolio":{"premiums_paise":..,"payouts_paise":..,"loss_ratio":0.64},
 "loss_model":{"mae":0.05,"r2":0.8},
 "trigger_days":[{"date":"2024-07-08","ward_code":"L","precip_mm":186.4,"alr_actual":0.71,"alr_pred":0.66,"area_fired":true}],
 "simulated_sales":true}
```

### GET /v1/ops/lender-sim
```json
{"simulated":true,"wards":[{"ward_code":"L","name":"Kurla","flood_prone":true,
   "without_kavach":{"approval_rate":0.55,"expected_loss_rate":0.071,"bounce_rate":0.09},
   "with_kavach":{"approval_rate":0.72,"expected_loss_rate":0.041,"bounce_rate":0.03}}],
 "curve":[{"score_cutoff":0.1,"approval_without":0.9,"approval_with":0.95}],
 "assumptions":["..."]}
```

### GET /v1/ops/fraud-flags
`{"simulated":true,"items":[{"merchant_id","date","score","reason","display_name","ward_code"}]}` (anti-gaming, refreshed by /jobs/daily)

### GET /v1/ops/settings  /  POST /v1/ops/settings
`{"trigger_mode":"weather_only|dual","thresholds":{"rain_mm":115.6,"heat_tmax_c":45,"heat_anomaly_c":4.5,"heat_tmax_min_c":40,"alr":0.30,"z":3,"min_merchants":20},"model_version":"...","waiting_days":7,"per_event_ward_cap_paise":...,"read_only":false}`
POST body `{"trigger_mode":"dual"}` (only `trigger_mode` is mutable; ignored with 403 when `SETTINGS_READ_ONLY=1`).

---

## Jobs (header `X-Cron-Secret: <CRON_SECRET>`; 401 if wrong, 503 if `CRON_SECRET` unset and `DEV_AUTH!=1`)
All return `{"job":"name","ok":true,"stats":{...},"duration_ms":123}`.
| Path | Does |
|---|---|
| POST /jobs/ingest-weather | Open-Meteo hourly/daily for 6 wards → `weather_hourly`/`weather_daily`; creates rain/heat events |
| POST /jobs/ingest-news | GDELT DOC + Google News RSS → `news_items` → LLM event agent → `events` |
| POST /jobs/tick-sales | Live simulator: hourly sales for today up to now, driven by real current weather (simulated sales) |
| POST /jobs/run-triggers | Trigger engine for today (or `?date=`) → payouts → EMI shield → chain |
| POST /jobs/daily | Tomorrow's forecasts, premium deduction, anti-gaming flags, chain retries |
| POST /jobs/chain-retry | Retry pending chain writes only |

## Realtime (Supabase, read-only from browser)
Tables published: `events`, `triggers`, `payouts`, `emi_ledger`, `hourly_sales`. RLS restricts merchants to their own rows.
In local SQLite mode there is no Realtime; poll `GET /v1/payouts` or use the replay SSE stream.

## Ward codes
`L` Kurla · `FN` Sion/Matunga (F/N) · `GN` Dharavi (G/N) · `KE` Andheri East (K/E) · `MW` Chembur (M/W) · `PN` Malad (P/N).
Boundaries are the real DataMeet BMC ward polygons. 366 real OSM shop points (5 demo merchants per ward = 30).

## Changelog
- v1.0 (2026-12-12): all endpoints implemented and smoke-tested against Supabase and the SQLite fallback.
  Added: `/v1/public/*`, `/v1/policies` (list), `/v1/triggers` (list), `/v1/ops/replay/days`, `/v1/ops/fraud-flags`,
  `/v1/assistant/tts`, `/jobs/chain-retry`.
