"""Facts the Clause Understanding step will supply. They are claims, not findings."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.schemas.contract import Clause, Revision
from app.schemas.playbook import Slug, Unit

Party = Literal["organization", "counterparty", "each_party", "third_party", "unknown"]


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NumberValue(Claim):
    kind: Literal["number"] = "number"
    amount: float | None = Field(default=None, ge=0, strict=True, allow_inf_nan=False)
    unit: Unit
    unlimited: StrictBool = False  # for example, expressly uncapped liability

    @model_validator(mode="after")
    def one_form(self) -> "NumberValue":
        if (self.amount is None) != self.unlimited:
            raise ValueError("Give an amount or mark the value unlimited")
        return self


class BooleanValue(Claim):
    kind: Literal["boolean"] = "boolean"
    value: StrictBool


class SemanticValue(Claim):
    kind: Literal["semantic"] = "semantic"
    value: Slug


class Evidence(Claim):
    clause_id: str
    sources: list[str] = Field(min_length=1)
    quote: str = Field(min_length=1, max_length=5000)


class Grounded(Claim):
    evidence: list[Evidence] = []
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    ambiguous: bool = False
    note: str = Field(default="", max_length=1000)


class Fact(Grounded):
    attribute: Slug
    value: Annotated[NumberValue | BooleanValue | SemanticValue, Field(discriminator="kind")]
    party: Party | None = None  # whose right, duty or limit this describes


class Obligation(Grounded):
    obligation: Slug
    obligor: Party
    beneficiary: Party
    status: Literal["affirmed", "denied"]


class InformationGap(Claim):
    attribute: Slug
    reason: Literal["missing", "ambiguous"]
    note: str = Field(default="", max_length=1000)


class ClauseFacts(Claim):
    clause_id: str
    section: list[str] = []
    categories: list[Slug] = []
    facts: list[Fact] = []
    obligations: list[Obligation] = []
    gaps: list[InformationGap] = []
    text_status: Literal["original", "proposed_final"] = "original"
    revisions: list[Revision] = []

    @classmethod
    def for_clause(cls, clause: Clause, **claims: object) -> "ClauseFacts":
        """Copy context from the parsed clause so a model never has to restate it."""
        return cls.model_validate({
            **claims, "clause_id": clause.id, "section": clause.section,
            "text_status": clause.text_status, "revisions": clause.revisions,
        })


class ContractFacts(Claim):
    clauses: list[ClauseFacts]

    @model_validator(mode="after")
    def one_entry_per_clause(self) -> "ContractFacts":
        if len({c.clause_id for c in self.clauses}) != len(self.clauses):
            raise ValueError("Give each clause one entry")
        return self
