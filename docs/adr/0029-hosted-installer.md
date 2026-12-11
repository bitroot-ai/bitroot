# ADR 0029: Install with one line from the website

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

ADR 0028 cut setup to `./install.sh` and `bitroot setup`, but the first step still
needed a copy of the repository, which has no public remote. Competing tools install
with one `curl … | sh` line. A one-line install needs the package to be downloadable
without an account. The product owner chose to host it on the project website rather
than PyPI or a public repository (2026-12-04).

## Decision

- `scripts/build_installer.py` builds the wheel with `uv build`, puts it in
  `site/dl/<first 16 hex digits of its SHA-256>/` (replacing older builds, and so
  never served stale from a cache) and writes `site/install.sh` from
  `scripts/installer/install.sh.in` with the version, file name and SHA-256 filled in.
  Deploying the site publishes both.
- The installer, run as `curl -LsSf https://bitroot-delta.vercel.app/install.sh | sh`:
  - supports macOS and Linux and says so elsewhere;
  - uses uv if present; if not, **asks** (on the terminal) before running uv's official
    installer, and without a terminal stops with instructions instead of installing it;
  - downloads the wheel, **checks its SHA-256** and stops before installing anything if
    it does not match;
  - installs with `uv tool install` (no sudo, nothing outside uv's folders), and says
    if uv's bin folder is not on `PATH`;
  - `--remove` uninstalls the command and keeps `~/.bitroot`.
- The script is short, passes `shellcheck`, is served as `text/plain` without
  caching, and the site links to it so it can be read before running.
- Upgrading is running the same line again.

## Consequences

- BitRoot's code is publicly downloadable from the website (the package is marked
  proprietary; anyone can read it).
- The checksum protects against a broken or swapped download from a different place
  than the script, not against the website itself being compromised; a signed release
  is the stronger step if that matters later.
- Windows needs WSL for now.
- Every release is: build, deploy. Moving to PyPI later changes only the installer's
  install line.
