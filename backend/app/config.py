"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'twiggy_genie.db').as_posix()}"

    # Security & auth
    jwt_secret: str = "dev-only-secret-change-in-production-twiggy-genie-2026"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 days
    confirmation_ttl_seconds: int = 600  # 10 minutes
    eval_token_rate_limit_per_minute: int = 60

    # Money rules (integer paise)
    tax_rate_percent: int = 5
    delivery_fee_paise: int = 2500  # ₹25
    high_value_threshold_paise: int = 200000  # ₹2,000

    # LLM Provider
    llm_provider: str = "gemini"
    llm_model: str = "gemini-2.5-flash"
    gemini_api_key: str = ""
    max_agent_tool_calls_per_turn: int = 8

    # URLs & CORS
    backend_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"
    mcp_server_url: str = "http://localhost:8000/mcp"
    cors_origins: str = ""

    # Runtime toggles
    order_simulator_interval: int = 15
    enable_order_simulator: bool = True
    enforce_open_hours: bool = False

    # Dataset path
    dataset_dir: str = str(PROJECT_ROOT / "dataset")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_url(cls, v: str) -> str:
        if isinstance(v, str):
            # Support Render/Railway/Neon style postgres:// URLs
            if v.startswith("postgres://"):
                return v.replace("postgres://", "postgresql+psycopg://", 1)
            if v.startswith("postgresql://") and "+psycopg" not in v:
                return v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v

    def get_cors_origins(self) -> list[str]:
        origins = [self.frontend_url]
        if self.cors_origins:
            origins.extend([o.strip() for o in self.cors_origins.split(",") if o.strip()])
        # Ensure local dev works cleanly
        for local in ("http://localhost:3000", "http://127.0.0.1:3000"):
            if local not in origins:
                origins.append(local)
        return list(dict.fromkeys(origins))


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
