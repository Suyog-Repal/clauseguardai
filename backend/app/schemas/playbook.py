from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Text = Annotated[str, Field(min_length=1, max_length=2000)]
PartyRole = Literal["owner", "liable"]  # lets code check which party the wording names
Severity = Literal["low", "medium", "high", "critical"]
Unit = Literal["days", "business_days", "weeks", "months", "years",
               "months_of_fees", "years_of_fees", "percent", "currency", "other"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NumericCondition(Strict):
    type: Literal["numeric"]
    id: Slug
    fact: Slug
    label: Text
    hint: str = Field(default="", max_length=500)  # reading guidance, not policy
    operator: Literal["lte", "gte"]
    value: float = Field(ge=0, allow_inf_nan=False)
    unit: Unit


class BooleanCondition(Strict):
    type: Literal["boolean"]
    id: Slug
    fact: Slug
    label: Text
    hint: str = Field(default="", max_length=500)  # reading guidance, not policy
    expected: bool
    # Words that confirm each answer when they appear in the quotation.
    true_terms: list[Text] = []
    false_terms: list[Text] = []


class SemanticCondition(Strict):
    """Classified values that settle a policy. Anything unlisted needs review."""

    type: Literal["semantic"]
    id: Slug
    fact: Slug
    label: Text
    hint: str = Field(default="", max_length=500)  # reading guidance, not policy
    accepted: list[Slug] = Field(min_length=1)
    rejected: list[Slug]
    party_role: PartyRole | None = None

    @model_validator(mode="after")
    def disjoint(self) -> "SemanticCondition":
        if set(self.accepted) & set(self.rejected):
            raise ValueError("A value cannot be both accepted and rejected")
        return self


class MutualObligationCondition(Strict):
    type: Literal["mutual_obligation"]
    id: Slug
    obligation: Slug
    label: Text


Condition = Annotated[
    NumericCondition | BooleanCondition | SemanticCondition | MutualObligationCondition,
    Field(discriminator="type"),
]


class OfficialPolicy(Strict):
    """Wording and escalation set by the organization."""

    description: Text
    rationale: Text
    escalation_required: bool = False


class ReviewCheck(Strict):
    """Product-defined prompt for human attention. It never changes compliance."""

    id: Slug
    fact: Slug
    label: Text
    hint: str = Field(default="", max_length=500)  # reading guidance, not policy
    clear_values: list[Slug]
    flag_values: list[Slug]
    party_role: PartyRole | None = None
    message: Text


class ProductDefaults(Strict):
    """Adjustable ClauseGuard settings, not organizational policy."""

    severity: Severity
    escalate_violations: bool
    min_extraction_confidence: float = Field(ge=0, le=1)
    guidance: Text
    review_checks: list[ReviewCheck] = []
    cues: list[Text] = []  # phrases that suggest a clause may be relevant


class Rule(Strict):
    id: str = Field(pattern=r"^[A-Z]{2,10}-\d{3,6}$")
    title: Text
    category: Slug
    evaluation_type: Literal["numeric", "boolean", "semantic", "compound"]
    official: OfficialPolicy
    applies_when: BooleanCondition | None = None
    conditions: list[Condition] = Field(min_length=1)
    product_defaults: ProductDefaults

    @model_validator(mode="after")
    def consistent(self) -> "Rule":
        ids = [c.id for c in self.conditions]
        if len(set(ids)) != len(ids):
            raise ValueError("Condition IDs must be unique within a rule")
        kind = self.conditions[0].type
        expected = "compound" if len(ids) > 1 else "semantic" if kind == "mutual_obligation" else kind
        if self.evaluation_type != expected:
            raise ValueError(f"evaluation_type must be {expected}")
        return self


class Playbook(Strict):
    schema_version: Literal[1]
    id: Slug
    name: Text
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    organization: Text
    description: Text
    rules: list[Rule] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_rules(self) -> "Playbook":
        if len({r.id for r in self.rules}) != len(self.rules):
            raise ValueError("Rule IDs must be unique")
        return self


class PlaybookSummary(BaseModel):
    id: str
    name: str
    version: str
    organization: str
    description: str
    rule_count: int
    categories: list[str]


class RetrievalResult(BaseModel):
    """Unmatched lookups are explicit so callers cannot mistake them for a pass."""

    rules: list[Rule]
    unmatched_rule_ids: list[str] = []
    unmatched_categories: list[str] = []
