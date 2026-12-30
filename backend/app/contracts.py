from collections.abc import AsyncIterator

from fastapi import Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.schemas.contract import ParseError, ParseResult
from app.services.extraction import extract

multipart_schema = {"requestBody": {"required": True, "content": {
    "multipart/form-data": {"schema": {
        "type": "object", "required": ["file"],
        "properties": {"file": {"type": "string", "format": "binary"}},
    }}
}}}


async def parse_upload(request: Request, limit: int) -> ParseResult:
    if request.headers.get("content-type", "").split(";")[0].lower() != "multipart/form-data":
        raise ParseError("multipart_required", 415)
    budget = limit + 65536  # allow a bounded multipart envelope

    async def bounded() -> AsyncIterator[bytes]:
        received = 0
        async for chunk in request.stream():
            received += len(chunk)
            if received > budget:
                raise ParseError("file_too_large", 413)
            yield chunk

    parser = MultiPartParser(request.headers, bounded(), max_files=1, max_fields=0)
    parser.spool_max_size = budget
    try:
        form = await parser.parse()
    except (MultiPartException, ValueError, KeyError) as exc:
        raise ParseError("invalid_multipart", 400) from exc
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile) or not upload.filename:
            raise ParseError("file_required", 400)
        name = upload.filename.replace("\\", "/").split("/")[-1]
        if not name.lower().endswith(".docx") or upload.content_type not in {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/octet-stream", None,
        }:
            raise ParseError("unsupported_file", 415)
        if not upload.size:
            raise ParseError("empty_document")
        if upload.size > limit:
            raise ParseError("file_too_large", 413)
        return await run_in_threadpool(extract, await upload.read(), name)
    finally:
        await form.close()

