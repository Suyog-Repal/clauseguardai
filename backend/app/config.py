from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.tools.playbook import DEFAULT_DIR


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    groq_api_key: SecretStr | None = None
    max_upload_mb: int = Field(default=10, ge=1, le=50)
    playbook_dir: Path = DEFAULT_DIR
    groq_model: str = "openai/gpt-oss-120b"

    @field_validator("groq_api_key", mode="before")
    @classmethod
    def blank_key_is_missing(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value
