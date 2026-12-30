# ClauseGuard AI

Zycus Product Intern, AI PM Track B — Contract Redlining.

The goal is to compare vendor terms with a company playbook, propose precise replacements and route uncertain findings to a human reviewer.

## Playbook and policy engine

The Playbook page shows the organization's policies from the API, with search, category filters and rule details. It is read-only.

- `GET /api/v1/playbooks` lists playbooks with ID, version, rule count and categories.
- `GET /api/v1/playbooks/{playbook_id}` returns every rule. An unknown ID returns 404 with `playbook_not_found`.

Playbooks are JSON files in backend/app/playbooks. Set `PLAYBOOK_DIR` to use another folder. Files are validated at startup, and an invalid playbook stops the API. Within each rule, `official` holds the organization's policy and `product_defaults` holds ClauseGuard's own severity, escalation and review settings. When changing a threshold, update its official description and the playbook version too.

The policy engine is internal and has no endpoint. It needs structured facts that the AI step will supply in Phase 3, so uploading a contract does not evaluate it yet.

## Phase 1

Choose or drop one DOCX in New Review. Selection stays local until you click **Upload and parse**. The preview shows the document name, size, clause count, warnings, outline and source references. Select any clause to highlight it. Replace document opens the file picker. Start over clears the current preview. Overview remains empty. No Groq key is needed.

### Tracked changes

Unresolved Word revisions are read as the **proposed final text**: insertions are included and deletions excluded. This is not acceptance. Affected clauses have `text_status: "proposed_final"`, `requires_human_review: true` and a `revisions` list with the kind, text, author and date recorded in the document. Paragraphs that a revision removes entirely are listed under `removed`. The preview marks each affected clause and shows the changes. Tracked formatting changes only produce a general warning.

### Parsing API

Send one multipart field named `file` to `POST /api/v1/contracts/parse`. For example, from a terminal with the API running, use a synthetic document.

```powershell
curl.exe -F "file=@agreement.docx" http://127.0.0.1:8000/api/v1/contracts/parse
```

The JSON response contains metadata, clauses, removed paragraphs and warnings. Each clause has an ID, kind, level, text, ordered source references, a parent clause ID and its section path. The count includes headings, unclassified blocks and table cell paragraphs. IDs are local to one document. Responses are marked no-store. The application processes files in memory and logs route templates and statuses only. No model is called.

Set `MAX_UPLOAD_MB` in backend/.env (default 10, range 1–50, units of 1,048,576 bytes). Restart the backend after changes. Independent expansion and complexity limits still apply. Errors return error.code with 400 for malformed forms, 413 for upload size, 415 for unsupported media and 422 for invalid, unsafe, empty or overly complex documents.

Check the preview against the original. Automatic list labels, visual table layout, images, notes and page furniture are outside the extraction scope. This is a text preview, with no legal or AI findings.

## Local setup

Use two PowerShell terminals at the repository root. Requires Python 3.12 or later. Tested with Python 3.15 and Node 26. Copy the example files once if you want local overrides.

### API

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --no-access-log
```

GET http://127.0.0.1:8000/api/v1/health returns `{"status":"ok"}`. This checks API liveness only. CORS_ORIGINS is a JSON list of exact frontend origins. Use --no-access-log to keep raw URLs out of request logs.

### UI

```powershell
cd frontend
npm.cmd ci
Copy-Item .env.example .env.local
npm.cmd run lint
npm.cmd run build
npm.cmd run dev
```

Open http://localhost:5173 and look for “API connected”. The build runs strict type checking first. Run `npm.cmd run typecheck` separately for quicker checks. VITE_API_BASE_URL is the public API origin without /api/v1. Restart Vite after environment changes. Keep GROQ_API_KEY and GROQ_MODEL exclusively in backend/.env. GROQ_MODEL defaults to `openai/gpt-oss-120b`. A blank GROQ_API_KEY is treated as missing. Groq is not called yet.

## Structure

- frontend/src contains the React shell, Tailwind styles, local shadcn/ui components, file selection rules and API client.
- backend/app contains FastAPI, typed settings, upload handling, DOCX checks, deterministic extraction, playbooks and the policy engine. Tests live in backend/tests.
- [Architecture](ARCHITECTURE.md) describes trust boundaries and planned data flow.
- [Roadmap](IMPLEMENTATION_PLAN.md) and [debugging log](DEBUGGING.md) track delivery and verification.

No persistence, authentication or deployment is configured. Use locally with synthetic or approved documents.

