"""Reviewer decisions and exports. Kept apart from the AI's recommendations."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.review import ReviewReport

Format = Literal["report_pdf", "report_docx", "revised_docx"]


class Entry(BaseModel):
    """What the reviewer recorded for one finding. No action means still pending."""

    model_config = ConfigDict(extra="forbid")
    finding_id: Annotated[str, Field(max_length=300)]
    action: Literal["accept", "edit", "reject", "defer"] | None = None
    text: Annotated[str, Field(max_length=20_000)] | None = None  # the reviewer's own wording
    note: Annotated[str, Field(max_length=4000)] = ""
    decided_at: datetime | None = None


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Format
    report: ReviewReport
    entries: Annotated[list[Entry], Field(max_length=5000)] = []
    reviewer: Annotated[str, Field(max_length=120)] = ""  # self-entered, not verified


class Withheld(BaseModel):
    finding_id: str
    title: str
    reason: str


class ExportResult(BaseModel):
    filename: str
    media_type: str
    content: str | None  # base64; None when no change could be applied
    applied: list[str] = []
    withheld: list[Withheld] = []


class ExportError(Exception):
    def __init__(self, code: str, status: int = 422):
        self.code = code
        self.status = status
        super().__init__(code)
