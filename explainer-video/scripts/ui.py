"""
ui.py - Recreated screens for "do this, then click that" tutorials: phone, laptop, browser,
Windows-style setup cards, dialogs, buttons, fields, toggles, lists, a pulsing highlight,
a tap/click ripple and a step tracker. Light (paper) palette, like real apps.

    import engine as E
    import ui as U

Every function draws with the engine's Canvas `c` and takes an alpha `a`. Functions that
create a screen return the rectangle where its content goes, so content is placed relative
to the device and moves with it. Screens are recreated generically: no real logos or
screenshots of other companies' products (draw a neutral tile instead).
"""
import math

import engine as E
from engine import (WHITE, MUTED, DIM, ACCENT, GREEN, AMBER, CARD, INK, appear, prog, ease_out, mix,
                    rgba, glow, pill, icon, wrap)

# ---------------------------------------------------------------- light palette
WBLUE = (0, 103, 192)       # primary button / selection
PAPER = (255, 255, 255)
SOFT = (243, 244, 246)      # window chrome
GRAYT = (90, 96, 110)       # secondary text on paper
LGRAY = (214, 218, 225)     # borders on paper
SETUP_BG = (210, 223, 240)  # setup-wizard backdrop


# ---------------------------------------------------------------- devices
def phone(c, cx, cy, a=1.0, w=380, h=780, clock="9:41"):
    """Phone with a white screen; returns the screen rectangle."""
    x0, y0 = cx - w / 2, cy - h / 2
    c.box([x0 + 14, y0 + 20, x0 + w + 14, y0 + h + 20], a * 0.35, fill=(0, 0, 0), outline=None, r=56)
    c.box([x0, y0, x0 + w, y0 + h], a, fill=(16, 17, 21), outline=(80, 84, 96), r=56, width=3)
    s = [x0 + 14, y0 + 14, x0 + w - 14, y0 + h - 14]
    c.box(s, a, fill=PAPER, outline=None, r=44)
    c.box([cx - 56, y0 + 26, cx + 56, y0 + 48], a, fill=(16, 17, 21), outline=None, r=11)
    c.text((s[0] + 36, s[1] + 24), clock, 18, "semibold", INK, a, anchor="lm")
    return s


def laptop(c, cx, top, sw, a=1.0):
    """Laptop seen from the front; sw = screen width. Returns the screen rectangle."""
    sh = int(sw * 0.6)
    x0, y0 = cx - sw / 2, top
    x1, y1 = x0 + sw, y0 + sh
    bz = sw * 0.018
    c.box([x0 - bz, y0 - bz, x1 + bz, y1 + bz * 1.6], a, fill=(26, 27, 31), outline=(74, 78, 90), r=int(bz * 1.4), width=2)
    by = y1 + bz * 1.6
    if a > 0.02:
        c.d.polygon([(x0 - bz * 4, by), (x1 + bz * 4, by), (x1 + bz * 2.5, by + bz * 1.7), (x0 - bz * 2.5, by + bz * 1.7)],
                    fill=rgba((62, 66, 78), a))
    c.box([cx - sw * 0.08, by, cx + sw * 0.08, by + bz * 0.6], a, fill=(40, 42, 50), outline=None, r=4)
    return [x0, y0, x1, y1]


def big_laptop(c, a=1.0):
    """Laptop filling the frame under the header (screen 1240 x 744 at y 190)."""
    return laptop(c, 960, 190, 1240, a)


