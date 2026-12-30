# Debugging log

## Phase 0

### Production build failed on the Inter stylesheet

ESLint and TypeScript passed but Vite stopped during module resolution. The installed Fontsource Variable Inter 6 package exports its default stylesheet through the package root and has no ./latin.css export. Changed the import to @fontsource-variable/inter. The build passed and Edge requested the bundled Latin WOFF2 asset.

### Installation and test warnings

- npm reported ESLint 9 as unsupported. Updated ESLint and @eslint/js together to 10. The lint command passed.
- Starlette warned that its TestClient adapter for httpx was deprecated. Switched the test requirement to httpx2. All four tests passed without warnings.
- npm reported an esbuild postinstall approval notice. No manual approval was needed for the verified local production build.

### Integration verification

Served the production build on localhost port 5173 and Uvicorn on 127.0.0.1 port 8000. A temporary Playwright Core session in headless Edge confirmed the connected state, sidebar toggle, mobile navigation, file extension rejection, local file selection and removal. No horizontal overflow was detected at 375 and 1280 pixels. Blocking health on reload showed Retry. Restoring the endpoint and retrying returned to connected. Network observations showed no document submission. This was a manual smoke run with synthetic file metadata, not a DOCX parser test.

## Phase 1

### Formatting tab stops changed contract wording

The link-label fixture produced an extra leading tab before “See”. Both Word paragraph settings and actual text runs use w:tab. The extractor now accepts special characters only directly inside w:r. The regression test checks the exact string including the single typed tab and visible hyperlink label.

### Preview build and smoke test

A missing closing brace in the conditional workflow JSX failed ESLint and TypeScript. A concurrent Edge run opened the old Phase 0 build and timed out looking for Upload and parse. Closed the expression and rebuilt before testing. A separate shell invocation received an undefined smoke script while orchestration was still running. Reran the browser check with the resolved script after a successful build.

### Upload handling and final verification

The default multipart spool threshold was 1 MiB, below our upload limit. The route bounds the incoming stream and sets the per-request spool threshold to the same envelope budget. A test uploads a DOCX larger than 1 MiB under a 2 MiB limit and fails if the temporary file rolls over to disk.

All 23 backend tests passed. ESLint, strict TypeScript and Vite production build passed. A temporary headless Edge session against local Uvicorn verified a damaged file rejection, successful eight-entry DOCX preview, table text selection and highlighting, replacement, start over and disabled AI review. The preview had no horizontal page overflow at 1280 and 375 pixels. The fixture was generated in memory with python-docx.

## Phase 1.1

### Tracked changes produced a false payment term

Changing 30 to 60 with Track Changes was extracted as “Pay within 3060 days”. The extractor read w:t and w:delText alike and gave only a general warning. It now reads the proposed final text, keeps each revision with its author and date, and flags the clause for human review. Moves needed separate handling because moved-away text uses w:t, not w:delText. Deleted table rows and paragraph marks are also covered.

Excluding deletions alone would have made a fully struck clause disappear without trace. Such paragraphs are now returned under `removed` with their section.

### Clause boundaries

- “30 days after receipt” became a numbered clause because any leading integer matched. Bare numbers followed by quantities, dates or lower-case text are now ordinary text. References such as “Section 5 shall” are too.
- “ARTICLE IV Liability” joined the preceding clause because Roman numerals were not accepted after a keyword. It is now a heading.
- Styles based on Heading 1 were ignored because only the direct style name was checked. The basedOn chain is now followed, with a limit and cycle check.
- Text boxes appeared twice because Word stores a modern and a fallback copy. One copy is read, as separate paragraphs instead of inside the anchor sentence.
- Review of the new section paths found that extremely deep numbering could inflate the response. Markers are limited to nine numeric levels and eight suffixes.

### Configuration

Groq shut down llama-3.3-70b-versatile on 16 August 2026. The default is now openai/gpt-oss-120b. No Groq request has been made yet. A blank GROQ_API_KEY loaded as an empty secret instead of None and is now normalized.

### Verification

