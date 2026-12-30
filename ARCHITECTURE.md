# Architecture

## Running today

React → centralized API client → FastAPI → in-memory package checks → python-docx extraction → typed preview.

The browser checks health at startup and on manual retry after failure. The picker retains the selected File until explicit submission succeeds, removal or replacement. XMLHttpRequest reports upload progress separately from parsing. React renders returned strings as plain text. CORS permits GET and POST from configured origins and does not authenticate callers.

### Ingestion boundaries

1. app/contracts.py caps the multipart stream at the configured limit plus 64 KiB of envelope space, sets the parser spool threshold to that cap and checks exact file size. A worker thread handles synchronous parsing. The upload is closed on completion.
2. guardrails/docx.py checks ZIP paths, entry types, encryption, duplicates, CRCs, main content type and package relationship. Limits are 512 entries, 12 MiB per part, 40 MiB expanded and 200× compression per part. Only selected XML parts are parsed. DTDs are rejected and external entities and network loading are disabled. No relationship targets are fetched.
3. services/extraction.py traverses the main body using python-docx WordprocessingML elements. Physical table cells prevent duplicate text from merged cells. P2 means body paragraph two. T1.R2.C1.P1 means the first paragraph of table one, row two, cell one. B denotes other wrapper elements. X1 is the first text box anchored in a paragraph, read once and kept apart from the surrounding sentence. IDs derive from the first source and are stable for repeated parses of unchanged structure.
4. services/structure.py identifies boundaries from Word heading styles (including styles based on them), ARTICLE lines, literal markers and list metadata. Leading quantities, dates and references such as “Section 5 shall” are not markers. Adjacent unmarked paragraphs can continue the preceding heading or numbered item. Other text remains unclassified. Ambiguity generates a warning with the first affected ID. Explicit line breaks, tabs and visible hyperlink text are retained. Each table paragraph is separately navigable. Body complexity is capped at 150,000 XML elements, 5,000 blocks and one million extracted characters.

5. Parent links follow heading levels, decimal prefixes, lettering style and list depth. `parent_id` uses the same source-derived IDs and `section` holds ancestor labels. Unmarked text belongs to the nearest heading or titled number. Relationships are inferred, so check them when boundaries are ambiguous.

### Tracked changes

services/word_text.py reads the proposed final wording: insertions and move destinations are kept, deletions and move origins are excluded. Each change is retained as a Revision on its clause. Fully removed paragraphs go to `removed` with their section. Proposed text is never described as accepted.

Review flags are computed from the revisions and cannot be set by a caller. Policy evaluation must obtain its status from guardrails/verification.py. That gate returns `human_review` when the clause, an ancestor or removed text in the same branch carries revisions, even if every policy check passes. Nothing calls it until Phase 2.

Coverage is limited to body paragraph text and text boxes. Automatic counters are not synthesized. Review formatting revisions and non-body material in the original. This is structural validation, without malware scanning or full OOXML schema validation.

Settings load from the backend working directory and process environment. Request logs include a route template and status. Errors use a stable error.code envelope and omit exception details. No secrets belong in the public build.

## Playbook and policy evaluation

tools/playbook.py loads versioned JSON playbooks and retrieves rules by exact ID or category. Unmatched lookups are returned explicitly. schemas/facts.py defines what the Clause Understanding step must supply: facts with typed values and units, party obligations, gaps, confidence and quoted evidence. tools/policy_engine.py turns those facts into results. It never calls a model.

`evaluate_contract(contract, facts, playbook)` is the entry point for Phase 3. Facts are claims, so guardrails/evidence.py checks each one first. Quotes must match the parsed clause, source references must belong to it, and a numeric quote must state the same amount and unit. A claim that fails cannot produce COMPLIANT or VIOLATION.

| Status | Meaning |
| --- | --- |
| COMPLIANT | Every condition is met by validated facts. |
| VIOLATION | At least one condition is clearly not met. |
| NEEDS_REVIEW | Facts are missing, ambiguous, conflicting, imprecise or unsupported. |
| NOT_APPLICABLE | Validated wording shows the policy is not triggered. |
| NOT_EVALUATED | No clause was matched, or the clause ID is unknown. |

Status, `severity`, `extraction_confidence`, `evidence_status` and human review are separate fields. guardrails/verification.py decides `verification`. Tracked changes, a revised parent or related removed text always require a person, even for a compliant clause. Each escalation reason names its basis: official, product or guardrail.

- PB-001 is a maximum, as the official text states. A three-month cap is compliant. Who the cap and damages exclusions protect is a product review check that never changes the status.
- PB-002 checks both the 30 days and that notice is written.
- One month may be shorter than 30 days, so it needs review. Business days and mixed units use conservative ranges.
- PB-005 is a violation only when one party's obligation is stated and the other's is expressly denied. Silence needs review.
- Clear PB-002 and PB-003 violations are not escalated by default, so they can proceed to suggested wording. This is a product setting.

Quotes prove that wording exists, not that it was classified correctly. Semantic accuracy depends on the Phase 3 agent and its confidence. Conditions split across clauses are assessed per clause and usually need review.

## Review workflow (steps 1, 3 and 4 implemented)

A Python service will call explicit typed steps in order. Pydantic models in app/schemas will validate each boundary. Each step should be testable with fixtures and injected model responses.

| Step | Owner | Input and output |
| --- | --- | --- |
| 1. Ingest | services | Validate DOCX package and size limits before python-docx extraction. Assign source IDs and retain original text and locations. |
| 2. Understand | agents | Send delimited clause data to Groq and parse category, terms and ambiguities. |
| 3. Retrieve | tools | Map category to versioned playbook rules with IDs. Return an explicit missing-rule result. |
| 4. Evaluate | tools | Compare normalized facts against rule thresholds. Return a status with reasons. |
| 5. Redline | agents | Use source text, policy and evaluation to propose specific replacement wording and rationale for deviations. |
| 6. Validate | guardrails | Check source quotations, rule references, replacement completeness and consistency with deterministic constraints. |
| 7. Escalate | guardrails | Require human review for missing evidence, unclear terms, conflicting rules, invalid outputs or low confidence. Suppress unverified replacements. |
| 8. Report | services | Assemble findings, source links, suggested edits, escalation reasons and a per-step trace. |

Treat contract text and model outputs as untrusted data. Document instructions must never control tool calls or override policy. Restrict tools to service-selected operations and keep secrets out of prompts. A failed step must remain visible as incomplete coverage. Keep sensitive evidence inside the review response and exclude it from operational logs and trace metadata.