def browser(c, b, url, a=1.0, tab="", lock=True):
    """Browser window in box b; returns the page rectangle."""
    x0, y0, x1, y1 = b
    c.box(b, a, fill=PAPER, outline=LGRAY, r=12, width=1)
    c.box([x0, y0, x1, y0 + 92], a, fill=SOFT, outline=None, r=12)
    c.d.rectangle([x0 + 1, y0 + 60, x1 - 1, y0 + 92], fill=rgba(SOFT, a))
    for k, col in enumerate([(237, 106, 94), (245, 191, 79), (98, 197, 84)]):
        c.circle(x0 + 24 + k * 22, y0 + 22, 7, fill=col, a=a)
    if tab:
        c.box([x0 + 100, y0 + 8, x0 + 380, y0 + 40], a, fill=PAPER, outline=None, r=8)
        c.text((x0 + 116, y0 + 24), E.fit(E.tr(tab), 18, "regular", 250), 18, "regular", INK, a, anchor="lm")
    c.box([x0 + 16, y0 + 50, x1 - 16, y0 + 84], a, fill=PAPER, outline=LGRAY, r=17, width=1)
    if lock:
        icon("lock", c, x0 + 40, y0 + 67, 18, GRAYT, a)
    c.text((x0 + 60, y0 + 67), url, 18, "regular", INK, a, anchor="lm")
    return [x0 + 1, y0 + 92, x1 - 1, y1 - 1]


def window(c, b, title, a=1.0, accent=WBLUE):
    """Desktop app window with a title bar; returns the content rectangle."""
    x0, y0, x1, y1 = b
    c.box([x0 + 10, y0 + 14, x1 + 10, y1 + 14], a * 0.3, fill=(0, 0, 0), outline=None, r=10)
    c.box(b, a, fill=PAPER, outline=LGRAY, r=10, width=1)
    c.box([x0, y0, x1, y0 + 46], a, fill=SOFT, outline=None, r=10)
    c.d.rectangle([x0 + 1, y0 + 30, x1 - 1, y0 + 46], fill=rgba(SOFT, a))
    c.box([x0 + 14, y0 + 13, x0 + 34, y0 + 33], a, fill=accent, outline=None, r=4)
    c.text((x0 + 46, y0 + 23), title, 18, "semibold", INK, a, anchor="lm")
    for k in range(3):
        xx = x1 - 30 - k * 40
        c.line([(xx - 7, y0 + 23), (xx + 7, y0 + 23)], GRAYT, a, 2)
    return [x0 + 1, y0 + 46, x1 - 1, y1 - 1]


def setup_card(c, s, a=1.0, title="", sub="", illus=None):
    """Windows-style first-run setup page inside screen s: illustration left, title right.
    Returns a layout dict: x, y (where content starts), x1, y1 (bottom-right), card."""
    c.d.rectangle(s, fill=rgba(SETUP_BG, a))
    glow(c.img, s[0] + (s[2] - s[0]) * 0.75, s[1] + 60, int((s[2] - s[0]) * 0.35), (236, 226, 250), 0.8 * a)
    card = [s[0] + 48, s[1] + 38, s[2] - 48, s[3] - 38]
    c.box(card, a, fill=(250, 251, 253), outline=(226, 230, 236), r=12, width=1)
    mid = card[0] + (card[2] - card[0]) * 0.42
    if illus:
        illus(c, (card[0] + mid) / 2, (card[1] + card[3]) / 2, a)
    rx, y = mid + 20, card[1] + 54
    for line in wrap(E.tr(title), 31, "semibold", card[2] - rx - 40):
        c.text((rx, y), line, 31, "semibold", INK, a)
        y += 42
    if sub:
        for line in wrap(E.tr(sub), 18, "regular", card[2] - rx - 40):
            c.text((rx, y + 6), line, 18, "regular", GRAYT, a)
            y += 26
    return dict(x=rx, y=y + 22, x1=card[2] - 40, y1=card[3] - 34, card=card)


def setup_button(z, idx=0, w=150):
    """Box of the idx-th button from the right at the bottom of a setup_card."""
    x1 = z["x1"] - idx * (w + 18)
    return [x1 - w, z["y1"] - 46, x1, z["y1"]]


TERM_BG = (12, 12, 12)
TERM_FG = (204, 204, 204)


