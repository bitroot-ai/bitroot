# ADR 0100: Every page in the lab notebook style

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

ADR 0099 redesigned the home page with its own styles. The other pages (setup, docs,
benchmarks, method, about, testers, terms) still used the old look: vermilion accent,
large headings, floating backdrops, a visual per page (ADR 0095) and entrance motion.

## Decision

- A final override layer in `site.css` gives every page the home page's look: paper
  background, ink text, one teal accent, red only for losses, mono labels and nav,
  ink buttons, flat cards and tags, left-aligned page heads.
- Decorative visuals (`.hbg` backdrops and `.pv` page visuals) are hidden; their
  content is already in the page text.
- Entrance motion is off: `site.js` no longer adds the `motion` class, so nothing starts
  hidden, and the layer turns off CSS animations and transitions.
- Terminals stay dark, so their existing colours keep their contrast; the home page's
  install block matches them.
- The site is light only. The home page drops the dark mode it had in ADR 0099, so the
  site looks the same from page to page.
- Content is unchanged on these pages.

## Consequences

- The old rules for the hidden visuals and motion remain in `site.css` and `site.js`,
  unused. Removing them is a later cleanup.
- Cache keys: `site.css?v=24`, `site.js?v=13`.
