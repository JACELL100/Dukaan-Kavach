"""All configuration comes from env (apps/api/.env locally). Every key is optional: the API starts without any
of them and degrades gracefully (SQLite, template text instead of LLM, chain disabled)."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[1]
REPO = API_DIR.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(API_DIR / ".env"), env_file_encoding="utf-8", extra="ignore",
                                      protected_namespaces=())

    # database
    database_url: str = ""
    local_db_path: str = str(API_DIR / "data" / "local.db")
    db_pool_size: int = 5

    # supabase
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""

    # auth
    dev_auth: bool = False
    ops_emails: str = ""
    cors_origins: str = "http://localhost:3000"

    # llm
    llm_providers: str = "groq,openrouter,hf"
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    xai_api_key: str = ""
    hf_api_token: str = ""
    llm_model_fast: str = ""
    llm_model_smart: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_model_fast: str = "openai/gpt-oss-20b"
    openrouter_model: str = "nvidia/nemotron-3.5-lightning:free,google/gemma-4-26b-a4b-it:free"  # comma list
    xai_model: str = "grok-3-mini"
    hf_model: str = "Qwen/Qwen3.5-9B,meta-llama/Llama-3.1-8B-Instruct"
    groq_stt_model: str = "whisper-large-v3-turbo"
    llm_timeout_s: float = 15.0

    # chain
    solana_rpc_url: str = "https://api.devnet.solana.com"
    solana_keypair_json: str = ""
    program_id: str = ""
    solana_cluster: str = "devnet"

    # telegram notifications (optional)
    telegram_bot_token: str = ""
    telegram_ops_chat_id: str = ""
    telegram_merchant_chat_id: str = ""

    # AI calling agent (OpenLine SIM gateway; the worker runs on the venue laptop: python -m app.calling)
    openline_url: str = "http://127.0.0.1:8787"
    openline_api_key: str = ""
    openline_device_id: str = ""
    # CALL_EMBEDDED=true runs gateway + agent + worker inside the API process (Render); see app/calling/embedded.py
    call_embedded: bool = False
    openline_public_url: str = ""  # address the phone pairs with, e.g. https://dukaan-kavach-api.onrender.com
    openline_dir: str = ""  # OpenLine server checkout (default apps/api/.openline/server)
    openline_node: str = ""  # node binary (default apps/api/.node/bin/node, then PATH)
    call_agent_host: str = "127.0.0.1"
    call_agent_port: int = 9101
    call_agent_ws_url: str = "ws://127.0.0.1:9101/agent"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    groq_model_agent: str = "openai/gpt-oss-120b"
    openrouter_models: str = "nvidia/nemotron-3.5-lightning:free,google/gemma-4-26b-a4b-it:free"
    call_stt_model: str = "whisper-large-v3-turbo"
    call_tts_voice: str = "hi-IN-SwaraNeural"
    call_tts_voice_en: str = "en-IN-NeerjaNeural"
    call_max_attempts: int = 2
    call_retry_minutes: int = 2
    call_max_seconds: int = 300
    call_queue_ttl_minutes: int = 60
    call_require_audio: bool = True
    call_save_audio: bool = True  # caller utterances as WAV under calling/recordings/ (git-ignored), for debugging STT
    call_hours_start: int = 9
    call_hours_end: int = 20
    demo_call_number: str = ""  # default destination for chat-initiated calls (set in .env, never committed)
    call_auto: bool = True   # queue warning / payout / premium calls automatically (only consenting shops with a phone)

    # engine
    cron_secret: str = ""
    trigger_mode: str = "weather_only"
    settings_read_only: bool = False
    model_version: str = ""
    waiting_days: int = 7
    per_event_ward_cap_paise: int = 50_00_000_00  # Rs 50 lakh per ward per event (reinsurance-style cap)

    # paths
    artifacts_dir: str = str(REPO / "ml" / "artifacts")
    policy_wording_path: str = str(REPO / "docs" / "policy-wording.md")

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def ops_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.ops_emails.split(",") if e.strip()}

    @property
    def chain_enabled(self) -> bool:
        return bool(self.program_id and self.solana_keypair_json)

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token)


settings = Settings()
