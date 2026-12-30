from typing import Literal

from pydantic import BaseModel, computed_field


class ContractMetadata(BaseModel):
    filename: str
    size_bytes: int
    clause_count: int


class Revision(BaseModel):
    """One tracked change as recorded in the document. Never evidence of acceptance."""

    kind: Literal["insertion", "deletion", "move_to", "move_from",
                  "paragraph_inserted", "paragraph_joined"]
    text: str
    source: str
    revision_id: str | None = None
    author: str | None = None
    date: str | None = None


class Clause(BaseModel):
    id: str
    kind: Literal["heading", "numbered", "unclassified", "table"]
    level: int
    text: str
    sources: list[str]
    parent_id: str | None = None
    section: list[str] = []  # ancestor labels, outermost first
    revisions: list[Revision] = []

    # Derived from revisions so later steps cannot clear the flag independently.
    @computed_field
    @property
    def text_status(self) -> Literal["original", "proposed_final"]:
        return "proposed_final" if self.revisions else "original"

    @computed_field
    @property
    def requires_human_review(self) -> bool:
        return bool(self.revisions)


class RemovedText(BaseModel):
    """A paragraph with no wording left once its tracked changes are applied."""

    source: str
    parent_id: str | None = None
    section: list[str] = []
    revisions: list[Revision]


class ExtractionWarning(BaseModel):
    code: str
    message: str
    clause_id: str | None = None


class ParseResult(BaseModel):
    metadata: ContractMetadata
    clauses: list[Clause]
    removed: list[RemovedText] = []
    warnings: list[ExtractionWarning]

    @computed_field
    @property
    def requires_human_review(self) -> bool:
        return bool(self.removed) or any(c.requires_human_review for c in self.clauses)


class ParseError(Exception):
    def __init__(self, code: str, status: int = 422):
        self.code = code
        self.status = status
        super().__init__(code)