def terminal(c, b, title, a=1.0, bg=TERM_BG, accent=(1, 36, 86)):
    """Terminal window (PowerShell, Claude Code...): dark content area; returns it."""
    x0, y0, x1, y1 = b
    c.box([x0 + 10, y0 + 14, x1 + 10, y1 + 14], a * 0.3, fill=(0, 0, 0), outline=None, r=10)
    c.box(b, a, fill=bg, outline=(70, 74, 86), r=10, width=1)
    c.box([x0, y0, x1, y0 + 44], a, fill=(32, 34, 40), outline=None, r=10)
    c.d.rectangle([x0 + 1, y0 + 30, x1 - 1, y0 + 44], fill=rgba((32, 34, 40), a))
    c.box([x0 + 14, y0 + 12, x0 + 34, y0 + 32], a, fill=accent, outline=None, r=4)
    c.text((x0 + 46, y0 + 22), title, 18, "semibold", (220, 222, 228), a, anchor="lm")
    return [x0 + 1, y0 + 44, x1 - 1, y1 - 1]


def term_lines(c, area, t, lines, a=1.0, size=22, prompt="PS C:\\> ", lh=None, cps=38, pad=22):
    """Lines in a terminal area: [(start, text, kind), ...]. kind "cmd" is typed after the prompt
    (with a cursor while typing), "out" appears at once in grey, "ok" green, "err" red, "note" amber.
    Long lines wrap. Returns the y after the last visible line."""
    lh = lh or int(size * 1.45)
    x, y = area[0] + pad, area[1] + pad
    maxw = area[2] - area[0] - 2 * pad
    pw = c.textw(prompt, size, "mono")
    cols = {"out": TERM_FG, "ok": GREEN, "err": (248, 113, 113), "note": AMBER, "cmd": WHITE}
    for st, text, kind in lines:
        if t < st:
            break
        if kind == "cmd":
            n = int(max(0.0, t - st) * cps)
            rows = wrap(text[:n], size, "mono", maxw - pw) or [""]
            c.text((x, y), prompt, size, "mono", (110, 170, 255), a)
            for row in rows:
                c.text((x + pw, y), row, size, "mono", WHITE, a)
                y += lh
            if n < len(text) + 12 and int(t * 2.5) % 2 == 0:
                cx = x + pw + c.textw(rows[-1], size, "mono") + 4
                c.d.rectangle([cx, y - lh + 4, cx + size * 0.55, y - lh + size + 6], fill=rgba(WHITE, a * 0.85))
        else:
            for row in wrap(text, size, "mono", maxw) or [""]:
                c.text((x, y), row, size, "mono", cols.get(kind, TERM_FG), a)
                y += lh
        if y > area[3] - lh:
            break
    return y


# ---------------------------------------------------------------- controls
def button(c, b, label, a=1.0, primary=True, size=22, col=WBLUE, r=6):
    c.box(b, a, fill=col if primary else (251, 251, 252), outline=col if primary else (190, 194, 202), r=r, width=1)
    c.text(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), label, size, "semibold", PAPER if primary else INK, a, anchor="mm")


def field(c, b, label, value, a=1.0, size=22, focus=False, password=False):
    """Text input with an optional label above it; password=True shows dots."""
    if label:
        c.text((b[0], b[1] - 30), label, 18, "semibold", GRAYT, a)
    c.box(b, a, fill=PAPER, outline=WBLUE if focus else (176, 182, 192), r=4, width=2 if focus else 1)
    shown = "●" * len(value) if password else value
    c.text((b[0] + 14, (b[1] + b[3]) / 2), shown, size, "regular", INK, a, anchor="lm")


def toggle(c, x, y, on, a=1.0):
    col = WBLUE if on else (150, 150, 150)
    c.box([x, y, x + 48, y + 24], a, fill=col if on else PAPER, outline=col, r=12, width=2)
    c.circle(x + 34 if on else x + 14, y + 12, 7, fill=PAPER if on else col, a=a)


def checkbox(c, x, y, on, label, a=1.0, size=21):
    c.box([x, y, x + 26, y + 26], a, fill=WBLUE if on else PAPER, outline=WBLUE if on else (150, 150, 150), r=4, width=2)
    if on:
        E.ic_check(c, x + 13, y + 13, 22, PAPER, a)
    c.text((x + 40, y + 13), label, size, "regular", INK, a, anchor="lm")


