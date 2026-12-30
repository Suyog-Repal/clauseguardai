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
