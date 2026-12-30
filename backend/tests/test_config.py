import pytest

from app.config import Settings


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
