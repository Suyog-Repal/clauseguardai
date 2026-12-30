import json
import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.tools.playbook import DEFAULT_DIR

LOCAL_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8",
                                      populate_by_name=True)
    # Either name works. An unrecognized name would silently leave only the local defaults.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=LOCAL_ORIGINS, validation_alias=AliasChoices("cors_origins", "allowed_origins"))
    groq_api_key: SecretStr | None = None
    max_upload_mb: int = Field(default=10, ge=1, le=50)
    playbook_dir: Path = DEFAULT_DIR
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_reasoning_effort: Literal["low", "medium", "high"] = "low"
    groq_timeout_seconds: float = Field(default=60, ge=1, le=300)
    groq_max_retries: int = Field(default=2, ge=0, le=5)
    groq_max_concurrency: int = Field(default=2, ge=1, le=8)
    # Groq counts this allowance against tokens per minute, so keep it modest.
    groq_max_completion_tokens: int = Field(default=3500, ge=500, le=32000)
    review_timeout_seconds: int = Field(default=300, ge=10, le=1800)
    review_max_characters: int = Field(default=100_000, ge=1000, le=1_000_000)
    review_max_active: int = Field(default=2, ge=1, le=20)
    # Public deployment limits, kept in memory per process. 0 turns a limit off.
    review_limit_per_client: int = Field(default=5, ge=0)
    review_limit_window_seconds: int = Field(default=3600, ge=1, le=86400)
    review_limit_per_day: int = Field(default=20, ge=0)  # all callers together
    parse_limit_per_minute: int = Field(default=30, ge=0)
    # Number of reverse proxies in front of the API that append X-Forwarded-For.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def read_origins(cls, value: object) -> object:
        """Accept a JSON list or comma-separated origins, as hosting dashboards vary."""
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return LOCAL_ORIGINS
            value = json.loads(text) if text.startswith("[") else text.split(",")
        if not isinstance(value, list):
            return value
        origins = [str(v).strip().strip("\"'").rstrip("/").lower() for v in value]
        for origin in origins:
            # Browsers send only scheme, host and port, so anything else can never match.
            if origin != "*" and not re.fullmatch(r"https?://[^/\s,*]+", origin):
                raise ValueError(f"{origin!r} is not an origin such as https://app.example.com")
        return origins

    @field_validator("groq_api_key", mode="before")
    @classmethod
    def blank_key_is_missing(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value
