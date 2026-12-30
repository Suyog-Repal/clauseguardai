import json
import logging
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response
from starlette.exceptions import HTTPException

from app.config import Settings

logger = logging.getLogger("clauseguard")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())
logger.propagate = False


class Health(BaseModel):
    status: Literal["ok"] = "ok"


def error(status: int, code: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code}}, status_code=status, headers=headers)


def create_app(settings: Settings) -> FastAPI:
    api = FastAPI(title="ClauseGuard AI")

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

    api.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["GET"])

    @api.get("/api/v1/health")
    async def health() -> Health:
        return Health()

    return api


app = create_app(Settings())

