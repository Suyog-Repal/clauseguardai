# ClauseGuard AI

Zycus Product Intern, AI PM Track B — Contract Redlining. By Suyog Repal.

ClauseGuard compares a vendor contract with a company playbook, proposes precise replacement wording and sends uncertain findings to a person. Two AI agents read and draft. Fixed code checks the evidence and decides compliance. A reviewer accepts, edits, rejects or defers each change, then exports a report and a revised contract.

- **Product:** https://clauseguardai-liart.vercel.app (the app is at `/app`)
- **API:** https://clauseguardai-nuiv.onrender.com/api/v1/health
- **Slides:** [ClauseGuard_AI_Presentation.pptx](ClauseGuard_AI_Presentation.pptx)

**Try it in two minutes:** open the app, upload `backend/tests/fixtures/vendor-services-agreement.docx`, start the review, open a finding, record a decision and use Export. The first request may wait about a minute while the free API server starts.

## AI contract review

After parsing a contract, **Start AI review** sends its text to Groq and returns policy findings, proposed wording and an execution trace. The page says so before anything is sent. The file name is not sent. ClauseGuard stores neither the contract nor the results.

Two agents do the language work. The Clause Understanding Agent reports facts with quotations. The Review and Redlining Agent drafts edits. Compliance is decided by the deterministic policy engine in between. Every proposed edit awaits human approval. Escalation is separate and is only set when policy, risk or uncertainty calls for it.

### Setup and live check

Set `GROQ_API_KEY` in backend/.env. Then, from backend:

```powershell
.\.venv\Scripts\python.exe -m app.check_groq tests/fixtures/vendor-services-agreement.docx
```

This makes real, billable calls. It checks the model, runs both agents and prints statuses, timings and token counts, without contract text or the key. The fixture is a contract-only copy of the supplied sample.

A short contract uses about four requests and 15,000 tokens. On an 8,000 tokens-per-minute limit that takes one to two minutes, mostly waiting. Limits are adjustable: see backend/.env.example and app/config.py.

### Reading the results

- **Confidence** (High, Medium or Low) shows how well the evidence supports a finding, with reasons. The AI's own score never raises it.
- **Severity**, policy status, escalation and approval are shown separately.
- **Verified suggestion** means the wording passed every automated check. **Needs further review** lists what is open. **Wording withheld** says why no wording is shown.
- Every edit still needs human approval. Nothing is accepted automatically, and an incomplete review never supports a decision to sign.

### Usage limits

| Setting | Default | Limits |
| --- | --- | --- |
| REVIEW_MAX_ACTIVE | 2 | Reviews running at once |
| REVIEW_LIMIT_PER_CLIENT | 5 | Reviews per client address in each window |
| REVIEW_LIMIT_WINDOW_SECONDS | 3600 | Length of that window |
| REVIEW_LIMIT_PER_DAY | 20 | Reviews per 24 hours, all clients together |
| PARSE_LIMIT_PER_MINUTE | 30 | Parsed documents and exports per client |
| TRUSTED_PROXY_HOPS | 0 | Reverse proxies in front of the API |

Set the per-client, per-day or parse limit to 0 to turn it off. Behind a proxy, set TRUSTED_PROXY_HOPS correctly, or all users share one limit. Counters are kept in memory, so run one API process. Failed reviews count too.

Refusals carry `Retry-After` and `error.retry_after` in seconds. Codes are `review_busy`, `review_limit_reached`, `daily_limit_reached`, `too_many_requests` and `quota_exhausted`.

### Review API

`POST /api/v1/contracts/review` takes multipart fields `file` and `playbook_id`. The server parses the original DOCX again.

- By default it returns one JSON report.
- With `Accept: application/x-ndjson` it streams `progress` and `heartbeat` events, then one `report` or `error`. Closing the connection cancels the review.

`status` is `incomplete` when any clause, recommendation or check could not be processed. If no clause can be read, the request fails with an error code such as `ai_not_configured`, `rate_limited` `quota_exhausted` or `provider_unavailable`. There is no mock fallback.

## Playbook and policy engine

The Playbook page shows the organization's policies from the API, with search, category filters and rule details. It is read-only.

- `GET /api/v1/playbooks` lists playbooks with ID, version, rule count and categories.
- `GET /api/v1/playbooks/{playbook_id}` returns every rule. An unknown ID returns 404 with `playbook_not_found`.

