# ADR 0102: Logo back in the nav, and a light/dark toggle

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

ADR 0099 and ADR 0100 dropped the pixel logo from the nav and made the site light only.
The owner asked for the BitRoot logo and a light and dark theme toggle.

## Decision

- Every page's nav shows the pixel logo. Its body uses a fixed `--brand` colour
  (#ff4a1c) instead of the accent, so the logo keeps its colour in both themes.
- `site/theme.js`, loaded first in `<head>`, sets `data-theme` on `<html>` from the
  visitor's saved choice, else the system setting, so the page never flashes the
  wrong theme. A toggle button in the nav switches the theme and saves the choice in
  `localStorage`.
- Dark theme: `[data-theme=dark]` variables in `site.css` and on the home page; panels
  that the old styles painted white get the dark panel colour. Buttons stay inverted.
- This replaces ADR 0100's "light only" decision.

## Consequences

- Cache keys: `site.css?v=26`, `theme.js?v=1`.
- New components must use the colour variables, or add a dark rule, to work in both
  themes.
