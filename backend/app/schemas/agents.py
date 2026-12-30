"""Compact shapes requested from the model. Everything here is untrusted output."""
from typing import Literal

from pydantic import BaseModel

from app.schemas.facts import Party
from app.schemas.playbook import Unit


class FactReading(BaseModel):
    """Separate shapes per value type, so the schema rules out a claim with no value."""

    # The quote comes first so the value is read from it.
    quote_clause_id: str
    quote: str
    party: Party | None
    confidence: float
    ambiguous: bool
    note: str


class NumberReading(FactReading):
    number_attribute: str
    number: float  # ignored when unlimited
    unit: Unit
    unlimited: bool


class AnswerReading(FactReading):
    yes_no_attribute: str
    answer: bool


class ChoiceReading(FactReading):
    choice_attribute: str
    choice: str


class ObligationReading(BaseModel):
    obligation: str
    quote_clause_id: str
    quote: str
    obligor: Party
    beneficiary: Party
    status: Literal["affirmed", "denied"]
    confidence: float
    ambiguous: bool


class GapReading(BaseModel):
    attribute: str
    reason: Literal["missing", "ambiguous"]
    note: str


class ClauseReading(BaseModel):
    clause_id: str
    categories: list[str]
    numbers: list[NumberReading]
    yes_no: list[AnswerReading]
    choices: list[ChoiceReading]
    obligations: list[ObligationReading]
    gaps: list[GapReading]


class UnderstandingOutput(BaseModel):
    clauses: list[ClauseReading]


class Draft(BaseModel):
    finding_id: str
    original_text: str | None
    replacement_text: str | None
    explanation: str
    business_rationale: str
    assumptions: list[str]
    unresolved_issues: list[str]


class RedliningOutput(BaseModel):
    recommendations: list[Draft]
