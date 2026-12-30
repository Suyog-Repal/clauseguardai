# Implementation plan

0. **Foundation** — Local shell, file selection, health API, settings, CORS, logging, tests and documentation. Stop for review.
1. **Ingestion** — Add bounded DOCX upload and python-docx extraction with stable source references. Test malformed, empty and oversized inputs.
2. **Policy tools** — Define typed rules and review models. Test retrieval, comparison boundaries and missing-policy behavior.
3. **Agents** — Add the backend Groq client, structured clause understanding and replacement drafting. Orchestrate both around the policy tools. Test with mocked model failures.
4. **Guardrails and report** — Validate evidence and edits, escalate uncertainty and expose the step trace. Verify end-to-end behavior with synthetic contracts.
5. **Review UI and release checks** — Connect submission, findings and human review states. Test the demo locally. Prepare Vercel and Render configuration only when approved.

Keep the first usable path small. Defer persistence, authentication and vector search. Deployment and publication require separate approval.

