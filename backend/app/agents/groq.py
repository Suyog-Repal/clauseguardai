"""Async Groq chat client with strict structured output and bounded retries."""
import asyncio
import json
import math
import random
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal, Self

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.schemas.review import ModelCall, ReviewError

# https://console.groq.com/docs/structured-outputs lists models with constrained decoding.
STRICT_MODELS = {"openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"}
RETRYABLE = {"timeout", "connection_failed", "provider_unavailable", "invalid_output"}
FATAL = {"ai_auth_failed", "model_unavailable", "quota_exhausted"}  # every later call would fail too
MAX_RATE_LIMIT_WAITS = 5
QUOTA_SECONDS = 90  # per-minute limits clear sooner, so a longer wait is a daily quota
UNSUPPORTED = {"title", "default", "description", "minLength", "maxLength", "pattern",
               "minimum", "maximum", "minItems", "maxItems"}


class ModelError(Exception):
    def __init__(self, code: str, call: ModelCall):
        self.code = code
        self.call = call
        super().__init__(code)


def strict_schema(model: type[BaseModel], enums: dict[str, list[str]]) -> dict[str, Any]:
    """Reduce a Pydantic schema to Groq's strict subset and pin IDs to known values."""
    def visit(node: Any, name: str = "") -> Any:
        if isinstance(node, list):
            return [visit(n, name) for n in node]
        if not isinstance(node, dict):
            return node
        out: dict[str, Any] = {}
        for key, item in node.items():
            if key in UNSUPPORTED:
                continue
            if key in ("properties", "$defs"):
                out[key] = {k: visit(v, k if key == "properties" else "") for k, v in item.items()}
            else:
                out[key] = visit(item, name)
        if out.get("type") == "object":
            out["required"] = list(out.get("properties", {}))
            out["additionalProperties"] = False
        if out.get("type") == "string" and enums.get(name):
            out["enum"] = enums[name]
        return out

    return visit(model.model_json_schema())


def seconds(text: str | None) -> float | None:
    """Parse Retry-After (7) and Groq reset values (2m59.56s, 120ms)."""
    if not text:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return float(text)
    parts = re.findall(r"(\d+(?:\.\d+)?)(ms|h|m|s)", text)
    scale = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
    return sum(float(n) * scale[u] for n, u in parts) if parts else None


class GroqClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        if settings.groq_api_key is None:
            raise ReviewError("ai_not_configured", 503)
        self.model = settings.groq_model
        self.max_tokens = settings.groq_max_completion_tokens
        self._effort = settings.groq_reasoning_effort
        self._retries = settings.groq_max_retries
        self._slots = asyncio.Semaphore(settings.groq_max_concurrency)
        self._sleep = sleep
        self._resume_at = 0.0  # shared, so one 429 pauses every worker
        self.fatal: str | None = None
        self.retry_after: int | None = None  # set when the provider quota is used up
        self._http = httpx.AsyncClient(
            base_url=settings.groq_base_url.rstrip("/") + "/", transport=transport,
            timeout=httpx.Timeout(settings.groq_timeout_seconds, connect=10),
            headers={"Authorization": f"Bearer {settings.groq_api_key.get_secret_value()}"})

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()

    async def model_exists(self) -> bool:
        try:
            response = await self._http.get(f"models/{self.model}")
        except httpx.HTTPError as exc:
            raise ReviewError("connection_failed") from exc
        if response.status_code in (401, 403):
            raise ReviewError("ai_auth_failed", 503)
        return response.status_code == 200

    async def complete[T: BaseModel](
        self, agent: Literal["understanding", "redlining", "verification"], system: str, user: str,
        output: type[T], enums: dict[str, list[str]], deadline: float, max_tokens: int | None = None,
    ) -> tuple[T, ModelCall]:
        call = ModelCall(agent=agent, model=self.model, status="ok")
        schema = strict_schema(output, enums)
        # The provider reserves the output allowance, so ask only for what is likely needed.
        allowance = min(max_tokens or self.max_tokens, self.max_tokens)
        body: dict[str, Any] = {"model": self.model, "temperature": 0,
                                "max_completion_tokens": allowance}
        if self.model in STRICT_MODELS:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": output.__name__, "strict": True, "schema": schema}}
        else:  # JSON mode does not enforce a schema; Pydantic still does.
            body["response_format"] = {"type": "json_object"}
            system += "\nReturn one JSON object matching this schema:\n" + json.dumps(schema)
        if self.model.startswith("openai/gpt-oss"):
            body |= {"reasoning_effort": self._effort, "include_reasoning": False}
        body["messages"] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        size = len(json.dumps(body, ensure_ascii=False)) // 4
        started = time.monotonic()
        failures = waits = 0
        while True:
            if self.fatal:
                code: str = self.fatal
                break
            now = time.monotonic()
            if now >= deadline:
                code = "deadline_exceeded"
                break
            if self._resume_at > now:
                if self._resume_at >= deadline:
                    code = "rate_limited"
                    break
                await self._sleep(self._resume_at - now)
                continue
            result, retry_after = await self._attempt(
                body, output, size + body["max_completion_tokens"], deadline, call)
            if not isinstance(result, str):
                call.latency_ms = round((time.monotonic() - started) * 1000)
                return result, call
            code = result
            if code == "output_truncated" and body["max_completion_tokens"] < self.max_tokens:
                body["max_completion_tokens"] = self.max_tokens
                continue
            if code == "rate_limited" and retry_after is not None and retry_after > QUOTA_SECONDS:
                code = "quota_exhausted"
                self.retry_after = math.ceil(retry_after)
            if code in FATAL:
                self.fatal = code
            if code == "rate_limited" and waits < MAX_RATE_LIMIT_WAITS:
                waits += 1
                pause = (retry_after if retry_after is not None else 2 ** waits) + random.uniform(0, 0.5)
                self._resume_at = max(self._resume_at, time.monotonic() + pause)
                continue
            if code not in RETRYABLE or failures >= self._retries:
                break
            failures += 1
            if code == "invalid_output":
                # An identical request tends to fail the same way, and strict mode can
                # report a cut-off answer as invalid.
                body |= {"temperature": 0.2, "max_completion_tokens": self.max_tokens}
            pause = retry_after if retry_after is not None else 2 ** (failures - 1) + random.uniform(0, 0.5)
            await self._sleep(max(0, min(pause, deadline - time.monotonic())))
        call.status = code
        call.latency_ms = round((time.monotonic() - started) * 1000)
        raise ModelError(code, call)

    async def _attempt[T: BaseModel](self, body: dict[str, Any], output: type[T], estimate: int,
                                     deadline: float, call: ModelCall) -> tuple[T | str, float | None]:
        """Return validated output, or an error code and an optional wait."""
        try:
            async with asyncio.timeout(max(0, deadline - time.monotonic())), self._slots:
                if self._resume_at > time.monotonic():
                    return "rate_limited", self._resume_at - time.monotonic()
                call.attempts += 1
                response = await self._http.post("chat/completions", json=body)
        except (httpx.TimeoutException, TimeoutError):
            return "timeout", None
        except httpx.HTTPError:
            return "connection_failed", None
        self._pace(response.headers, estimate)
        if response.status_code != 200:
            return self._error(response), seconds(response.headers.get("retry-after"))
        try:
            data = response.json()
            usage = data.get("usage") or {}
            call.prompt_tokens += int(usage.get("prompt_tokens") or 0)
            call.completion_tokens += int(usage.get("completion_tokens") or 0)
            choice = data["choices"][0]
            if choice.get("finish_reason") == "length":
                return "output_truncated", None
            return output.model_validate_json(choice["message"]["content"] or ""), None
        except (ValueError, ValidationError, KeyError, IndexError, TypeError, AttributeError):
            return "invalid_output", None

    def _pace(self, headers: httpx.Headers, estimate: int) -> None:
        """Wait for the token window before a request that would be refused."""
        try:
            remaining = float(headers.get("x-ratelimit-remaining-tokens", math.inf))
        except ValueError:
            return
        reset = seconds(headers.get("x-ratelimit-reset-tokens"))
        if remaining < estimate and reset:
            self._resume_at = max(self._resume_at, time.monotonic() + min(reset, 90))

    @staticmethod
    def _error(response: httpx.Response) -> str:
        """Map a provider error to a safe code. Provider messages may echo input."""
        try:
            detail = str(response.json()["error"].get("code") or "")
        except (ValueError, KeyError, TypeError, AttributeError):
            detail = ""
        status = response.status_code
        if status in (401, 403):
            return "ai_auth_failed"
        if status == 404 or detail in ("model_not_found", "model_decommissioned"):
            return "model_unavailable"
        if status == 413:
            return "request_too_large"
        if status == 429:
            return "rate_limited"
        if detail == "json_validate_failed" or status == 422:
            return "invalid_output"
        if status == 498 or status >= 500:
            return "provider_unavailable"
        return "request_rejected"
