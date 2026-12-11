# 0071 Index HTML pages as headed sections

Date: 2026-12-09
Status: accepted

## Context

BitRoot parsed only Python, TypeScript, JavaScript and Go. On a static site the content
lives in `.html` files, which were scanned but never parsed, so a briefing could only
point at scripts. Reproduced on a two-file repo (`index.html` with "Pro plan: Rs
499/month", `pages.py` with an unused `home()`): for "Change the Pro plan price on the
pricing page to Rs 599." the briefing's only suggestion was `pages.py:1 home`. The same
fault sent Claude to an unused function on a real static site.

## Decision

Add an HTML parser (`bitroot.parser.html`, standard library only) and a new symbol kind,
`section`:

- the `<title>` is a section spanning the file;
- each `<h1>`–`<h6>` is a section named by its text, running to the line before the next
  heading of the same or higher level; its signature is the section's visible text
  (collapsed, 240 characters), so words in the body can match a prompt;
- `<script src>` and stylesheet `<link href>` are recorded as imports;
- script, style, template and noscript bodies are never text.

HTML under docs folders stays a docs file, as before.

## Result

On the repro the briefing now lists `index.html:1 Pricing` first, then `pages.py:1 home`.
Not yet measured on a benchmark; the unused function still appears second, since
ranking is unchanged.
