import json
import logging
from typing import Literal

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response
from starlette.exceptions import HTTPException

from app.config import Settings
from app.contracts import multipart_schema, parse_upload
from app.exports_api import export_router
from app.guardrails.rate_limit import SlidingWindow, client_key
from app.playbooks_api import PlaybookNotFound, playbook_router
from app.review_api import review_router
from app.schemas.contract import ParseError, ParseResult
from app.schemas.export import ExportError
from app.schemas.review import ReviewError
from app.tools.playbook import PlaybookStore

logger = logging.getLogger("clauseguard")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())
logger.propagate = False


class Health(BaseModel):
    status: Literal["ok"] = "ok"


def error(status: int, code: str, headers: dict[str, str] | None = None,
          retry_after: int | None = None) -> JSONResponse:
    detail: dict[str, str | int] = {"code": code}
    if retry_after is not None:
        detail["retry_after"] = retry_after
        headers = {**(headers or {}), "Retry-After": str(retry_after)}
    return JSONResponse({"error": detail}, status_code=status, headers=headers)


def create_app(settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    api = FastAPI(title="ClauseGuard AI")
    store = PlaybookStore.load(settings.playbook_dir)
    parse_limit = SlidingWindow(settings.parse_limit_per_minute, 60, "too_many_requests")
    api.include_router(playbook_router(store))
    api.include_router(review_router(settings, store, transport))
    api.include_router(export_router(settings, parse_limit))  # shares the parsing allowance

    @api.exception_handler(ReviewError)
    async def review_error(_: Request, exc: ReviewError) -> JSONResponse:
        return error(exc.status, exc.code, {"Cache-Control": "no-store"}, exc.retry_after)

    @api.exception_handler(PlaybookNotFound)
    async def missing_playbook(_: Request, exc: PlaybookNotFound) -> JSONResponse:
        return error(404, "playbook_not_found")

    @api.exception_handler(ExportError)
    async def export_error(_: Request, exc: ExportError) -> JSONResponse:
        return error(exc.status, exc.code, {"Cache-Control": "no-store"})

    @api.exception_handler(ParseError)
    async def parse_error(_: Request, exc: ParseError) -> JSONResponse:
        return error(exc.status, exc.code, {"Cache-Control": "no-store"})

    @api.post("/api/v1/contracts/parse", openapi_extra=multipart_schema)
    async def parse_contract(request: Request, response: Response) -> ParseResult:
        parse_limit.take(client_key(request, settings.trusted_proxy_hops))
        response.headers["Cache-Control"] = "no-store"
        return await parse_upload(request, settings.max_upload_mb * 1024**2)

    @api.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return error(exc.status_code, "http_error", exc.headers)

    @api.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error(422, "invalid_request")

    @api.middleware("http")
    async def log_request(request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            response = await call_next(request)
        except Exception:
            response = error(500, "internal_error")
        # Only route templates are safe. Never log URLs, payloads or exceptions.
        route = getattr(request.scope.get("route"), "path", None)
        logger.log(logging.ERROR if response.status_code >= 500 else logging.INFO,
                   json.dumps({"event": "request", "route": route,
                               "status": response.status_code}))
        return response

    # Public values. Seeing them at startup makes a wrong setting obvious.
    logger.info(json.dumps({"event": "startup", "allowed_origins": settings.cors_origins}))
    api.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["GET", "POST"])

    @api.get("/api/v1/health")
    async def health() -> Health:
        return Health()

    return api


app = create_app(Settings())

