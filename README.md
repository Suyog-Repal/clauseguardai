# ClauseGuard AI

Zycus Product Intern, AI PM Track B — Contract Redlining.

The goal is to compare vendor terms with a company playbook, propose precise replacements and route uncertain findings to a human reviewer.

## Phase 0

The React shell checks FastAPI availability and lets you select one nonempty .docx by filename or drag and drop. Selection is local and temporary. The UI does not read document contents, submit files or run reviews. Overview and Playbook show empty states. No Groq key is needed.

## Local setup

Use two PowerShell terminals at the repository root. Tested with Python 3.15 and Node 26. Copy the example files once if you want local overrides.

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

Open http://localhost:5173 and look for “API connected”. The build runs strict type checking first. Run `npm.cmd run typecheck` separately for quicker checks. VITE_API_BASE_URL is the public API origin without /api/v1. Restart Vite after environment changes. Keep GROQ_API_KEY and GROQ_MODEL exclusively in backend/.env.

## Structure

- frontend/src contains the React shell, Tailwind styles, local shadcn/ui components, file selection rules and API client.
- backend/app contains FastAPI, typed settings and package boundaries for the planned workflow. Tests live in backend/tests.
- [Architecture](ARCHITECTURE.md) describes trust boundaries and planned data flow.
- [Roadmap](IMPLEMENTATION_PLAN.md) and [debugging log](DEBUGGING.md) track delivery and verification.

No persistence, authentication or deployment is configured. Use only as a local development scaffold.

