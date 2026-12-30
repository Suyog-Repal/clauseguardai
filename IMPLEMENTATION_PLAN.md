# Implementation plan

0. **Foundation (complete)** — Local shell, file selection, health API, settings, CORS, logging, tests and documentation.
1. **Ingestion (complete, pending review)** — Bounded multipart upload, DOCX package checks, ordered extraction, stable source IDs and warning-aware preview. Includes backend fixtures and live browser verification. Stop here for review.
   - **1.1 Reliability (complete, pending review)** — Proposed-final text for tracked changes with mandatory review, safer clause boundaries, parent links, current Groq model and blank-key handling.
2. **Policy tools (complete, pending review)** — Versioned playbook, retrieval tool, fact schemas, evidence checks, policy engine with the verification gate, playbook API and read-only Playbook page.
3. **Agents and orchestration (complete, pending review)** — Groq client, Clause Understanding and Redlining agents, evidence and recommendation checks, review API with streamed progress, basic results in the UI. Verified live.
4. **Confidence, verification and guardrails (complete, pending review)** — Evidence-based confidence, review dispositions, stronger redline and injection checks, fewer model calls, usage limits and matching results in the UI. Verified live.
5. **Interface and redlining workspace (complete, pending review)** — New visual design, in-place redlines, finding filters, clause navigation, expandable reasoning, and redesigned loading, error and incomplete states.
6. **Human approval and export (complete, pending review)** — Accept, edit, reject and defer with notes and undo, a decision summary, PDF and Word reports, and a revised DOCX with approved changes only.
7. **Later phases** — Authentication, saved review history and the public landing page.

Later: measure agent accuracy on more contracts, split long clauses, and try one repair for withheld edits.

Keep the first usable path small. Defer persistence, authentication and vector search. Deployment and publication require separate approval.