def listbox(c, x, y, w, items, sel, a=1.0, row=46, size=21):
    """Vertical list with one selected row; returns the selected row's box."""
    for k, it in enumerate(items):
        yy = y + k * row
        if k == sel:
            c.box([x, yy, x + w, yy + row - 6], a, fill=WBLUE, outline=None, r=4)
        c.text((x + 16, yy + (row - 6) / 2), it, size, "regular", PAPER if k == sel else INK, a, anchor="lm")
    return [x, y + sel * row, x + w, y + sel * row + row - 6]


def progress(c, b, p, a=1.0, col=WBLUE):
    c.box(b, a, fill=(225, 229, 235), outline=None, r=int((b[3] - b[1]) / 2))
    if p > 0.01:
        c.box([b[0], b[1], b[0] + (b[2] - b[0]) * min(1, p), b[3]], a, fill=col, outline=None, r=int((b[3] - b[1]) / 2))


def app_tile(c, cx, cy, s, col, a=1.0, glyph="person"):
    """Neutral app icon: coloured rounded square with a white engine icon."""
    c.box([cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2], a, fill=col, outline=None, r=int(s * 0.22))
    icon(glyph, c, cx, cy, s * 0.55, PAPER, a)


# ---------------------------------------------------------------- guidance overlays
def highlight(c, b, t, start, col=AMBER, a=1.0, pad=8, r=12):
    """Pulsing outline around the thing to click, from `start`."""
    p = appear(t, start, 0.4) * a
    if p <= 0.02:
        return
    pulse = 0.5 + 0.5 * math.sin((t - start) * 5)
    e = pad + 5 * pulse
    c.d.rounded_rectangle([b[0] - e, b[1] - e, b[2] + e, b[3] + e], radius=r,
                          outline=rgba(col, p * (0.65 + 0.35 * pulse)), width=4)


def tap(c, x, y, t, start):
    """A finger/click approaching and a ripple at `start`."""
    pre = prog(t, start - 0.6, 0.6)
    if 0 < pre < 1:
        c.circle(x, y, 20, fill=(255, 255, 255), a=0.45 * pre)
        c.circle(x, y, 20, outline=INK, a=0.5 * pre, width=2)
    u = (t - start) / 0.8
    if 0 <= u <= 1:
        c.circle(x, y, 16 + 50 * ease_out(u), outline=AMBER, a=1 - u, width=5)
        c.circle(x, y, 16, fill=AMBER, a=0.7 * (1 - u))


def tag(c, cx, y, s, a=1.0, col=AMBER, size=22):
    """Dark pill under an on-screen button: its translation or a short hint."""
    if a > 0.02 and E.tr(s):
        pill(c, cx, y, s, size, col, a, center=True, fill=(20, 26, 40))


def step_tracker(c, t, steps, current, x_right=1830, y=58, done_mark="✓"):
    """Pills at the top right: done steps green with ✓, the current one highlighted.
    steps = ["Password", "Phone", "Laptop"], current = 1-based index (0 hides it)."""
    if not current:
        return
    a = appear(t, 0.0, 0.5)
    x = x_right
    for k, name in list(enumerate(steps, 1))[::-1]:
        col = GREEN if k < current else ACCENT if k == current else DIM
        label = (done_mark + " " if k < current else f"{k}  ") + E.tr(name)
        w = c.textw(label, 20, "semibold") + 28
        pill(c, x - w, y, label, 20, col, a, fill=mix(col, CARD, 0.85) if k == current else (16, 22, 36))
        x -= w + 12


def caption_steps(c, t, items, x=1060, y=300, gap=150, w=720):
    """Numbered instructions beside a device: items = [(start, text, hint), ...]; the current
    one is framed, finished ones get a check."""
    for k, (st, text, hint) in enumerate(items):
        a = appear(t, st - 0.2, 0.5)
        nxt = items[k + 1][0] if k + 1 < len(items) else 1e9
        active = st <= t < nxt
        col = ACCENT if active else (GREEN if t >= nxt else DIM)
        yy = y + k * gap
        base = 0.35 + 0.65 * a
        c.circle(x + 26, yy + 26, 26, fill=mix(col, CARD, 0.8), outline=col, a=base, width=3)
        if t >= nxt:
            icon("check", c, x + 26, yy + 26, 30, GREEN, base)
        else:
            c.text((x + 26, yy + 26), str(k + 1), 24, "bold", col, base, anchor="mm")
        c.text((x + 74, yy + 6), text, 30, "semibold", WHITE if active else MUTED, base)
        if hint:
            c.text((x + 74, yy + 48), hint, 22, "regular", AMBER if active else DIM, base)
        if active:
            c.d.rounded_rectangle([x - 18, yy - 14, x + w, yy + 96], radius=16, outline=rgba(ACCENT, 0.5 * a), width=2)


