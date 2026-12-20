---
license: mit
language: [en, hi, mr]
tags: [tabular-classification, text-classification, weather, parametric-insurance, india, scikit-learn]
library_name: sklearn
---

# Dukaan Kavach models

Three small models behind **Dukaan Kavach**, automatic income cover for Paytm Soundbox merchants in Mumbai
(Paytm Build for India hackathon). Live app: https://dukaan-kavach.vercel.app

| File | Task | Trained on (all real data) | Held-out result |
|---|---|---|---|
| `rain_nowcaster.joblib` | P(tomorrow's ward rainfall ≥ 115.6 mm, the IMD *very heavy rain* payout threshold) | 41,640 ward-days of daily weather for 6 Mumbai wards, Open-Meteo / ERA5 archive 2003–2021 | ROC-AUC **0.8851**, PR-AUC 0.0183 vs base rate 0.00257 (test 2022 → today, 28 trigger days) |
| `heat_nowcaster.joblib` | P(tomorrow's ward apparent max temperature ≥ 40 °C) | same weather data | ROC-AUC **0.9664**, PR-AUC 0.5767 vs base rate 0.04385 |
| `news_classifier.joblib` | headline → none / rain / flood / heat / bandh / power (English, Hindi, Marathi) | 1113 real headlines (GDELT, Google News RSS); labels produced by Llama on Groq, distilled into TF-IDF + logistic regression | disruption-vs-none F1 **0.7674**, macro F1 0.6412 (279 held-out headlines) |

Weather models use a **time split** (train ≤ 2021, test 2022 onwards), so there is no leakage from the future.
Features: today's rain, 3/7/14-day rain totals, max/min/apparent temperature and their 3/7-day means, daily range, season.

## How the app uses them
* Merchant home and ops ward cards show **tomorrow's payout-day chance** per ward.
* When the LLM is unavailable, the news agent falls back to `news_classifier` (confidence capped at 0.7, so its
  detections always go to human review and never trigger a payout on their own).

## Load
```python
import joblib
from huggingface_hub import hf_hub_download
m = joblib.load(hf_hub_download("JacellJamble/dukaan-kavach-models", "rain_nowcaster.joblib"))
p = m["model"].predict_proba(features[m["features"]])[:, 1]
clf = joblib.load(hf_hub_download("JacellJamble/dukaan-kavach-models", "news_classifier.joblib"))["model"]
clf.predict(["Mumbai: heavy rain causes waterlogging in Kurla"])
```
Built with scikit-learn 1.9.0. Payout decisions use the official weather threshold, not these models.

## Limits
Rare-event models: very heavy rain is ~1 day per ward per year, so probabilities are small and best read as relative risk.
Headline labels come from an LLM, not human annotators. Merchant sales in the wider product are simulated; these three models use no sales data.
