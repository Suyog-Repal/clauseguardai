"""POST /contracts/review as one JSON report or a stream of progress events."""
import asyncio
import json
import math
import time
from collections.abc import AsyncIterator

import httpx
from fastapi import APIRouter, Request
from pydantic import BaseModel
from starlette.responses import Response, StreamingResponse

from app.agents.groq import GroqClient
from app.config import Settings
from app.contracts import multipart_schema, read_upload
from app.guardrails.rate_limit import SlidingWindow, client_key
from app.playbooks_api import PlaybookNotFound
from app.schemas.contract import ParseError
from app.schemas.playbook import Playbook
from app.schemas.review import ReviewError, ReviewProgress, ReviewReport
from app.services.review import review_contract
from app.tools.playbook import PlaybookStore

STREAM = "application/x-ndjson"
HEARTBEAT_SECONDS = 10
_schema = multipart_schema["requestBody"]["content"]["multipart/form-data"]["schema"]
review_schema = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    **_schema, "required": ["file", "playbook_id"],
    "properties": {**_schema["properties"], "playbook_id": {"type": "string"}}}}}}}


class ReportEvent(BaseModel):
    type: str = "report"
    report: ReviewReport


def review_router(settings: Settings, store: PlaybookStore,
                  transport: httpx.AsyncBaseTransport | None = None) -> APIRouter:
    router = APIRouter()
    active = 0
    quota_until = 0.0  # the provider said its quota is used up until then
    per_client = SlidingWindow(settings.review_limit_per_client,
                               settings.review_limit_window_seconds, "review_limit_reached")
    per_day = SlidingWindow(settings.review_limit_per_day, 86400, "daily_limit_reached")

    def admit(client: str) -> None:
        """Refuse before any model call. Only admitted reviews use up an allowance."""
        if active >= settings.review_max_active:
            raise ReviewError("review_busy", 503, 30)
        if (wait := quota_until - time.monotonic()) > 0:
            raise ReviewError("quota_exhausted", 503, math.ceil(wait))
        per_client.check(client)
        per_day.take("all")
        per_client.add(client)

    async def run(data: bytes, name: str, playbook: Playbook,
                  queue: asyncio.Queue[ReviewProgress] | None = None) -> ReviewReport:
        nonlocal active, quota_until
        if active >= settings.review_max_active:
            raise ReviewError("review_busy", 503, 30)
        active += 1
        try:
            async with GroqClient(settings, transport) as client:
                try:
                    return await review_contract(data, name, playbook, settings, client,
                                                 queue.put_nowait if queue else lambda event: None)
                finally:
                    if client.retry_after is not None:
                        quota_until = time.monotonic() + client.retry_after
        finally:
            active -= 1

    async def events(data: bytes, name: str, playbook: Playbook) -> AsyncIterator[str]:
        """Closing the connection cancels the review and its model calls."""
        queue: asyncio.Queue[ReviewProgress] = asyncio.Queue()
        task = asyncio.create_task(run(data, name, playbook, queue))
        try:
            while not (task.done() and queue.empty()):
                getter = asyncio.create_task(queue.get())
                done, _ = await asyncio.wait({getter, task}, timeout=HEARTBEAT_SECONDS,
                                             return_when=asyncio.FIRST_COMPLETED)
                if getter in done:
                    yield getter.result().model_dump_json() + "\n"
                    continue
                getter.cancel()
                if not done:
                    yield '{"type":"heartbeat"}\n'
            try:
                yield ReportEvent(report=task.result()).model_dump_json() + "\n"
            except (ReviewError, ParseError) as exc:
                yield json.dumps({"type": "error", "code": exc.code,
                                  "retry_after": getattr(exc, "retry_after", None)}) + "\n"
            except Exception:  # never expose or log details: they may quote the contract
                yield '{"type":"error","code":"internal_error"}\n'
        finally:
            task.cancel()

    @router.post("/api/v1/contracts/review", openapi_extra=review_schema, response_model=ReviewReport)
    async def review(request: Request, response: Response) -> ReviewReport | Response:
        data, name, fields = await read_upload(request, settings.max_upload_mb * 1024**2, fields=1)
        playbook_id = fields.get("playbook_id")
        if not playbook_id:
            raise ParseError("playbook_required", 400)
        playbook = store.get(playbook_id)
        if playbook is None:
            raise PlaybookNotFound
        if settings.groq_api_key is None:
            raise ReviewError("ai_not_configured", 503)
        admit(client_key(request, settings.trusted_proxy_hops))
        headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        if STREAM in request.headers.get("accept", ""):
            return StreamingResponse(events(data, name, playbook), media_type=STREAM, headers=headers)
        response.headers["Cache-Control"] = "no-store"
        return await run(data, name, playbook)

    return router
