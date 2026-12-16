# 0095 First impression: the product in motion, and one design across every page

Date: 2026-12-15
Status: accepted

## Context

The home page opened on a centred column of text: badge, headline, a long lede, the
agent picker, the install line and four facts. The first picture of the product (a row
of three small cards) sat below the fold on a laptop screen. A first-time visitor saw
words about a briefing before seeing one. The owner asked for a page that looks appealing
at first sight, with animation.

## Decision

1. **Split hero on wide screens (≥1080px).** The words and the install line stay on the
   left; on the right, a session window plays the product's one idea: a request is typed,
   BitRoot's briefing arrives with "2 of 48 rules apply", the agent edits, and the result
   is checked. It loops while on screen and pauses when it is not. Below 1080px the
   window follows the words. The old three-card demo is removed, since the window shows
   the same thing.
2. **The window is labelled as an example.** Its caption says the briefing is added
   without a model call and that agents do not always follow it, linking to the
   benchmarks. The rule count illustrates "only the rules that apply"; it is not a
   measurement.
3. **One motion system.** The hero's parts come in one after another, with a highlighter
   stroke under "memory". The backdrop has a dotted grid, slow glows and drifting bits
   taken from the logo. Further down, blocks fade up as they enter the screen, the
   headline figures count up, the learning bars grow, cards lift on hover, and the nav
   gains a shadow once scrolled.
4. **Nothing depends on motion.** `site.js` sets `html.motion` only when the visitor has
   not asked for reduced motion. Without JavaScript, with reduced motion, or when
   printing, everything is shown at once. Blocks already on screen at load are not
   hidden.

5. **No tilt (amended 2026-12-15).** The owner found the 3D-tilted window too much. The
   window now sits flat and floats with two annotation cards that follow the session: a
   rules card that drops from 48 to the 2 that apply when the briefing arrives, and the
   measured briefing time (median 63 ms on a 4,625-file repository, from the benchmarks
   page). Both drift slightly with the pointer.
6. **Every page shares it (amended 2026-12-15).** Each page header gets the same
   backdrop and entrance, and a visual made only of facts already on that page:
   - About: the pixel logo assembling, joined to the seven agents BitRoot supports.
   - Benchmarks: the ~300-rule token bars (46% fewer, rules broken 7% vs 8%).
   - Docs: a terminal of real commands.
   - Setup: the three steps filling in.
   - Method: the evaluation's timeline, ending in "claim not supported".
   - Testers: a report moving through its four stages.

   Reading pages get a progress bar and a table of contents that marks the current
   section. Tables and cards respond to hover. The 404 page gets a root whose tip falls
   away. Scroll reveals check position on scroll as well as through the observer, so
   content cannot stay hidden.

## Consequences

- The page stays light, with the same type, colours and voice; no new dependencies.
- Each page's stylesheet and script links now carry the same version, so every page gets
  the shared changes.

## Amendment, 2026-12-15: one card, three steps

The owner found the session window with floating cards cluttered and hard to follow. The
hero now shows one card with three numbered steps, lit one at a time: you ask your agent;
BitRoot checks the team's 48 rules (a grid that is swept, then 2 tiles light up: "2 apply,
46 left out"); your agent starts with just those two rules and the file to read. The
example is labelled as one, as before.
