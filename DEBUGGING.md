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
