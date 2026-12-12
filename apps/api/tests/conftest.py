"""Tests run fully offline: temp SQLite, no LLM keys (template paths), no chain, DEV_AUTH on."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="dk-test-")
os.environ.update({
    "DATABASE_URL": "", "LOCAL_DB_PATH": str(Path(_tmp) / "test.db"), "DEV_AUTH": "1", "CRON_SECRET": "test-secret",
    "GROQ_API_KEY": "", "OPENROUTER_API_KEY": "", "HF_API_TOKEN": "", "XAI_API_KEY": "", "PROGRAM_ID": "",
    "SOLANA_KEYPAIR_JSON": "", "SUPABASE_URL": "", "TRIGGER_MODE": "weather_only", "OPENBLAS_NUM_THREADS": "1",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
