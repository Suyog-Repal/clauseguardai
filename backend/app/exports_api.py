"""POST /contracts/export: reports and the revised contract. No model is called."""
import re
from base64 import b64encode
from datetime import UTC, datetime
from pathlib import PurePath

from fastapi import APIRouter, Request, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.contracts import multipart_schema, read_upload
from app.guardrails.rate_limit import SlidingWindow, client_key
from app.schemas.export import ExportError, ExportRequest, ExportResult
from app.services import render
from app.services.decisions import check_decisions
from app.services.extraction import extract
from app.services.report import build
from app.services.revise import revise

MAX_REQUEST = 4 * 1024**2
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_schema = multipart_schema["requestBody"]["content"]["multipart/form-data"]["schema"]
export_schema = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    **_schema, "required": ["file", "request"],
    "properties": {**_schema["properties"], "request": {
        "type": "string", "description": "JSON with format, report, entries and reviewer."}}}}}}}


def export(data: bytes, name: str, request: ExportRequest, now: datetime) -> ExportResult:
    contract = extract(data, name)
    decisions = check_decisions(request, contract)
    # Reports also say which approved changes can be placed in the document.
    result = revise(data, contract, decisions.approved)
    stem = re.sub(r"[^\w .()-]+", "_", PurePath(name).stem)[:120].strip() or "contract"
    if request.format == "revised_docx":
        content, media, filename = result.data, WORD, f"{stem} - revised.docx"
    else:
        blocks = build(decisions, contract, result, request.reviewer, now)
        if request.format == "report_pdf":
            content, media, filename = render.pdf(blocks, name), "application/pdf", f"{stem} - review report.pdf"
        else:
            content, media, filename = render.docx(blocks, name), WORD, f"{stem} - review report.docx"
    return ExportResult(filename=filename, media_type=media, applied=result.applied, withheld=result.withheld,
                        content=b64encode(content).decode() if content else None)


def export_router(settings: Settings, limit: SlidingWindow) -> APIRouter:
    router = APIRouter()

    @router.post("/api/v1/contracts/export", openapi_extra=export_schema)
    async def export_review(request: Request, response: Response) -> ExportResult:
        limit.take(client_key(request, settings.trusted_proxy_hops))
        data, name, fields = await read_upload(request, settings.max_upload_mb * 1024**2, fields=1,
                                               field_bytes=MAX_REQUEST)
        try:
            body = ExportRequest.model_validate_json(fields.get("request", ""))
        except ValidationError as exc:  # details could quote the contract
            raise ExportError("invalid_export") from exc
        response.headers["Cache-Control"] = "no-store"
        return await run_in_threadpool(export, data, name, body, datetime.now(UTC))

    return router
