# Architecture

## Running today

React → centralized fetch client → GET /api/v1/health → typed FastAPI response.

The browser checks health at startup and on manual retry after failure. The file picker uses metadata for UX only. It keeps a File reference in component state until replacement, removal or page teardown. The API accepts no document uploads. CORS permits configured browser origins and does not authenticate callers.

Settings load from the backend working directory and process environment. Request logs include a route template and status. Errors use a stable error.code envelope and omit exception details. No secrets belong in the public build.

## Planned review workflow

A Python service will call explicit typed steps in order. Pydantic models in app/schemas will validate each boundary. Each step should be testable with fixtures and injected model responses.

| Step | Owner | Input and output |
| --- | --- | --- |
| 1. Ingest | services | Validate DOCX package and size limits before python-docx extraction. Assign source IDs and retain original text and locations. |
| 2. Understand | agents | Send delimited clause data to Groq and parse category, terms and ambiguities. |
| 3. Retrieve | tools | Map category to versioned playbook rules with IDs. Return an explicit missing-rule result. |
| 4. Evaluate | tools | Compare normalized facts against rule thresholds. Return pass, deviation or unknown with reasons. |
| 5. Redline | agents | Use source text, policy and evaluation to propose specific replacement wording and rationale for deviations. |
| 6. Validate | guardrails | Check source quotations, rule references, replacement completeness and consistency with deterministic constraints. |
| 7. Escalate | guardrails | Require human review for missing evidence, unclear terms, conflicting rules, invalid outputs or low confidence. Suppress unverified replacements. |
| 8. Report | services | Assemble findings, source links, suggested edits, escalation reasons and a per-step trace. |

Treat contract text and model outputs as untrusted data. Document instructions must never control tool calls or override policy. Restrict tools to service-selected operations and keep secrets out of prompts. A failed step must remain visible as incomplete coverage. Keep sensitive evidence inside the review response and exclude it from operational logs and trace metadata.

