import type * as GeoJSON from "geojson";
export type Chain = {
  status: "recorded" | "pending" | "disabled";
  signature: string | null;
  pda: string | null;
  cluster: string;
  program_id: string | null;
  explorer_url: string | null;
  account_layout?: string;
};

export type Merchant = {
  id: string;
  display_name: string;
  category: string;
  ward_code: string;
  ward_name: string;
  lat: number;
  lon: number;
  pincode?: string;
  is_demo?: boolean;
  simulated?: boolean;
};

export type Policy = {
  id: string;
  merchant_id: string;
  quote_id: string;
  status: string;
  start_date: string;
  waiting_until: string;
  end_date: string;
  daily_cover_paise: number;
  premium_daily_paise: number;
  max_days: number;
  days_used: number;
  emi_first?: boolean;
  terms_hash: string;
  terms?: Record<string, unknown>;
  chain: Chain;
  premiums?: { date: string; amount_paise: number; status: string }[];
};

export type Me = {
  user: { id: string; email: string | null; role: "merchant" | "ops" | "insurer" };
  profile: { id: string; role: "merchant" | "ops" | "insurer"; merchant_id: string | null; full_name: string | null; language: string };
  merchant: Merchant | null;
  active_policy: Policy | null;
};

export type PublicStats = {
  protected_today_paise: number;
  active_policies: number;
  merchants: number;
  payouts_paise_30d: number;
  simulated: boolean;
  as_of: string;
};

export type PulseHour = {
  hour: number;
  ts: string;
  expected_paise: number;
  actual_paise: number | null;
  cum_expected_paise: number;
  cum_actual_paise: number | null;
};
export type Pulse = {
  merchant_id: string;
  date: string;
  simulated: boolean;
  model_version: string;
  hours: PulseHour[];
  totals: { expected_paise: number; actual_paise: number; ratio: number | null };
  weather_now?: { precip_mm: number; temp_c: number } | null;
};

export type HistoryDay = {
  date: string;
  actual_paise: number;
  txn_count: number;
  paytm_share: number;
  expected_paise: number | null;
  p10_paise: number | null;
  p90_paise: number | null;
  precip_mm: number | null;
  disrupted: boolean;
};
export type History = {
  merchant_id: string;
  simulated: boolean;
  model_version: string;
  days: HistoryDay[];
  summary: { mean_paise: number; median_paise: number; cv: number };
};

export type Quote = {
  id: string;
  merchant_id: string;
  baseline_paise: number;
  daily_cover_paise: number;
  premium_daily_paise: number;
  max_days: number;
  risk_score: number;
  lambda_per_year: number;
  loading: number;
  expected_annual_payout_paise: number;
  explanation_en: string;
  explanation_hi: string;
  explanation_source: string;
  created_at: string;
  expires_at: string;
  simulated: boolean;
};

export type Peril = "rain" | "heat" | "bandh" | "power" | "flood" | "other";

export type Payout = {
  id: string;
  policy_id: string;
  trigger_id: string;
  merchant_id: string;
  date: string;
  peril: Peril;
  ward_code: string;
  index_value: number;
  threshold: number;
  baseline_paise: number;
  area_loss_ratio: number;
  amount_paise: number;
  emi_covered_paise: number;
  net_to_merchant_paise: number;
  status: string;
  calc_hash: string;
  announced_at: string | null;
  explanation_en: string;
  explanation_hi: string;
  soundbox_text_hi: string;
  chain: Chain;
};
export type Payouts = { simulated: boolean; items: Payout[] };

export type EmiEntry = { date: string; amount_paise: number; status: "paid" | "bounced" | "covered_by_kavach" };
export type Loan = {
  id: string;
  merchant_id: string;
  lender: string;
  principal_paise: number;
  daily_emi_paise: number;
  outstanding_paise: number;
  status: string;
  created_at: string;
  emi_ledger: EmiEntry[];
};
export type Loans = { simulated: boolean; items: Loan[] };

export type Nowcast = { as_of: string; repo: string; rain_trigger_prob?: number; heat_prob?: number; rain_trigger_model?: string; heat_model?: string };

export type Weather = {
  nowcast?: Nowcast | null;
  ward_code: string;
  ward_name: string;
  source: string;
  fetched_at: string;
  current: { time: string; temp_c: number; apparent_temp_c: number; precip_mm: number } | null;
  hourly_next_24h: { ts: string; precip_mm: number; temp_c: number; precip_prob: number | null }[];
  daily: { date: string; precip_mm: number; tmax_c: number; tmin_c: number; apparent_tmax_c: number; precip_prob_max: number | null; risk: "low" | "medium" | "high" }[];
  rain_risk: "low" | "medium" | "high";
};