# ---------------------------------------------------------------- extra icons (registered in the engine)
def ic_phone(c, cx, cy, s, col, a=1.0):
    c.box([cx - s * 0.28, cy - s * 0.48, cx + s * 0.28, cy + s * 0.48], a, fill=None, outline=col, r=int(s * 0.1),
          width=max(2, int(s / 14)))
    c.circle(cx, cy + s * 0.36, s * 0.04, fill=col, a=a)


def ic_wifi(c, cx, cy, s, col, a=1.0):
    w = max(2, int(s / 12))
    for k in range(3):
        r = s * (0.18 + 0.17 * k)
        c.d.arc([cx - r, cy + s * 0.3 - r, cx + r, cy + s * 0.3 + r], 225, 315, fill=rgba(col, a), width=w)
    c.circle(cx, cy + s * 0.3, s * 0.06, fill=col, a=a)


def ic_power(c, cx, cy, s, col, a=1.0):
    w = max(3, int(s / 10))
    r = s * 0.36
    c.d.arc([cx - r, cy - r, cx + r, cy + r], -60, 240, fill=rgba(col, a), width=w)
    c.line([(cx, cy - s * 0.48), (cx, cy - s * 0.05)], col, a, w)


def ic_plug(c, cx, cy, s, col, a=1.0):
    w = max(2, int(s / 12))
    c.box([cx - s * 0.25, cy - s * 0.15, cx + s * 0.25, cy + s * 0.2], a, fill=None, outline=col, r=int(s * 0.08), width=w)
    c.line([(cx - s * 0.12, cy - s * 0.15), (cx - s * 0.12, cy - s * 0.42)], col, a, w)
    c.line([(cx + s * 0.12, cy - s * 0.15), (cx + s * 0.12, cy - s * 0.42)], col, a, w)
    c.line([(cx, cy + s * 0.2), (cx, cy + s * 0.48)], col, a, w)


def ic_drive(c, cx, cy, s, col, a=1.0):
    w = max(2, int(s / 14))
    c.box([cx - s * 0.45, cy - s * 0.2, cx + s * 0.45, cy + s * 0.2], a, fill=None, outline=col, r=int(s * 0.06), width=w)
    c.circle(cx + s * 0.3, cy, s * 0.05, fill=GREEN, a=a)


def ic_shield(c, cx, cy, s, col, a=1.0):
    if a <= 0.02:
        return
    pts = [(cx, cy - s / 2), (cx + s * 0.42, cy - s * 0.32), (cx + s * 0.38, cy + s * 0.1),
           (cx, cy + s / 2), (cx - s * 0.38, cy + s * 0.1), (cx - s * 0.42, cy - s * 0.32)]
    c.d.polygon(pts, outline=rgba(col, a), width=max(2, int(s / 14)))


def ic_laptop(c, cx, cy, s, col, a=1.0):
    w = max(2, int(s / 14))
    c.box([cx - s * 0.4, cy - s * 0.3, cx + s * 0.4, cy + s * 0.18], a, fill=None, outline=col, r=int(s * 0.05), width=w)
    c.line([(cx - s * 0.5, cy + s * 0.28), (cx + s * 0.5, cy + s * 0.28)], col, a, w + 1)


for _n, _f in {"phone": ic_phone, "wifi": ic_wifi, "power": ic_power, "plug": ic_plug, "drive": ic_drive,
               "shield": ic_shield, "laptop": ic_laptop}.items():
    E.ICONS[_n] = E._recorded(_n, _f)
    globals()[_f.__name__] = E.ICONS[_n]
