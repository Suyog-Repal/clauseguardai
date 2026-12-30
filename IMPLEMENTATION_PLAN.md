# Implementation plan

0. **Foundation (complete)** — Local shell, file selection, health API, settings, CORS, logging, tests and documentation.
1. **Ingestion (complete, pending review)** — Bounded multipart upload, DOCX package checks, ordered extraction, stable source IDs and warning-aware preview. Includes backend fixtures and live browser verification. Stop here for review.
   - **1.1 Reliability (complete, pending review)** — Proposed-final text for tracked changes with mandatory review, safer clause boundaries, parent links, current Groq model and blank-key handling.
2. **Policy tools** — Define typed rules and review models. Take each clause's final status from guardrails/verification.py. Test retrieval, comparison boundaries and missing-policy behavior.
3. **Agents** — Add the backend Groq client, structured clause understanding and replacement drafting. Orchestrate both around the policy tools. Test with mocked model failures.
4. **Guardrails and report** — Validate evidence and edits, escalate uncertainty and expose the step trace. Verify end-to-end behavior with synthetic contracts.
5. **Review UI and release checks** — Connect submission, findings and human review states. Test the demo locally. Prepare Vercel and Render configuration only when approved.

Keep the first usable path small. Defer persistence, authentication and vector search. Deployment and publication require separate approval.