All 64 backend tests, ESLint, strict TypeScript and the production build passed. A temporary headless Edge session on separate ports checked the 30-to-60 revision, the not-accepted label, revision details, removed text, outline selection, replacement with a clean document, start over and damaged file rejection. No horizontal overflow at 1280 and 375 pixels. The first run stopped on a console 404 for /favicon.ico, which the app does not provide. The check now ignores that request only.

## Phase 2

### A selective quotation could turn uncapped liability into a compliant cap

A probe supplied “fees paid in the prior 3 months” as evidence of a three-month cap. The full sentence said liability “shall not be limited to” those fees. The quote was genuine and stated the right number, so PB-001 returned COMPLIANT. The missing party facts still sent it to human review, but a caller that supplied them could have reached verified. Fee-based caps now need review when the cited clause also contains uncapped wording. Stock phrases such as “including without limitation” are excluded, and both cases have regression tests.

### Liability direction in the reference material

The supplied notes call 12 months a minimum in one place, while the playbook says the cap must not exceed 12 months. The rule follows the playbook. A test fixes 3 and 12 months as compliant and 13 as a violation.

### Verification

All 147 backend tests, ESLint, strict TypeScript and the production build passed. Live API calls returned the playbook list and the 404 response. Headless Edge covered playbook search, filters, details, loading, error with retry and empty states, plus the Phase 1.1 upload flow. No horizontal overflow at 1280 and 375 pixels. The engine was also run on the supplied sample contract with hand-written facts. That checks the rules, not AI extraction. Evaluating 3,000 synthetic clauses took under four seconds.

## Phase 3

These problems appeared in live Groq runs. The mocked tests had not shown them.

### The agent did not treat "fees paid in the three (3) months" as a number

The first live review returned NEEDS_REVIEW for a plainly stated three-month cap. The model noted that the cap was "not a numeric amount". Clearer unit definitions helped, but repeated runs still varied, and a browser run failed again after an earlier success. The output shape was the cause: one fact type with nullable fields let the model omit the value. Facts now have separate number, yes/no and choice shapes without nullable values, and the server supplies the periods it finds as hints. The last three reading runs were all correct without a second read. Malformed claims are also reread once.

### A question the model read backwards

`liability_cap_protects` was answered with the customer, although the cap limits the vendor's liability. That answer would have cleared a review point. The attribute is now `liability_capped_party`, with a definition. The damages attribute was renamed the same way.

### Shortened quotations were rejected

The model sometimes quoted "A ... B". Validation rejected these, which lost correct findings. Such quotes are now expanded to the full passage from the contract if every fragment appears in order. The omitted words become visible, so a hidden "not" still counts.

### Redlines passed while leaving a conflict or a placeholder

A data-ownership edit gave ownership to the customer but left "Vendor may use such data to improve its products" in place. A jurisdiction edit containing "[neutral jurisdiction to be agreed]" also passed. Both met the narrow policy condition. Remaining review points and placeholders now leave an edit unverified.

### Token limits shaped the design

The account allows 8,000 tokens per minute, and requests reserve their output allowance. Parallel calls caused a 429. The client now reads the rate-limit headers and waits before a request that would be refused.

### Verification

All 198 backend tests, ESLint, strict TypeScript and the production build passed. Live checks used openai/gpt-oss-120b with strict output: full reviews of the contract-only sample, a second contract with different wording, and one with a tracked 30-to-60-day change, a negated cap and embedded instructions. A local stand-in for the provider confirmed that disconnecting cancels the call. Headless Edge covered a live review, a simulated rate-limit error and retry, cancellation, and the earlier upload checks at 1280 and 375 pixels.

## Phase 4: confidence, verification and guardrails

### Broader injection patterns matched ordinary contract wording

The first version flagged "You are an independent contractor", "held in confidence" and "shall not train any AI model". One match escalates the whole report, so this would have made results useless. Patterns now need wording that addresses the reader. Tests cover both attacks and ordinary clauses.

### A mutual indemnity was withheld by mistake (live)

"Each party shall indemnify" was treated as naming a different party from the vendor or customer. A shared duty now counts for each side.

### Two notice periods were missed (live)

