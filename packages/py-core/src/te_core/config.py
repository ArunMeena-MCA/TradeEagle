"""Application settings, loaded from environment variables (12-factor).

Every tunable lives here so nothing (model ids, endpoints, regions) is hard-coded in business code.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: Literal["dev", "test", "staging", "prod"] = "dev"
    app_name: str = "TradeEagle"
    region: str = "IN"  # data-residency cell this deployment serves
    log_level: str = "INFO"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # --- database / queues / storage
    database_url: str = "postgresql+asyncpg://tradeeagle:tradeeagle@localhost:5432/tradeeagle"
    redis_url: str = "redis://localhost:6379/0"
    pipeline_mode: Literal["celery", "inline"] = "inline"  # inline = run pipeline in-process (dev/tests)
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_root: str = "./.data/objects"
    s3_endpoint_url: str | None = None
    s3_bucket: str = "tradeeagle-docs"
    s3_region: str = "ap-south-1"
    s3_access_key: SecretStr | None = None
    s3_secret_key: SecretStr | None = None

    # --- auth
    auth_mode: Literal["dev", "oidc"] = "dev"
    dev_jwt_secret: SecretStr = SecretStr("dev-only-change-me-dev-only-change-me")
    oidc_issuer: str = "http://localhost:8080/realms/tradeeagle"
    oidc_audience: str = "tradeeagle-api"
    token_ttl_seconds: int = 8 * 3600

    # --- crypto: 32-byte base64 key for envelope encryption in dev; KMS-wrapped key in prod.
    data_key_b64: SecretStr = SecretStr("ZGV2LWRhdGEta2V5LTMyLWJ5dGVzLWxvbmctISEhISE=")

    # --- AI providers. Routes map to "provider:model" in config, never in code.
    # anthropic -> the LLM_ROUTE_* specs below; gemini -> GEMINI_MODEL for every route; mock -> offline heuristics
    llm_provider_default: Literal["anthropic", "gemini", "litellm", "mock"] = "mock"
    anthropic_api_key: SecretStr | None = None
    anthropic_base_url: str | None = None  # regional / private endpoint
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.6-flash"  # exact id: run scripts/list_gemini_models.py
    gemini_model_overrides: dict[str, str] = Field(default_factory=dict)  # e.g. {"extraction": "gemini-x-pro"}
    llm_route_classification: str = "anthropic:claude-haiku-5-5"
    llm_route_extraction: str = "anthropic:claude-sonnet-5-5"
    llm_fallbacks: dict[str, list[str]] = Field(default_factory=dict)  # route -> ["litellm:azure/x", ...]
    llm_timeout_seconds: float = 120.0
    llm_max_retries: int = 2
    llm_monthly_budget_usd: float = 5000.0

    ocr_provider: Literal["native", "azure_di", "mock"] = "native"
    azure_di_endpoint: str | None = None
    azure_di_key: SecretStr | None = None

    redaction_level_default: Literal["none", "pii", "strict"] = "pii"
    # Document verification: training mode reports SPECIMEN/SAMPLE marks and illustrative future dates as info
    # instead of failures (for sample packs). Must be false in production.
    verification_training_mode: bool = False
    prompts_dir: str = "prompts"

    # --- pipeline thresholds
    field_review_confidence: float = 0.80
    classification_min_confidence: float = 0.70
    max_upload_mb: int = 50
    max_pages_per_file: int = 300

    @property
    def is_dev(self) -> bool:
        return self.env in ("dev", "test")

    @field_validator("anthropic_api_key", "gemini_api_key", "azure_di_key", mode="before")
    @classmethod
    def _blank_is_unset(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v  # "GEMINI_API_KEY=" means not configured

    def route(self, name: str) -> str:
        return str(getattr(self, f"llm_route_{name}"))

    def gemini_route_model(self, name: str) -> str:
        return self.gemini_model_overrides.get(name, self.gemini_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
