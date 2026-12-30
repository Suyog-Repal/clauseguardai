from typing import Literal

from pydantic import BaseModel


class ContractMetadata(BaseModel):
    filename: str
    size_bytes: int
    clause_count: int


class Clause(BaseModel):
    id: str
    kind: Literal["heading", "numbered", "unclassified", "table"]
    level: int
    text: str
    sources: list[str]


class ExtractionWarning(BaseModel):
    code: str
    message: str
    clause_id: str | None = None


class ParseResult(BaseModel):
    metadata: ContractMetadata
    clauses: list[Clause]
    warnings: list[ExtractionWarning]


class ParseError(Exception):
    def __init__(self, code: str, status: int = 422):
        self.code = code
        self.status = status
        super().__init__(code)

