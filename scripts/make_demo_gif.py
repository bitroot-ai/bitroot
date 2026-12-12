"""Draw docs/assets/demo.gif from real `bitroot setup` and hook output (needs Pillow:
uv run --with pillow python scripts/make_demo_gif.py docs/assets/demo.gif)."""

import sys

from PIL import Image, ImageDraw, ImageFont

out = sys.argv[1]
W, H = 960, 560
PAD = 22
LH = 21
font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 15)
bold = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 15, index=1)
BG = (18, 20, 24)
FG = (214, 218, 224)
DIM = (130, 138, 150)
GREEN = (122, 200, 120)
BLUE = (110, 170, 255)
YEL = (230, 200, 110)
OR = (255, 150, 90)
setup = [
    "✓ Registered 'shop'",
    "✓ Indexed 5 files",
    "✓ Imported rules from CLAUDE.md: 5 new",
    "✓ Connected Claude Code",
    "✓ Added the briefing hook",
]
brief = [
    ("BitRoot briefing for this request:", BLUE, True),
    ("Team rules that apply:", FG, True),
    ("- Refunds are logged: every refund writes an audit entry", FG, False),
    ("  with audit.log_refund().", FG, False),
    ("- Money is Decimal: amounts in src/payments/ are Decimal.", FG, False),
    ("- Tests with every change: a test in tests/.", FG, False),
    ("Code to look at first:", FG, True),
    ("- src/payments/audit.py:1 log_refund", FG, False),
    ("- src/payments/charge.py:4 charge", FG, False),
]
frames = []
durs = []
lines = []  # (text,color,bold)


def render(extra=None, cursor=False):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 30], fill=(34, 37, 43))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([14 + i * 20, 9, 26 + i * 20, 21], fill=c)
    d.text((W // 2 - 40, 7), "~/shop", font=font, fill=DIM)
    y = 30 + PAD
    allx = lines + ([extra] if extra else [])
    for t, c, b in allx[-22:]:
        d.text((PAD, y), t, font=bold if b else font, fill=c)
        y += LH
    if cursor:
        d.rectangle(
            [
                PAD + d.textlength((allx[-1][0] if allx else ""), font=font) + 2,
                y - LH + 3,
                PAD + d.textlength((allx[-1][0] if allx else ""), font=font) + 10,
                y - 3,
            ],
            fill=FG,
        )
    return im


def add(ms, extra=None, cursor=False):
    frames.append(render(extra, cursor))
    durs.append(ms)


def type_cmd(prompt, cmd, col=FG):
    for i in range(0, len(cmd) + 1, 2):
        add(45, (prompt + cmd[:i], col, False), True)
    lines.append((prompt + cmd, col, False))
    add(350)


lines.append(
    ("# 5 team rules in CLAUDE.md: money, refunds, tests, buttons, migrations", DIM, False)
)
add(1400)
type_cmd("$ ", "bitroot setup")
for s in setup:
    lines.append((s, GREEN, False))
    add(260)
lines.append(("", FG, False))
add(900)
lines.append(("# Then ask Claude Code as usual:", DIM, False))
add(700)
type_cmd("> ", "Add a refund function to the payments code", YEL)
lines.append(("", FG, False))
add(500)
for t, c, b in brief:
    lines.append((t, c, b))
    add(220)
lines.append(("", FG, False))
lines.append(("3 of 5 rules: the button and migration rules are left out.", OR, True))
add(4500)
frames[0].save(out, save_all=True, append_images=frames[1:], duration=durs, loop=0, optimize=True)
print(len(frames), "frames")