export type Kpis = {
  active_policies: number;
  premium_written_paise: number;
  payouts_paise: number;
  payouts_count: number;
  loss_ratio: number | null;
  emis_covered: number;
  emi_covered_paise: number;
  failed_emis_avoided: number;
  merchants: number;
  open_review_items: number;
  trigger_mode: string;
  simulated: boolean;
};

export type KEvent = {
  id: string;
  ward_code: string;
  peril: Peril;
  starts_at: string;
  ends_at: string | null;
  source: string;
  confidence: number;
  status: "detected" | "confirmed" | "rejected";
  details: { title?: string; url?: string; evidence?: string; locations?: string[]; severity?: string; [k: string]: unknown } | null;
  explanation_en: string | null;
  explanation_hi: string | null;
  created_at: string;
  needs_review?: boolean;
};

export type WardProps = {
  city?: string;
  code: string;
  name: string;
  risk: number;
  risk_level: "low" | "medium" | "high";
  flood_risk: number;
  heat_risk: number;
  trigger_freq_per_year: number;
  tomorrow_rain_trigger_prob?: number | null;
  tomorrow_heat_prob?: number | null;
  today_precip_mm: number | null;
  forecast_max_precip_mm: number | null;
  merchants: number;
  active_policies: number;
  active_events: number;
  centroid: [number, number];
};
export type OpsMap = {
  type: "FeatureCollection";
  features: { type: "Feature"; geometry: GeoJSON.Geometry; properties: WardProps }[];
  events: KEvent[];
};

export type Trigger = {
  id: string;
  event_id: string | null;
  ward_code: string;
  date: string;
  mode: string;
  index_name: string;
  index_value: number;
  threshold: number;
  area_expected_paise: number | null;
  area_actual_paise: number | null;
  area_loss_ratio: number | null;
  area_z?: number | null;
  n_merchants: number | null;
  fired: boolean;
  shadow: boolean;
  area_fired?: boolean;
  evidence_hash: string;
  evidence?: Record<string, unknown>;
  chain: Chain;
};
export type TriggerDetail = {
  trigger: Trigger;
  event: KEvent | null;
  merchants: { merchant_id: string; display_name: string; expected_paise: number; actual_paise: number }[];
  payouts: Payout[];
  explanation_en: string;
  explanation_hi: string;
  simulated: boolean;
};

export type Proof = {
  kind: "policy" | "trigger" | "payout";
  id: string;
  record: Record<string, unknown>;
  canonical_json: string;
  hash: string;
  stored_hash: string;
  match: boolean;
  explanation_en?: string;
  explanation_hi?: string;
  chain: Chain;
};

export type Backtest = {
  generated_at: string;
  period: { start: string; end: string };
  model_version: string;
  forecaster: { wape: number; mape: number; p10_p90_coverage: number; holdout_days: number };
  wards: { ward_code: string; name: string; trigger_days: number; trigger_days_per_year: number; lambda_era5: number; precision: number | null; recall: number | null; premiums_paise: number; payouts_paise: number; loss_ratio: number | null }[];
  area_signal: { precision: number; recall: number; f1: number; tp: number; fp: number; fn: number };
  portfolio: { premiums_paise: number; payouts_paise: number; loss_ratio: number };
  loss_model?: { mae: number; r2: number };
  trigger_days: { date: string; ward_code: string; precip_mm: number; alr_actual: number; alr_pred: number; area_fired: boolean }[];
  simulated_sales: boolean;
};

export type LenderSim = {
  simulated: boolean;
  wards: {
    ward_code: string;
    name: string;
    flood_prone: boolean;
    without_kavach: { approval_rate: number; expected_loss_rate: number; bounce_rate: number };
    with_kavach: { approval_rate: number; expected_loss_rate: number; bounce_rate: number };
  }[];
  curve: { score_cutoff: number; approval_without: number; approval_with: number }[];
  assumptions: string[];
};

export type Settings = {
  trigger_mode: "weather_only" | "dual";
  thresholds: Record<string, number>;
  model_version: string;
  waiting_days: number;
  per_event_ward_cap_paise: number;
  read_only: boolean;
};
