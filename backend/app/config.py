"""Configuration.

Two layers:
  - Static defaults (Settings class): read from env vars / .env at import time.
  - Runtime overrides (runtime.py): read from the `settings` DB table, fall
    back to these defaults. Mutated by the Settings UI.

The split lets the app boot with sane defaults even before the DB exists,
then pick up user-configured values once the DB is up.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Database
    database_url: str = "sqlite:///./meetings.db"

    # ── ASR ──────────────────────────────────────────────────────────────
    # FunASR streaming ASR WebSocket server (NVIDIA host).
    funasr_ws_url: str = "ws://localhost:10095"
    # "stub"     — fake ASR for UI dev (no GPU needed)
    # "funasr"   — real FunASR via the WS server above
    # "funasr_cpu" — attempt FunASR on CPU (slow, for local testing)
    asr_backend: str = "stub"

    # ── Translation ──────────────────────────────────────────────────────
    # OpenAI-compatible endpoint. Works for vLLM (GPU host) AND LM Studio
    # (local). Default points at LM Studio on the LAN.
    translator_base_url: str = "http://192.168.1.16:1234/v1"
    translator_model: str = "lfm2.5-2.6b-mlx"
    translator_api_key: str = "not-needed"  # LM Studio ignores it; vLLM too
    # Master switch — set False to use the stub translator (no LLM needed)
    translator_enabled: bool = True

    # ── Storage ──────────────────────────────────────────────────────────
    audio_storage_path: Path = Path("./audio")


settings = Settings()