Playbooks are JSON files in backend/app/playbooks. Set `PLAYBOOK_DIR` to use another folder. Files are validated at startup, and an invalid playbook stops the API. Within each rule, `official` holds the organization's policy and `product_defaults` holds ClauseGuard's own severity, escalation and review settings. When changing a threshold, update its official description and the playbook version too.

The policy engine has no endpoint of its own. It runs as part of a contract review.

## Pages

| Address | Page |
| --- | --- |
| `/` | Public product page |
| `/app` | Review workspace |
| `/app/overview` | Summary of the open contract |
| `/app/playbook` | Policies |

Moving between app pages keeps the open contract. Going to the product page or reloading does not, so the browser asks first once there are results.

## Workspace

Choose or drop one DOCX on the Review page. Selection stays local until you click **Upload and parse**. Parsing needs no Groq key.

- **Contract** shows the extracted text with suggested changes in place. Switch between Markup, Original, Suggested and Approved (only the changes you accepted). Struck text is removed and plum underlined text is suggested. Plum is used instead of green because a suggestion is not an approval.
- **Findings** can be filtered by result, suggestion or escalation. Open one for its policy, evidence, proposed wording and checks. Selecting a finding moves the contract to it, and selecting marked text opens its finding.
- **Decisions** sums up accepted, rejected, deferred, pending and escalated findings, and holds the exports.
- **Coverage** lists every policy, and **Activity** shows how the review ran.
- **Overview** sums up the open contract and links to the results that need a decision.

Small screens show the findings and the contract as two tabs. The open contract, results, decisions and notes live in the browser tab and are lost on reload. The page warns you first.

### Decisions

Every finding that needs a person starts as **Pending**. Only a click changes that.

- **Accept** uses the suggested wording. It is unavailable when the wording was withheld or still has a blank to fill in.
- **Edit** saves your own wording and accepts it. ClauseGuard does not check your wording against the policy, and the report says so.
- **Reject** keeps the original wording. For a finding without a suggestion, the button reads **Keep as is**.
- **Defer** leaves the decision for later.

Each finding can have a note. **Undo** reverses the last decision, one step at a time. Notes are not part of undo. Running the review again, replacing the document or starting over discards decisions after a confirmation.

### Exports

- **PDF report** and **Word report** have the same content: contract details, findings, evidence, proposed changes, confidence, decisions, notes and unresolved risks. An incomplete review says so on the first page.
- **Revised contract** is a copy of the original DOCX with only the changes you accepted. They are written in directly, not as tracked changes, so compare it with the original before sending it.

A change is left out of the revised contract, with the reason shown, when:

- its clause has unresolved tracked changes
- another accepted change claims the same words (both are left out)
- it runs across paragraphs, or touches a link, field, note, image, text box, content control, tab or line break
- the original wording is not found exactly once
- the document is digitally signed

The reviewer name is self-entered and not verified. No export is a legal approval.

`POST /api/v1/contracts/export` takes multipart fields `file` (the original DOCX) and `request` (JSON with `format`, `report`, `entries` and `reviewer`). `format` is `report_pdf`, `report_docx` or `revised_docx`. The reply has `filename`, `media_type`, base64 `content` (null when no change could be applied), `applied` and `withheld`. It makes no model call, stores nothing and counts towards PARSE_LIMIT_PER_MINUTE. Codes are `export_mismatch` (409), and `invalid_export`, `decision_not_allowed`, `placeholder_wording` and `invalid_wording` (422).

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

GET http://127.0.0.1:8000/api/v1/health returns `{"status":"ok"}`. This checks API liveness only. CORS_ORIGINS lists exact frontend origins, comma-separated or as a JSON list. Use --no-access-log to keep raw URLs out of request logs.

### UI

```powershell
cd frontend
npm.cmd ci
Copy-Item .env.example .env.local
npm.cmd run lint
npm.cmd run build
npm.cmd run dev
```

Open http://localhost:5173 and look for “API connected”. The build runs strict type checking first. Run `npm.cmd run typecheck` separately for quicker checks. VITE_API_BASE_URL is the public API origin, without a path. Restart Vite after environment changes. Keep GROQ_API_KEY and GROQ_MODEL exclusively in backend/.env. GROQ_MODEL defaults to `openai/gpt-oss-120b`. A blank GROQ_API_KEY is treated as missing. Groq is called only when a review starts.

