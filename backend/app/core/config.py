import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse

from cryptography.fernet import Fernet
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        case_sensitive=False,
    )

    app_name: str = "NimbusIQ"
    environment: Literal["development", "testing", "staging", "production"] = (
        "development"
    )

    # Separate DB roles: owner runs Alembic migrations; non-superuser runs app queries under RLS.
    database_app_url: str = ""
    nimbusiq_encryption_key: str
    # Session & cookies
    session_ttl_hours: int = Field(default=12, ge=1, le=12)
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict"] = "lax"
    session_cookie_name: str = "nimbusiq_session"
    csrf_cookie_name: str = "nimbusiq_csrf"

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Private storage (never served directly as static files)
    private_storage_dir: str = "./private_storage"

    # Primary LLM Provider: Groq API (strictly server-side; never exposed to frontend/logs)
    groq_enable_agents: bool = False
    groq_enable_help: bool = False
    groq_api_key: str = Field(default="", repr=False)
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_model: str = "openai/gpt-oss-20b"
    groq_timeout_seconds: float = 30.0
    groq_max_retries: int = 2

    # Rate limits
    rate_limit_auth_per_minute: int = 20
    rate_limit_api_per_minute: int = 120

    # Dedicated Admin / Owner Portal identity
    admin_org_name: str = "Miracle"
    admin_org_slug: str = "miracle-cloud"
    admin_email: str = "giridharsyamsamsani@gmail.com"

    # Optional Live AWS cross-account read-only connector (STS AssumeRole + ExternalId)
    nimbus_aws_account_id: str = "401811812356"
    nimbus_aws_access_key_id: str = Field(default="", repr=False)
    nimbus_aws_secret_access_key: str = Field(default="", repr=False)
    nimbus_aws_region: str = "us-east-1"
    aws_cost_explorer_min_interval_hours: int = Field(default=24, ge=1, le=168)

    @field_validator("nimbusiq_encryption_key", mode="after")
    @classmethod
    def ensure_encryption_key(cls, value: str, info) -> str:
        Fernet(value.encode())
        return value

    @model_validator(mode="after")
    def check_security(self):
        if not self.database_app_url:
            raw_db_url = os.environ.get("DATABASE_URL", "").strip()
            app_pw = os.environ.get("NIMBUSIQ_APP_DB_PASSWORD", "").strip()
            if raw_db_url and app_pw:
                parsed = urlparse(raw_db_url)
                host_part = parsed.hostname or "localhost"
                if parsed.port:
                    host_part = f"{host_part}:{parsed.port}"
                query_pairs = []
                for k, v in parse_qsl(parsed.query, keep_blank_values=True):
                    if k == "sslmode":
                        if v in ("require", "verify-ca", "verify-full"):
                            query_pairs.append(("ssl", "require"))
                    else:
                        query_pairs.append((k, v))
                self.database_app_url = urlunparse(
                    (
                        "postgresql+asyncpg",
                        f"nimbusiq_app:{quote(app_pw, safe='')}@{host_part}",
                        parsed.path,
                        parsed.params,
                        urlencode(query_pairs),
                        "",
                    )
                )
        if not self.database_app_url:
            raise ValueError("DATABASE_APP_URL (or DATABASE_URL + NIMBUSIQ_APP_DB_PASSWORD) is required")
        if self.environment not in ("development", "testing"):
            raise ValueError(
                "External deployment disabled until managed mail and security release checks"
            )
        if "*" in self.cors_origins:
            raise ValueError("Explicit origins required")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]

    @property
    def storage_path(self) -> Path:
        path = Path(self.private_storage_dir).resolve()
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
