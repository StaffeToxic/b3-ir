# Feature Specification: browser version

**Feature Branch**: `feat/browser-version` | **Created**: 2026-12-25 | **Status**: Implemented (v0.4.0), published

**Input**: use b3-ir by opening a link, without installing anything and without the files
leaving the computer.

## User stories

- **US1 — Open and use**. The investor opens the site, waits for it to load once, drops the
  files and gets the same result as the installed program, PDF notes included.
- **US2 — Trust it**. Nothing they drop can be sent: the page cuts its own network access
  before it accepts a file, and works with the internet off.

## Requirements

- **FR-B01**: The site is static files. There is no server side, account, cookie or telemetry.
- **FR-B02**: Python runs in the page (Pyodide) with the same package as the CLI. Requests go
  through `web/api.py`, shared with the local server, so results cannot differ.
- **FR-B03**: Before the first calculation the page adds a CSP that forbids every connection,
  script and worker. No file is read by Python before that.
- **FR-B04**: Everything is served from the site itself: no CDN, font or outside script. Every
  third-party file is pinned by version and SHA-256 in `browser/build.py`.
- **FR-B05**: After the first visit the site works offline, from a copy checked by hash. A new version is
  downloaded during a visit and takes over at the start of the next one, before any file is loaded.
- **FR-B06**: The site links the source of the exact version and the licenses. It carries
  PyMuPDF, so the combined work is distributed under the AGPL-3.0, like the executables.
- **FR-B07**: Publication needs the owner: the workflow deploys from a version tag, or by hand from `main`, and only
  with the repository variable `PAGES_ENABLED=true`.

## Known limits

- The first visit downloads about 24 MB; the next ones use the offline copy.
- GitHub, as the host, sees the IP address of whoever opens the site, never the files.
- CSP does not stop a page from navigating away. The page has no code that puts data in a link;
  the protection against that is the review of the code and the pinned files.
- Pages cannot send HTTP headers, so the site cannot forbid being framed by another one.

## Decisions

| Decision | Rationale | Alternatives |
|---|---|---|
| Pyodide 0.29.5 (Python 3.13) | Only line with a published PyMuPDF wheel for the browser | 314.x: newer, but no PDF reading |
| PDF reader loaded with the page | The page is sealed before it takes files, so nothing can load later | Load on demand: would keep the network open with files in memory |
| Deploy from tags or by hand | The owner chooses when new rules reach the site | Deploy each merge: unreleased tax rules in use |
| Test in a real browser | CSP and WebAssembly do not exist in unit tests | Node only |