In one run the model reported no number for a clause that says "7 days" and "10 days". Both violations became "needs review". Code already lists stated periods, so it now asks for one more reading when a numeric term is missing and a period is unreported.

### Invalid output on every attempt (live)

One review failed after three invalid answers. Two diagnostic calls afterwards returned normal answers, so the exact cause was not captured. The retries were identical requests at temperature 0. Retries now vary slightly and use the full output allowance, and a failing batch is split once.

### Indemnity scope

The Phase 3 draft had the vendor cover its own breach while the customer covered use of the services. In the final live run the draft was mutual but said "the other party's use of the services", which reverses the trigger. The scope check flagged it, so it was not presented as verified.

### Verification

All 244 backend tests, ESLint, strict TypeScript and the production build passed. Three live browser reviews of the sample ran: two completed, and one failed with the invalid output described above. The final one took 117 seconds, four model calls and about 14,900 tokens. It found six violations and marked three edits as verified. Upload, playbook, simulated rate-limit, cancellation and 375-pixel layout checks passed in headless Edge.

## Production: "API offline" while health returned 200

The Vercel page called the right Render address, but the replies had no `access-control-allow-origin` header, so the browser blocked them. The API accepted `http://localhost:5173`, which showed it was using its default origins. The API read only `CORS_ORIGINS`, and any other name, such as `ALLOWED_ORIGINS`, was ignored without a warning. A plain URL in `CORS_ORIGINS` also stopped startup, and a trailing slash never matched.

Both names and the common formats now work, invalid origins fail with a clear message, and startup logs the allowed list. The page also gave up on the health check after 5 seconds, which is shorter than a Render cold start. Read requests now retry for up to 100 seconds.

## Phase 5: interface

- Jumping to a finding could scroll the whole app frame and push the header off screen, with no way back. `overflow: hidden` still allows scripted scrolling. The frame now uses `overflow: clip`, and each pane contains its own hidden labels. The browser check now tests for this.
- Opening a finding from the overview did nothing visible if the Coverage or Activity tab was open. The tab is now part of the session, and opening a finding selects Findings.
- Browser checks replayed saved live reports, so no Groq calls were made. They covered progress, cancel, quota error, complete, withheld and incomplete results at widths from 320 to 1440 pixels, with an axe WCAG A and AA scan.

## Phase 6: decisions and export

- PDF headings were not bold. Both weights of the bundled font had the same internal name, so the PDF library used one for both. Each file now has its own name, and a test checks this.
- Running `npx tsc -b` writes compiled `.js` files into `src`, which Vite then prefers over the TypeScript source. The first browser run tested stale code because of this. Use `npm run typecheck`, which writes nothing.
- A fourth view button made the contract toolbar too wide at 320 pixels. The browser check caught it.
- Browser checks used saved live reports with the real export API. No Groq calls were made.

## Phases 7 to 9: public page and release checks

- Production returned 404 for `/app`, because Vercel serves only files that exist. `frontend/vercel.json` now routes `/app` paths to the page. Local browser checks use a small server that applies the same rules and headers.
- Production also returned 404 for the export route while health returned 200. The API was still running an older build. The README now has a check for this.
- The markup view showed "services.Vendor" without a space when an edit removed the sentence after it. The word comparison kept the shorter ending and lost the space. Product screenshots exposed it.
- The main button on the dark band kept its default color. Two conflicting utility classes were joined without merging, so stylesheet order decided. They are now merged.
- A render check of the formatted contract failed because the test script was named `rich.py`, the same as a library it loaded. Renaming it fixed this.

### Verification

- All 286 backend tests, ESLint, strict TypeScript and the production build passed. npm audit found no vulnerabilities.
- Edge journeys passed for the public page, routing, upload, review, decisions, exports, errors and cold start, from 320 to 1440 pixels, with WCAG A and AA scans.
- The revised contract and Word report opened in WPS Writer. In a contract with a header, footer, image, table and mixed fonts, only the approved words changed, and they kept their formatting.
- Dependencies resolve to prebuilt Linux packages for Python 3.12, 3.13 and 3.14.
- Reviews were replayed from saved live reports. No Groq calls were made.
- Not yet checked: the new build in production, which needs a deployment.
