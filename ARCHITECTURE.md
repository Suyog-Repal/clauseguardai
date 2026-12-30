# Architecture

## Running today

React → centralized API client → FastAPI → in-memory package checks → python-docx extraction → typed preview.

main.tsx loads one of two separate bundles: the public page (components/Landing.tsx) at `/`, or the app (App.tsx) at `/app`. Vercel serves index.html for `/app` paths only, so other unknown addresses stay 404. frontend/vercel.json also sets a content security policy that allows scripts only from the site itself. Crash.tsx replaces a blank page if rendering fails or an old tab asks for files that a new deployment removed. Opening the public page sends one health request, which wakes a sleeping API.

The browser checks health at startup and on manual retry after failure. The picker retains the selected File until explicit submission succeeds, removal or replacement. XMLHttpRequest reports upload progress separately from parsing. React renders returned strings as plain text. CORS permits GET and POST from configured origins and does not authenticate callers.

### Interface

frontend/src/App.tsx holds one in-memory session (lib/session.ts): the file, its parsed clauses, the report and the selected finding. Workspace.tsx runs the review and lays out ContractDocument.tsx and Findings.tsx. lib/redline.ts finds each quoted passage in the clause text and works out word-level changes for display. It never alters contract text or decides which edits are safe. If a passage cannot be found, the finding still appears under its clause without a highlight. Withheld wording is never shown.

### Ingestion boundaries

1. app/contracts.py caps the multipart stream at the configured limit plus 64 KiB of envelope space, sets the parser spool threshold to that cap and checks exact file size. A worker thread handles synchronous parsing. The upload is closed on completion.
2. guardrails/docx.py checks ZIP paths, entry types, encryption, duplicates, CRCs, main content type and package relationship. Limits are 512 entries, 12 MiB per part, 40 MiB expanded and 200× compression per part. Only selected XML parts are parsed. DTDs are rejected and external entities and network loading are disabled. No relationship targets are fetched.
3. services/extraction.py traverses the main body using python-docx WordprocessingML elements. Physical table cells prevent duplicate text from merged cells. P2 means body paragraph two. T1.R2.C1.P1 means the first paragraph of table one, row two, cell one. B denotes other wrapper elements. X1 is the first text box anchored in a paragraph, read once and kept apart from the surrounding sentence. IDs derive from the first source and are stable for repeated parses of unchanged structure.
4. services/structure.py identifies boundaries from Word heading styles (including styles based on them), ARTICLE lines, literal markers and list metadata. Leading quantities, dates and references such as “Section 5 shall” are not markers. Adjacent unmarked paragraphs can continue the preceding heading or numbered item. Other text remains unclassified. Ambiguity generates a warning with the first affected ID. Explicit line breaks, tabs and visible hyperlink text are retained. Each table paragraph is separately navigable. Body complexity is capped at 150,000 XML elements, 5,000 blocks and one million extracted characters.

5. Parent links follow heading levels, decimal prefixes, lettering style and list depth. `parent_id` uses the same source-derived IDs and `section` holds ancestor labels. Unmarked text belongs to the nearest heading or titled number. Relationships are inferred, so check them when boundaries are ambiguous.

### Tracked changes

services/word_text.py reads the proposed final wording: insertions and move destinations are kept, deletions and move origins are excluded. Each change is retained as a Revision on its clause. Fully removed paragraphs go to `removed` with their section. Proposed text is never described as accepted.

Review flags are computed from the revisions and cannot be set by a caller. Policy evaluation must obtain its status from guardrails/verification.py. That gate returns `human_review` when the clause, an ancestor or removed text in the same branch carries revisions, even if every policy check passes.

Coverage is limited to body paragraph text and text boxes. Automatic counters are not synthesized. Review formatting revisions and non-body material in the original. This is structural validation, without malware scanning or full OOXML schema validation.

Settings load from the backend working directory and process environment. Request logs include a route template and status. Errors use a stable error.code envelope and omit exception details. No secrets belong in the public build.

## Playbook and policy evaluation

tools/playbook.py loads versioned JSON playbooks and retrieves rules by exact ID or category. Unmatched lookups are returned explicitly. schemas/facts.py defines the claims the Clause Understanding Agent supplies: facts with typed values and units, party obligations, gaps, confidence and quoted evidence. tools/policy_engine.py turns those facts into results. It never calls a model.

