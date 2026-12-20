"""Publish ml/artifacts/hf/* to the Hugging Face model repo with a model card. Run from apps/api."""
import json
import sys
from pathlib import Path

from huggingface_hub import HfApi

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from app.config import settings  # noqa: E402

ART = Path(__file__).resolve().parent / "artifacts" / "hf"
REPO = "JacellJamble/dukaan-kavach-models"
m = json.loads((ART / "metrics.json").read_text())
r, h, n = m["rain_nowcaster"], m["heat_nowcaster"], m["news_classifier"]

card = f"""---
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
| `rain_nowcaster.joblib` | P(tomorrow's ward rainfall ≥ 115.6 mm, the IMD *very heavy rain* payout threshold) | {r['train_rows']:,} ward-days of daily weather for 6 Mumbai wards, Open-Meteo / ERA5 archive 2003–2021 | ROC-AUC **{r['roc_auc']}**, PR-AUC {r['pr_auc']} vs base rate {r['base_rate']} (test 2022 → today, {r['positives_test']} trigger days) |
| `heat_nowcaster.joblib` | P(tomorrow's ward apparent max temperature ≥ 40 °C) | same weather data | ROC-AUC **{h['roc_auc']}**, PR-AUC {h['pr_auc']} vs base rate {h['base_rate']} |
| `news_classifier.joblib` | headline → none / rain / flood / heat / bandh / power (English, Hindi, Marathi) | {n['examples']} real headlines (GDELT, Google News RSS); labels produced by Llama on Groq, distilled into TF-IDF + logistic regression | disruption-vs-none F1 **{n['disruption_f1']}**, macro F1 {n['macro_f1']} ({n['test_examples']} held-out headlines) |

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
m = joblib.load(hf_hub_download("{REPO}", "rain_nowcaster.joblib"))
p = m["model"].predict_proba(features[m["features"]])[:, 1]
clf = joblib.load(hf_hub_download("{REPO}", "news_classifier.joblib"))["model"]
clf.predict(["Mumbai: heavy rain causes waterlogging in Kurla"])
```
Built with scikit-learn 1.9.0. Payout decisions use the official weather threshold, not these models.

## Limits
Rare-event models: very heavy rain is ~1 day per ward per year, so probabilities are small and best read as relative risk.
Headline labels come from an LLM, not human annotators. Merchant sales in the wider product are simulated; these three models use no sales data.
"""
(ART / "README.md").write_text(card, encoding="utf-8")
api = HfApi(token=settings.hf_api_token)
api.create_repo(REPO, repo_type="model", exist_ok=True, private=False)
api.upload_folder(folder_path=str(ART), repo_id=REPO, repo_type="model", commit_message="Train on real data: rain/heat nowcasters + news classifier")
print("published https://huggingface.co/" + REPO, [f for f in api.list_repo_files(REPO)])
