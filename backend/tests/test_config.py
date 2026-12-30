import pytest
from fastapi.testclient import TestClient

from app.config import LOCAL_ORIGINS, Settings
from app.main import create_app


@pytest.mark.parametrize("raw,expected", [("", None), ("  \t", None), ("test-key", "test-key")])
def test_blank_groq_key_is_missing(monkeypatch: pytest.MonkeyPatch, raw: str,
                                   expected: str | None) -> None:
    monkeypatch.setenv("GROQ_API_KEY", raw)
    key = Settings(_env_file=None).groq_api_key
    assert (key.get_secret_value() if key else None) == expected


def test_groq_model_default_and_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    assert Settings(_env_file=None).groq_model == "openai/gpt-oss-120b"
    monkeypatch.setenv("GROQ_MODEL", "other/model")
    assert Settings(_env_file=None).groq_model == "other/model"


@pytest.mark.parametrize("name", ["CORS_ORIGINS", "ALLOWED_ORIGINS"])
@pytest.mark.parametrize("raw", [
    "https://app.example", "https://app.example/", ' "https://app.example" ', '["https://app.example/"]',
    "http://localhost:5173, https://app.example"])
def test_origin_formats_allow_the_browser(monkeypatch: pytest.MonkeyPatch, name: str, raw: str) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv(name, raw)
    client = TestClient(create_app(Settings(_env_file=None)))
    headers = {"Origin": "https://app.example", "Access-Control-Request-Method": "POST"}
    assert client.get("/api/v1/playbooks", headers=headers).headers["access-control-allow-origin"] == "https://app.example"
    assert client.options("/api/v1/contracts/review", headers=headers).status_code == 200


def test_blank_origins_keep_defaults_and_bad_ones_stop_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", " ")
    assert Settings(_env_file=None).cors_origins == LOCAL_ORIGINS
    for raw in ("app.example", "https://app.example/new", "https://*.example"):
        monkeypatch.setenv("CORS_ORIGINS", raw)
        with pytest.raises(ValueError, match="is not an origin"):
            Settings(_env_file=None)
