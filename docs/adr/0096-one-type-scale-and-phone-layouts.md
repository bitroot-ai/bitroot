# 0096 One type scale, one alignment, and phone layouts that match the desktop

Date: 2026-12-15
Status: accepted

## Context

The owner asked for the phone view to look as good as the desktop, and for the site's
inconsistencies in type and positioning to be fixed. An audit at 375px found no page that
scrolled sideways, but each page used 15 to 20 font sizes (including half sizes such as
12.5px and 14.5px, and labels at 10.5–11.5px); two undefined variables made some labels
fall back to a different monospace font and grey; the home hero was centred on phones
while every other page starts at the left; the agent picker squeezed into a 4+3 grid; the
install command broke over three lines; the `bitroot changes` terminal kept the height of
its longest pane, mostly empty; tables squeezed four columns into a phone's width; and
checkbox labels with a link split apart.

## Decision

1. **One type scale:** 12, 13, 14, 15, 16, 17, 18, 20px and up; no half sizes and nothing
   under 12px. Every half size was moved to the next whole size.
2. **Defined variables:** `--mono` is JetBrains Mono and `--muted` the same grey as
   `--soft`, so every label uses the same font and colour.
3. **One alignment:** below 1080px the home hero starts at the left, like every page.
4. **Phones:** agents are one swipeable row; commands stay on one line and scroll like a
   terminal; the facts sit in a two-column grid; the testers badge wraps cleanly; the
   walk shows only the pane in use; tables become one card per row, labelled from their
   own headings by `site.js` (without JavaScript they scroll sideways as before); headings
   and spacing follow one phone scale.

## Consequences

Desktop layouts are unchanged apart from the whole-pixel sizes.
