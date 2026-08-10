"""Application configuration, all env-driven."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Database
    database_url: str = "sqlite:///./meetings.db"

    # FunASR streaming ASR WebSocket server
    funasr_ws_url: str = "ws://localhost:10095"
    # When True, connect to real FunASR; when False, use StubAsrClient (Mac dev).
    funasr_enabled: bool = False

    # vLLM OpenAI-compatible translation endpoint
    vllm_base_url: str = "http://localhost:8000/v1"
    vllm_model: str = "Qwen/Qwen2.5-7B-Instruct"
    # When True, skip real vLLM calls (dev on Mac without GPU)
    translator_enabled: bool = False

    # Audio storage
    audio_storage_path: Path = Path("./audio")


settings = Settings()