## Deployment

The UI runs on Vercel and the API on Render. Each must know the other's address.

| Where | Variable | Value |
| --- | --- | --- |
| Vercel | `VITE_API_BASE_URL` | `https://clauseguardai-nuiv.onrender.com` |
| Render | `CORS_ORIGINS` | `["https://clauseguardai-liart.vercel.app"]` |
| Render | `GROQ_API_KEY` | Secret. Never add it to Vercel. |
| Render | `GROQ_MODEL` | `openai/gpt-oss-120b` (optional) |

- The Vercel project's Root Directory must be `frontend`, because `frontend/vercel.json` holds the `/app` routes and security headers. The API runs from `backend` with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Run one process.
- `VITE_API_BASE_URL` is built into the page, so redeploy the UI after changing it.
- `ALLOWED_ORIGINS` is another name for `CORS_ORIGINS`. If both are set, `CORS_ORIGINS` wins. Plain comma-separated URLs also work. An invalid value stops the API from starting, with the reason in the log.
- Vercel preview deployments have their own addresses and are blocked unless you list them.
- Free Render services sleep after 15 idle minutes and take about a minute to start. The page keeps trying for 100 seconds. It repeats only read requests, never uploads or reviews.
- The security policy allows calls to any HTTPS address, so changing the API host needs no edit there.
- `TRUSTED_PROXY_HOPS` is 0 by default, so visitors behind Render's proxy may share one review allowance. Check the real X-Forwarded-For chain before changing it: a value that is too high lets callers fake their address.

### Deploy and verify

1. Push to GitHub. Deploy the **API first**: the new page needs `/api/v1/contracts/export`.
2. In Render, confirm that the build installed `reportlab`, then check that the log shows your Vercel address under `allowed_origins`.
3. Check the export route. `415` means it is live. `404` means the old build is still running.

   ```powershell
   curl.exe -s -o NUL -w "%{http_code}" -X POST https://clauseguardai-nuiv.onrender.com/api/v1/contracts/export
   ```
4. Deploy the UI on Vercel. Open `/`, then `/app/playbook`, and reload. Both must load, and the playbook must list seven policies.
5. Run one review of the sample contract. Accept one suggestion and download all three files.

Before a demo, open the site a few minutes early to wake the API. All visitors may share one allowance of five reviews an hour, so consider raising `REVIEW_LIMIT_PER_CLIENT` on Render for that day. `REVIEW_LIMIT_PER_DAY` still protects the Groq quota.

To check the connection, look for `access-control-allow-origin` in the reply:

```powershell
curl.exe -i -H "Origin: https://clauseguardai-liart.vercel.app" https://clauseguardai-nuiv.onrender.com/api/v1/health
```

A 200 without that header means the browser will block the response. The API log lists `allowed_origins` at startup.

## Structure

- frontend/src contains the React shell, Tailwind styles, local shadcn/ui components, file selection rules and API client.
- backend/app contains FastAPI, typed settings, upload handling, DOCX checks, deterministic extraction, playbooks and the policy engine. Tests live in backend/tests.
- [Architecture](ARCHITECTURE.md) describes trust boundaries and planned data flow.
- [Roadmap](IMPLEMENTATION_PLAN.md) and [debugging log](DEBUGGING.md) track delivery and verification.

## Known limitations

- **Accuracy** has been tried on only a few English contracts, not measured on a labelled set.
- **Input** is one DOCX. Headers, footers, notes, images and automatic numbering are not analyzed. PDF is not supported.
- **Privacy:** contract text goes to Groq when a review starts. There is no sign-in, so use synthetic or approved documents.
- **Nothing is saved.** A reload clears the contract, results and decisions. Reviewer names are not verified.
- **Report authenticity:** findings come back from the browser for export, so someone could alter their own report.
- **Revised contract:** changes are written directly, not as Word tracked changes. Exports were opened in WPS Writer, not in Microsoft Word.
- **Capacity:** free Groq and Render tiers limit daily reviews and add a cold start. Limits are held in memory and reset on restart.
- **Browsers:** tested in Edge only.
- ClauseGuard does not give legal advice or approval.

