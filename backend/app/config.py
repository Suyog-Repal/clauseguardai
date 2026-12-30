from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    groq_api_key: SecretStr | None = None
    max_upload_mb: int = Field(default=10, ge=1, le=50)
    groq_model: str = "llama-3.3-70b-versatile"

