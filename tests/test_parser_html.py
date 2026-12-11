from bitroot.domain.models import ParseStatus, SymbolKind
from bitroot.parser.html import parse_html
from bitroot.parser.registry import get_parser

PAGE = b"""<html><head><title>Shop</title>
<script src="/app.js"></script><link rel="stylesheet" href="/s.css">
<style>h1{color:red}</style></head><body>
<h1>Pricing</h1>
<p>Pro plan: Rs 499/month</p>
<h2>FAQ</h2>
<p>Cancel any time.</p>
<h1>About</h1>
<script>var hidden = "not text";</script>
</body></html>
"""


def test_sections_titles_and_imports() -> None:
    pf = parse_html("index.html", PAGE)
    assert pf.status is ParseStatus.PARSED
    names = [s.name for s in pf.symbols]
    assert names == ["Shop", "Pricing", "FAQ", "About"]
    assert all(s.kind is SymbolKind.SECTION for s in pf.symbols)
    pricing = pf.symbols[1]
    assert "Rs 499" in pricing.signature and "Cancel any time" in pricing.signature
    assert pricing.end_line == 7  # runs until the line before the next h1
    faq = pf.symbols[2]
    assert "Rs 499" not in faq.signature
    assert "not text" not in pf.symbols[3].signature
    assert {i.module for i in pf.imports} == {"/app.js", "/s.css"}


def test_registered_and_tolerant() -> None:
    assert get_parser("html") is not None
    assert parse_html("x.html", b"<h1>Open <b>tag").status is ParseStatus.PARSED
    assert parse_html("x.html", b"").symbols == []