`evaluate_contract(contract, facts, playbook)` is the entry point. Facts are claims, so guardrails/evidence.py checks each one first. Quotes must match the parsed clause, source references must belong to it, and a numeric quote must state the same amount and unit. A claim that fails cannot produce COMPLIANT or VIOLATION.

| Status | Meaning |
| --- | --- |
| COMPLIANT | Every condition is met by validated facts. |
| VIOLATION | At least one condition is clearly not met. |
| NEEDS_REVIEW | Facts are missing, ambiguous, conflicting, imprecise or unsupported. |
| NOT_APPLICABLE | Validated wording shows the policy is not triggered. |
| NOT_EVALUATED | No clause was matched, or the clause ID is unknown. |

Status, `severity`, `confidence`, `evidence_status` and human review are separate fields. guardrails/verification.py decides `verification`. Tracked changes, a revised parent or related removed text always require a person, even for a compliant clause. Each escalation reason names its basis: official, product or guardrail.

- PB-001 is a maximum, as the official text states. A three-month cap is compliant. Who the cap and damages exclusions protect is a product review check that never changes the status.
- PB-002 checks both the 30 days and that notice is written.
- One month may be shorter than 30 days, so it needs review. Business days and mixed units use conservative ranges.
- PB-005 is a violation only when one party's obligation is stated and the other's is expressly denied. Silence needs review.
- Clear PB-002 and PB-003 violations are not escalated by default, so they can proceed to suggested wording. This is a product setting.

Quotes prove that wording exists, not that it was classified correctly. Semantic accuracy depends on the agent. Its self-reported `extraction_confidence` is almost always near 1, so it can lower trust but never raise it. Conditions split across clauses are assessed per clause and usually need review.

## Review workflow

services/review.py runs explicit steps in order. Each is recorded in the trace as it ran, with timings, counts and model calls, but no contract wording.

| Step | Owner | What happens |
| --- | --- | --- |
| parse | services | Parse the original DOCX again. |
| understand | agents/understanding.py | Read clauses in batches and return typed claims with quotations. |
| retrieve | tools | Match categories to playbook rules. |
| validate_evidence | guardrails | Check every quotation, source and stated amount. |
| evaluate | tools | Decide policy status. No model is involved. |
| assess_confidence | guardrails/confidence.py | Rate each finding High, Medium or Low, with reasons. |
| redline | agents/redlining.py | Draft edits for violations, uncertain findings and flagged review points. |
| validate_recommendations | guardrails, understanding agent, policy engine | Check each edit, then evaluate the redrafted clause again. Unless only an amount changed, it is read afresh first. |
| human_review | guardrails | Apply escalation, injection and coverage checks. |
| assemble | services | Build the report. |

**Understanding agent.** It sees the attributes to look for, not the policy limits or preferred answers. Requests include the opening text, parent sections and clauses referred to by number. Each value type has its own shape, so strict output cannot omit a value. Periods found by deterministic code are supplied as hints. Clauses that are missing or have malformed claims are read once more. A shortened quote is expanded to the full original passage only if all its fragments appear in order.

**Redlining agent.** An edit names an exact passage and its replacement, so the rest of the clause is untouched by construction. An edit is withheld if the passage is not found exactly once, overlaps another edit, changes nothing, uses a number found in neither clause nor policy, or still fails the policy. Placeholders, unfamiliar names and remaining review points leave it unverified. The engine's status decides whether an edit is a replacement or conditional.

**Confidence.** Confidence says how well the evidence supports a result. It is not a probability, a risk level or an approval.

| Level | Typical reasons |
| --- | --- |
| High | Quotations match, and code can corroborate the reading. |
| Medium | Tracked changes, an exception outside the quotation, an opposite result in another clause, unread clauses, or a reading that rests only on AI interpretation. |
| Low | Missing, ambiguous or conflicting facts, invalid evidence, the wrong party, or instruction-like text. |

Low confidence always goes to a person. Medium confidence does too when the result is reassuring (compliant or not applicable).

