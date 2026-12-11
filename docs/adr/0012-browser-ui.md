# ADR 0012 — A browser UI before the desktop app

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Build step 9 asks for "Stable API, CLI improvements and desktop app", with the
milestone "Usable developer workflow". The blueprint names Tauri for the desktop app.
It also says to "build the desktop experience after the Core and developer workflows
have been validated". The product owner chose a browser UI first.

## Decision

**Served by the API, with no build step.** `bitroot serve` also serves a single-page
UI at `/`. It is three static files in `interfaces/api/ui/`: HTML, CSS and JavaScript,
with no framework, bundler or Node toolchain. The UI only calls `/v1`, so it is an API
client like any other. Tauri can later wrap the same pages, and the work carries over.

**Views.** The UI covers the developer workflow end to end:

- **Projects:** register a repository and index it. The sidebar lists projects, and a
  Re-index button is always visible.
- **Overview:** index state, file, symbol, relationship and memory counts, languages,
  directories, relationship kinds (resolved, inferred and external links), most
  depended-on files, files with the most dependencies, and import cycles.
- **Ask:** "Brief me" shows the context package an agent would get, and can copy it
  as Markdown. Search ranks code and memories.
- **Code:** dependents, dependencies or tests of a file or symbol, with the chain of
  links, plus the file's outline. Every symbol is a link.
- **Memory:** filter, search, record a memory (human provenance, anchors, tags),
  confirm a memory still holds ("Still true", which re-anchors it), or retract it with
  a reason.
- **Changes:** analyse the working tree, the staged changes or a commit or range.
  The report shows changed symbols, known dependents, related tests, potentially
  affected code and memories to review, and says these are places to check, not
  failures.
- **Agent setup:** the `claude mcp add …` command and a `.mcp.json` file for this
  project, using the real executable path from `/v1/about`.

**Security.**

- *Getting the token.* `bitroot serve` prints a link `http://127.0.0.1:8765/#token=…`;
  `--open` opens it in the browser.
  - The token travels in the URL fragment, which browsers never send to the server
    and which does not appear in server logs.
  - The page moves it to `sessionStorage` for that tab and removes it from the
    address bar.
  - Without a token, the page asks for one.
- *Content-Security-Policy.* The UI is served with
  `default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`.
  - No inline script or style is allowed.
  - Nothing loads from another origin, including fonts, which are system fonts.
  - The page cannot be framed (`X-Frame-Options: DENY`), and requests send no
    `Referer`.
  - API responses carry `default-src 'none'`.
- *No HTML injection.* Code, paths, memories and git subjects come from repositories
  and could contain markup. The UI builds every element with DOM calls and inserts
  text as text nodes. A test fails the build if `app.js` uses `innerHTML`,
  `outerHTML`, `insertAdjacentHTML`, `document.write` or `eval`.
- *Fixed file list.* Only the listed UI files are served (`/ui/{name}` from an
  allow-list). Nothing else from the package or the disk can be fetched.
- The author name a person types for memories is kept in `localStorage`. It is a
  label, not an identity, as with the CLI's `--author`.

## Consequences

I checked every view in a browser against BitRoot's own index:

- Overview figures match the CLI.
- A briefing for "change how impact reports rank potentially affected code" put
  `services/changes.py::_rank` among the first results.
- Recording, verifying and searching a memory worked. Markup typed into a memory's
  body was displayed as text.
- Change analysis of the uncommitted working tree listed 19 files and 140 symbols.

There were no console errors. The layout was checked at 1440 px and 375 px.

The tests check the UI's headers, the allow-list, the absence of HTML-injection APIs,
that `/about` needs the token, and the `serve` command's loopback refusal and
`--show-token`. The 202 tests pass. The JavaScript has no automated tests; it was
checked by hand in the browser.

### Known limits

- ~~Indexing blocks the page and the API until it finishes.~~ Fixed by ADR 0013.
- There is no relationship graph drawing yet, only lists of links.
- ~~There is no file watching.~~ `serve --watch` keeps the index current (ADR 0013).
- The UI runs in a browser tab, not a native window. Tauri packaging remains a
  separate decision.