**Redline checks.** guardrails/redline_checks.py also looks for reversed, dropped or added duties, clauses that contradict themselves, undefined party names and placeholders. For indemnities it compares protections, kinds of loss and triggers between the parties. guardrails/parties.py reads party names from the opening definitions. If they are unclear, party checks do not guess.

| Disposition | Meaning |
| --- | --- |
| verified_suggestion | A replacement for a high-confidence violation that passed every check. |
| review_required | Usable wording with open points. |
| withheld | Unsafe, or could not be verified. `withheld_reason` says why and no wording is returned. |
| clarification | A question. No wording was drafted. |

No disposition means accepted.

**Escalation and approval.** `escalation_required` follows the finding. `approval_status` is always pending, including for clear violations that are not escalated.

**Untrusted content.** Contract text is sent as JSON data, separate from instructions. Agents have no tools. Text that addresses a reviewer or AI, and hidden or tiny text, escalates every finding in the document. Such clauses are read alone and never used as context for others. Detection also sees through invisible characters. It is pattern-based, so the engine and evidence checks remain the main defence. Clauses that mention a policy topic but were not classified under it are listed as warnings.

**Provider limits.** agents/groq.py uses strict JSON schemas where supported and validates everything with Pydantic. Retries, waits and concurrency are bounded, and one deadline covers the review. The client watches the token window and pauses before a request that would be refused. Provider error text is never passed on, because it can quote the input.

Short titles need no model call. When an edit changes only an amount, code recalculates the result (guardrails/numeric_edit.py) instead of asking the model again. That confirms the new amount but relies on the first reading of what the amount means. If a numeric term is missing although the clause states an unreported period, the clause is read once more. Invalid output is retried with a small variation, then the batch is split once.

**Usage limits.** guardrails/rate_limit.py limits reviews per client and per day for the whole service, and parses per minute. review_api.py caps concurrent reviews. Limits are checked before any model call. A provider wait of more than 90 seconds counts as `quota_exhausted`, and new reviews are refused until it ends. Counters live in memory, so they reset on restart and are not shared between processes. X-Forwarded-For is used only when `TRUSTED_PROXY_HOPS` is set.

**Failure.** Unread clauses, missing drafts and unchecked edits make the report incomplete. Coverage says "no clause found" only if every clause was read, and "unknown" otherwise. If nothing could be read, the review returns an error.

**Transport.** The review streams progress and heartbeats over one request, so no job store is needed. Disconnecting cancels outstanding model calls. A lost connection means starting again.

## Decisions and export

A recommendation is what the AI proposed. A decision is what a person chose. They are separate records: the report is never changed by a decision, and its `approval_status` stays pending. Decisions, notes, undo history and unsaved wording live in the browser session (lib/decisions.ts).

exports_api.py is stateless. It receives the original DOCX, the report and the decisions, and works in this order:

1. Parse the DOCX again and refuse a report whose metadata or clause IDs do not match it.
2. services/decisions.py repeats the interface's rules. Withheld wording, questions and blanks cannot be accepted. Only `accept` and `edit` count as approval.
3. services/revise.py places each approved change, or withholds it with a reason.
4. services/report.py builds one list of blocks. services/render.py draws it as PDF or DOCX, so both say the same. Text is escaped and never read as markup.

**Placing a change.** The original wording must be found exactly once, inside one paragraph. Only the words that differ are replaced, inside their existing runs, so new words take the formatting of the words they replace. Spacing and quote styles of unchanged words are kept. Every other part of the package is copied byte for byte. The finished file is then read back, and is released only if every paragraph and tracked change is exactly as expected.

**Trust.** The report comes back from the browser and is not signed, so a caller could alter findings in their own export. The server guarantees which changes reach the revised contract, not that a report is authentic. That needs stored reviews and sign-in.

PDF fonts are bundled in app/fonts under the SIL Open Font License. Characters they lack are shown as ¿, with a note on the first page. The Word report keeps the exact text.

Treat contract text and model outputs as untrusted data. Document instructions must never control tool calls or override policy. Restrict tools to service-selected operations and keep secrets out of prompts. A failed step must remain visible as incomplete coverage. Keep sensitive evidence inside the review response and exclude it from operational logs and trace metadata.

