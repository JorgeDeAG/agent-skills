"""
engine.py - Procedural explainer-video engine (MoviePy 2.2 + Pillow + numpy, no ImageMagick).

Every frame is drawn with Pillow at 1920x1080. The video code defines scenes as functions
fn(c, t, D) and a SCENE_DEFS list pairing each scene with its narration; the engine
synthesises the voice (shared cache), stretches each scene to fit it, time-warps the
animation so visual cues land on their sentence, adds camera motion, crossfades, an ambient
pad, and writes MP4 + SRT + VTT + a chapter HTML page.

See ../references/engine-api.md for the full API and ../assets/template_video.py for a starter.
"""
import json
import re
import argparse
import math
import os
import random
import sys
from functools import lru_cache

# numpy's BLAS reserves memory for every CPU core when it starts and gives up ("OpenBLAS error: Memory
# allocation still failed") when the PC is short of memory. The engine does no heavy matrix maths.
_BLAS = os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080

# ---------------------------------------------------------------- brand
# A brand is a folder with brand.json (colours, fonts, backgrounds, logo, shapes), its files and
# notes.md (tone and copy rules). Nothing in the engine is tied to one company: without a brand
# the neutral look below is used. See ../brands/README.md.
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME_DIR = os.environ.get("EXPLAINER_VIDEO_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "explainer-video")


def _config():
    """HOME_DIR/config.json: the control panel's settings (scripts/panel.py writes it,
    assets/panel.html is the panel). Format, voice, music and the neutral design live there;
    a video's own code always wins over these defaults."""
    try:
        with open(os.path.join(HOME_DIR, "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


CONFIG = _config()
NO_BRAND = ("none", "neutral", "off")


def _brand_choice():
    """(value, where it came from), first match wins: --brand on the command line, the
    EXPLAINER_VIDEO_BRAND variable (the video code may set it before importing the engine),
    a brand/ folder next to the video code, "brand" in HOME_DIR/config.json, the plugin's
    brands/default.txt. A value is "none", a brand name, or a folder path."""
    argv = sys.argv[1:]
    for k, arg in enumerate(argv):
        if arg == "--brand" and k + 1 < len(argv):
            return argv[k + 1], "--brand"
        if arg.startswith("--brand="):
            return arg.split("=", 1)[1], "--brand"
    v = os.environ.get("EXPLAINER_VIDEO_BRAND", "").strip()
    if v and v != "__BRAND__":      # an unfilled template placeholder means "not set"
        return v, "EXPLAINER_VIDEO_BRAND"
    main = getattr(sys.modules.get("__main__"), "__file__", None)
    if main:
        d = os.path.join(os.path.dirname(os.path.abspath(main)), "brand")
        if os.path.isfile(os.path.join(d, "brand.json")):
            return d, "brand/ next to the video code"
    cfg = os.path.join(HOME_DIR, "config.json")
    try:
        with open(cfg, encoding="utf-8") as f:
            v = (json.load(f).get("brand") or "").strip()
    except (OSError, ValueError, AttributeError):
        v = ""
    if v:
        return v, cfg
    try:
        with open(os.path.join(SKILL_DIR, "brands", "default.txt"), encoding="utf-8") as f:
            v = f.read().strip()
    except OSError:
        v = ""
    return v or "none", "plugin default (brands/default.txt)"


def brand_dirs():
    """Folders searched for brand names: the person's own brands first, then the plugin's."""
    return [os.path.join(HOME_DIR, "brands"), os.path.join(SKILL_DIR, "brands")]


def _brand_dir(v):
    if v.lower() in NO_BRAND:
        return None
    for d in [v] + [os.path.join(b, v) for b in brand_dirs()]:
        if os.path.isfile(os.path.join(d, "brand.json")):
            return os.path.abspath(d)
    names = sorted({n for b in brand_dirs() if os.path.isdir(b) for n in os.listdir(b)
                    if os.path.isfile(os.path.join(b, n, "brand.json"))})
    raise SystemExit(f"Brand {v!r} not found. Use 'none', a folder with brand.json, or one of: {names}")


BRAND_CHOICE, BRAND_FROM = _brand_choice()
BRAND_DIR = _brand_dir(BRAND_CHOICE)
BRAND = {}
if BRAND_DIR:
    with open(os.path.join(BRAND_DIR, "brand.json"), encoding="utf-8") as _f:
        BRAND = json.load(_f)
if not BRAND_DIR and isinstance(CONFIG.get("design"), dict):
    # The panel's design is the neutral look, customised: colours and card shape.
    _d = CONFIG["design"]
    BRAND = {"name": "panel", "colors": _d.get("colors", {}), "shape": _d.get("shape", {})}
BRAND_NAME = BRAND.get("name", "neutral")


def _page_brand_choice():
    """The HTML page can have its own brand (e.g. corporate page around a neutral video):
    --page-brand, else EXPLAINER_VIDEO_PAGE_BRAND, else the video's brand."""
    argv = sys.argv[1:]
    for k, arg in enumerate(argv):
        if arg == "--page-brand" and k + 1 < len(argv):
            return argv[k + 1], "--page-brand"
        if arg.startswith("--page-brand="):
            return arg.split("=", 1)[1], "--page-brand"
    v = os.environ.get("EXPLAINER_VIDEO_PAGE_BRAND", "").strip()
    if v and v != "__PAGE_BRAND__":
        return v, "EXPLAINER_VIDEO_PAGE_BRAND"
    return None, "same as the video"


PAGE_BRAND_CHOICE, PAGE_BRAND_FROM = _page_brand_choice()
PAGE_BRAND_DIR = BRAND_DIR if PAGE_BRAND_CHOICE is None else _brand_dir(PAGE_BRAND_CHOICE)


def brand_path(rel):
    """Absolute path of a file inside the active brand folder (None without a brand or rel)."""
    return os.path.join(BRAND_DIR, rel) if BRAND_DIR and rel else None


def _hex(v):
    v = v.lstrip("#")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def _bc(key, default):
    v = BRAND.get("colors", {}).get(key)
    return _hex(v) if v else default


# ---------------------------------------------------------------- palette (neutral defaults, brand overrides)
BG_TOP = _bc("bg_top", (11, 16, 29))
BG_BOT = _bc("bg_bot", (17, 26, 44))
CARD = _bc("card", (21, 31, 51))
CARD_HI = _bc("card_hi", (28, 41, 66))
LINE = _bc("line", (44, 61, 94))
WHITE = _bc("text", (243, 246, 252))         # main text on the dark background
MUTED = _bc("muted", (169, 183, 204))
DIM = _bc("dim", (127, 143, 169))
ACCENT = _bc("accent", (56, 189, 248))
INDIGO = _bc("accent2", (167, 139, 250))     # second accent
GREEN = _bc("success", (52, 211, 153))
AMBER = _bc("warning", (251, 191, 36))
RED = _bc("danger", (248, 113, 113))
PRIMARY = _bc("primary", ACCENT)             # the brand's own colour, for emphasis surfaces
PAPER = _bc("paper", (241, 245, 249))
INK = _bc("ink", (30, 41, 59))
GLOW1 = _bc("glow1", (18, 52, 84))           # slow background lights (neutral look)
GLOW2 = _bc("glow2", (52, 40, 96))
ACCENT_GRAD = [_hex(v) for v in BRAND.get("accent_gradient", [])] or [ACCENT, INDIGO]  # thin accent lines
# Real products keep their own colours whatever the brand (recreated screens must look real).
TEAMS = (98, 100, 167)
EXCEL = (16, 124, 65)
WORD = (43, 87, 154)

_SHAPE = BRAND.get("shape", {})
CARD_SHAPE = _SHAPE.get("cards", "round")    # "round" or "chamfer" (45-degree cut corners)
RADIUS = int(_SHAPE.get("radius", 20))       # default corner radius of c.box()
CHAMFER = int(_SHAPE.get("chamfer", 24))


# ---------------------------------------------------------------- fonts
FONT_FILES = {
    "regular": ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"],
    "semibold": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "bold": ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "mono": ["consolab.ttf", "consola.ttf", "courbd.ttf", "DejaVuSansMono-Bold.ttf"],
}
FONT_DIRS = ["", "C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/",
             "/Library/Fonts/", "/System/Library/Fonts/Supplemental/"]
BRAND_FONTS = BRAND.get("fonts", {})         # weight -> {"file": "fonts/x.ttf", "wght": 700}
try:
    from PIL import features as _features
    FONT_FEATURES = (BRAND.get("font_features") or None) if _features.check("raqm") else None
except Exception:   # noqa: BLE001
    FONT_FEATURES = None
FONT_WARNINGS = []


@lru_cache(maxsize=None)
def font(size, weight="regular"):
    spec = BRAND_FONTS.get(weight)
    if spec:
        try:
            f = ImageFont.truetype(brand_path(spec["file"]), size)
            if "wght" in spec:
                f.set_variation_by_axes([spec["wght"]])
            return f
        except (OSError, KeyError, ValueError) as e:
            FONT_WARNINGS.append(f"brand font for {weight!r} not usable ({e}); using the system font")
    for name in FONT_FILES[weight]:
        for d in FONT_DIRS:
            try:
                return ImageFont.truetype(d + name, size)
            except OSError:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------- math helpers
def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def prog(t, start, dur=0.6):
    if dur <= 0:
        return 1.0 if t >= start else 0.0
    return clamp((t - start) / dur)


def ease_out(x):
    return 1 - (1 - x) ** 3


def ease_in_out(x):
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_back(x):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def appear(t, start, dur=0.6):
    return ease_out(prog(t, start, dur))


def lerp(a, b, x):
    return a + (b - a) * x


def lerp_pt(p, q, x):
    return (lerp(p[0], q[0], x), lerp(p[1], q[1], x))


def bezier(p0, p1, p2, u):
    return lerp_pt(lerp_pt(p0, p1, u), lerp_pt(p1, p2, u), u)


def mix(c1, c2, x):
    return tuple(int(lerp(a, b, clamp(x))) for a, b in zip(c1, c2))


def rgba(col, a=1.0):
    return (int(col[0]), int(col[1]), int(col[2]), int(255 * clamp(a)))


# ---------------------------------------------------------------- on-screen translation
_TR = {}


def translate(table):
    """Translate on-screen text at draw time: {source text: translated text}. A value of ""
    hides that text. Lets one video's code produce several languages (see language())."""
    _TR.update(table)


UNTRANSLATED = set()


def tr(s):
    if not s:
        return s
    if (_TR and Canvas.LINT is not None and s not in _TR and _needs_tr(s)
            and not any(s.lower() in v.lower() or v.lower() in s.lower() for v in _TR.values() if v)):
        # (skips wrapped lines, upper-cased headers and labels built around a translation)
        UNTRANSLATED.add(s)
    return _TR.get(s, s)


def _needs_tr(s):
    """Text worth translating: has letters and is not a URL, path, email, code or number."""
    if not any(ch.isalpha() for ch in s) or len(s) < 2:
        return False
    core = s.rstrip(".!?:…")
    if " " not in core and any(ch in core for ch in "./@\\_:"):
        return False
    return True


def typed(s, t, start, cps=40):
    s = _TR.get(s, s)       # typed text is often sample data (a name, a password): not checked
    n = int(max(0.0, t - start) * cps)
    return s[:n]


# Segoe UI lacks a few symbols that tutorials need; they are drawn with Segoe UI Symbol.
SYM = set("✓✗↺▾⋮")
_sym_cache = {}


def _symfont(size):
    if size not in _sym_cache:
        try:
            _sym_cache[size] = ImageFont.truetype("C:/Windows/Fonts/seguisym.ttf", size)
        except OSError:
            _sym_cache[size] = font(size, "bold")
    return _sym_cache[size]


def _segments(s, size, weight):
    segs, cur, cur_sym = [], "", None
    for ch in s:
        is_sym = ch in SYM
        if cur and is_sym != cur_sym:
            segs.append((cur, cur_sym))
            cur = ""
        cur += ch
        cur_sym = is_sym
    if cur:
        segs.append((cur, cur_sym))
    return [(txt, _symfont(size) if sym else font(size, weight)) for txt, sym in segs]


def wrap(s, size, weight, maxw):
    f = font(size, weight)
    lines, cur = [], ""
    for word in s.split():
        test = (cur + " " + word).strip()
        if f.getlength(test, features=FONT_FEATURES) <= maxw or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def fit(s, size, weight, maxw):
    f = font(size, weight)
    if f.getlength(s, features=FONT_FEATURES) <= maxw:
        return s
    while s and f.getlength(s + "…", features=FONT_FEATURES) > maxw:
        s = s[:-1]
    return s + "…"


# ---------------------------------------------------------------- canvas
class Canvas:
    LINT = None     # list that records drawn texts and boxes while lint() runs

    def __init__(self, img):
        self.img = img
        self.d = ImageDraw.Draw(img, "RGBA")

    def text(self, xy, s, size, weight="regular", color=WHITE, a=1.0, anchor="la"):
        s = tr(s)
        if a <= 0.02 or not s:
            return
        if any(ch in SYM for ch in s):
            segs = _segments(s, size, weight)
            total = sum(f.getlength(txt) for txt, f in segs)
            x = xy[0] - {"l": 0, "m": total / 2, "r": total}[anchor[0]]
            x0 = x
            for txt, f in segs:
                self.d.text((x, xy[1]), txt, font=f, fill=rgba(color, a), anchor="l" + anchor[1])
                x += f.getlength(txt)
            if Canvas.LINT is not None and a > 0.6:
                bb = self.d.textbbox((x0, xy[1]), s, font=font(size, weight), anchor="l" + anchor[1])
                Canvas.LINT.append(("text", (x0, bb[1], x0 + total, bb[3]), s, size))
            return
        self.d.text((xy[0], xy[1]), s, font=font(size, weight), fill=rgba(color, a), anchor=anchor,
                    features=FONT_FEATURES)
        if Canvas.LINT is not None and a > 0.6:
            Canvas.LINT.append(("text", self.d.textbbox((xy[0], xy[1]), s, font=font(size, weight), anchor=anchor,
                                                        features=FONT_FEATURES), s, size))

    def textw(self, s, size, weight="regular"):
        s = tr(s)
        if any(ch in SYM for ch in s):
            return sum(f.getlength(txt) for txt, f in _segments(s, size, weight))
        return font(size, weight).getlength(s, features=FONT_FEATURES)

    def para(self, x, y, s, size, weight, color, a, maxw, lh=None):
        s = tr(s)
        lh = lh or int(size * 1.38)
        for line in wrap(s, size, weight, maxw):
            self.text((x, y), line, size, weight, color, a)
            y += lh
        return y

    def para_c(self, cx, y, s, size, weight, color, a, maxw, lh=None):
        s = tr(s)
        lh = lh or int(size * 1.38)
        for line in wrap(s, size, weight, maxw):
            self.text((cx, y), line, size, weight, color, a, anchor="ma")
            y += lh
        return y

    def box(self, b, a=1.0, fill=CARD, outline=LINE, r=None, width=2):
        """Card. Without r it takes the brand's card shape (rounded with RADIUS, or chamfered:
        top-left and bottom-right corners cut at 45 degrees); an explicit r always rounds."""
        if a <= 0.02 or b[2] <= b[0] or b[3] <= b[1]:
            return
        fc = rgba(fill, a) if fill else None
        oc = rgba(outline, a) if outline else None
        if r is None and CARD_SHAPE == "chamfer":
            k = min(CHAMFER, (b[2] - b[0]) / 4, (b[3] - b[1]) / 4)
            x0, y0, x1, y1 = b
            pts = [(x0 + k, y0), (x1, y0), (x1, y1 - k), (x1 - k, y1), (x0, y1), (x0, y0 + k)]
            self.d.polygon(pts, fill=fc, outline=oc, width=width if oc else 0)
        else:
            self.d.rounded_rectangle(b, radius=RADIUS if r is None else r, fill=fc, outline=oc, width=width)
        if Canvas.LINT is not None and a > 0.6 and (b[2] - b[0]) > 40 and (b[3] - b[1]) > 30:
            Canvas.LINT.append(("box", tuple(b), None, None))

    def circle(self, cx, cy, r, fill=None, outline=None, a=1.0, width=3):
        if a <= 0.02 or r <= 0.5:
            return
        self.d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rgba(fill, a) if fill else None,
                       outline=rgba(outline, a) if outline else None, width=width)

    def line(self, pts, color, a=1.0, width=3):
        if a <= 0.02:
            return
        self.d.line(pts, fill=rgba(color, a), width=int(width), joint="curve")


# ---------------------------------------------------------------- glow
@lru_cache(maxsize=None)
def _glow_mask(r, level):
    yy, xx = np.mgrid[-r:r, -r:r]
    d = np.sqrt(xx * xx + yy * yy) / r
    m = np.clip(1 - d, 0, 1) ** 2.2 * (255 * 0.6 * level / 12)
    return Image.fromarray(m.astype(np.uint8))


@lru_cache(maxsize=None)
def _solid(col, w, h):
    return Image.new("RGB", (w, h), col)


def glow(img, cx, cy, r, col, a=1.0):
    lv = int(round(clamp(a) * 12))
    if lv <= 0:
        return
    r = int(r)
    img.paste(_solid(col, 2 * r, 2 * r), (int(cx - r), int(cy - r)), _glow_mask(r, lv))


def dark(col, f=0.45):
    return tuple(int(v * f) for v in col)


# ---------------------------------------------------------------- background
_BG = None
_rng = random.Random(7)
PARTICLES = [(_rng.uniform(0, W), _rng.uniform(0, H), _rng.uniform(1, 2.6),
              _rng.uniform(-8, 8), _rng.uniform(6, 22), _rng.uniform(0, 6.28)) for _ in range(80)]


_BGOPT = BRAND.get("background", {})
BG_GLOW = _BGOPT.get("glow", not _BGOPT.get("image"))
BG_PARTICLES = _BGOPT.get("particles", not _BGOPT.get("image"))
BG_GRID = _BGOPT.get("grid", not _BGOPT.get("image"))
_COVER = {}


def brand_image(key, w=W, h=H):
    """A brand background ("image", "chapter", "closing"...) scaled to cover w x h, or None."""
    if (key, w, h) not in _COVER:
        p = brand_path(_BGOPT.get(key))
        im = None
        if p and os.path.isfile(p):
            src = Image.open(p).convert("RGB")
            s = max(w / src.width, h / src.height)
            src = src.resize((max(w, round(src.width * s)), max(h, round(src.height * s))), Image.LANCZOS)
            x, y = (src.width - w) // 2, (src.height - h) // 2
            im = src.crop((x, y, x + w, y + h))
        _COVER[(key, w, h)] = im
    return _COVER[(key, w, h)]


def _bg_base():
    global _BG
    if _BG is None and brand_image("image") is not None:
        _BG = brand_image("image")
    if _BG is None:
        y = np.linspace(0, 1, H)[:, None]
        x = np.linspace(0, 1, W)[None, :]
        g = y * 0.75 + x * 0.25
        arr = np.zeros((H, W, 3), np.float32)
        for k in range(3):
            arr[..., k] = BG_TOP[k] + (BG_BOT[k] - BG_TOP[k]) * g
        img = Image.fromarray(arr.astype(np.uint8))
        d = ImageDraw.Draw(img, "RGBA")
        if BG_GRID:
            for gx in range(0, W, 80):
                d.line([(gx, 0), (gx, H)], fill=(148, 163, 184, 9))
            for gy in range(0, H, 80):
                d.line([(0, gy), (W, gy)], fill=(148, 163, 184, 9))
        _BG = img
    return _BG


def background(gt):
    img = _bg_base().copy()
    if BG_GLOW:
        glow(img, 1450 + 120 * math.sin(gt * 0.21), 260 + 80 * math.cos(gt * 0.17), 560, GLOW1, 1.0)
        glow(img, 380 + 140 * math.cos(gt * 0.15), 880 + 60 * math.sin(gt * 0.23), 520, GLOW2, 1.0)
    if BG_PARTICLES:
        d = ImageDraw.Draw(img, "RGBA")
        for x, y, r, vx, vy, ph in PARTICLES:
            px = (x + vx * gt) % W
            py = (y - vy * gt) % H
            al = int(40 + 50 * (0.5 + 0.5 * math.sin(gt * 1.3 + ph)))
            d.ellipse([px - r, py - r, px + r, py + r], fill=(148, 197, 255, al))
    return img


# ---------------------------------------------------------------- brand logo and lines
_LOGOOPT = BRAND.get("logo", {})
_LOGO = {}


def logo_image(height, variant="on_dark"):
    """The brand logo ("on_dark" or "on_light" file in brand.json) at a given height, RGBA, or None."""
    if (height, variant) not in _LOGO:
        p = brand_path(_LOGOOPT.get(variant))
        im = None
        if p and os.path.isfile(p):
            src = Image.open(p).convert("RGBA")
            im = src.resize((max(1, round(src.width * height / src.height)), int(height)), Image.LANCZOS)
        _LOGO[(height, variant)] = im
    return _LOGO[(height, variant)]


def draw_logo(img, x, y, height, a=1.0, variant="on_dark"):
    """Paste the brand logo with its top-left corner at (x, y). Returns its box, or None."""
    im = logo_image(int(height), variant)
    if im is None or a <= 0.02:
        return None
    mask = im.getchannel("A")
    if a < 0.99:
        mask = mask.point([int(i * clamp(a)) for i in range(256)])
    img.paste(im, (int(x), int(y)), mask)
    return (x, y, x + im.width, y + im.height)


def scene_logo_box():
    """Where content scenes carry the small logo (brand.json logo.scenes), as a box, or None."""
    corner = _LOGOOPT.get("scenes")
    h = int(_LOGOOPT.get("scene_height", 34))
    im = logo_image(h)
    if not corner or im is None:
        return None
    x = 120 if corner.endswith("left") else W - 120 - im.width
    y = 66 if corner.startswith("top") else H - 66 - h      # clear of the NORMAL letterbox bars (48 px)
    return (x, y, x + im.width, y + h)


def scene_logo(img):
    b = scene_logo_box()
    if b:
        draw_logo(img, b[0], b[1], b[3] - b[1], float(_LOGOOPT.get("scene_opacity", 0.9)))


def accent_bar(c, b, a=1.0, col=None):
    """Horizontal rule: the brand's accent gradient (brand.json accent_gradient) or a solid colour."""
    if a <= 0.02 or b[2] - b[0] < 1:
        return
    if col is not None or len(ACCENT_GRAD) < 2:
        c.d.rounded_rectangle(b, radius=min(3, (b[3] - b[1]) / 2), fill=rgba(col or ACCENT, a))
        return
    n = len(ACCENT_GRAD) - 1
    x0, x1 = int(b[0]), int(b[2])
    for x in range(x0, x1):
        u = (x - x0) / max(1, x1 - x0 - 1) * n
        k = min(int(u), n - 1)
        c.d.line([(x, b[1]), (x, b[3])], fill=rgba(mix(ACCENT_GRAD[k], ACCENT_GRAD[k + 1], u - k), a))


# ---------------------------------------------------------------- icons
def lw(s):
    return max(2, int(round(s / 16)))


def ic_envelope(c, cx, cy, s, col, a=1.0, fill=None):
    w, h = s, s * 0.68
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    c.box([x0, y0, x1, y1], a, fill=fill, outline=col, r=max(2, int(s * 0.08)), width=lw(s))
    c.line([(x0 + lw(s), y0 + lw(s)), (cx, cy + h * 0.1), (x1 - lw(s), y0 + lw(s))], col, a, lw(s))


def ic_doc(c, cx, cy, s, col, a=1.0, fill=None, lines=True):
    h, w = s, s * 0.78
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    f = h * 0.24
    if a <= 0.02:
        return
    c.d.polygon([(x0, y0), (x1 - f, y0), (x1, y0 + f), (x1, y1), (x0, y1)],
                fill=rgba(fill, a) if fill else None, outline=rgba(col, a), width=lw(s))
    c.line([(x1 - f, y0), (x1 - f, y0 + f), (x1, y0 + f)], col, a, lw(s))
    if lines:
        for k in range(3):
            yy = y0 + h * (0.45 + 0.15 * k)
            c.line([(x0 + w * 0.2, yy), (x1 - w * (0.2 if k < 2 else 0.4), yy)], col, a, lw(s))


def ic_gear(c, cx, cy, s, col, a=1.0, ang=0.0, hole=CARD):
    if a <= 0.02:
        return
    r = s / 2
    pts = []
    n = 10
    for k in range(n * 4):
        th = ang + k * 2 * math.pi / (n * 4)
        rr = r if (k % 4) in (1, 2) else r * 0.76
        pts.append((cx + rr * math.cos(th), cy + rr * math.sin(th)))
    c.d.polygon(pts, fill=rgba(col, a))
    c.circle(cx, cy, r * 0.32, fill=hole, a=a)


def ic_person(c, cx, cy, s, col, a=1.0):
    if a <= 0.02:
        return
    c.d.ellipse([cx - s * 0.2, cy - s * 0.5, cx + s * 0.2, cy - s * 0.1], fill=rgba(col, a))
    c.d.pieslice([cx - s * 0.38, cy - s * 0.02, cx + s * 0.38, cy + s * 0.74], 180, 360, fill=rgba(col, a))


def ic_check(c, cx, cy, s, col, a=1.0, p=1.0, width=None):
    w = width or max(3, int(s / 7))
    A = (cx - s * 0.34, cy + s * 0.02)
    B = (cx - s * 0.1, cy + s * 0.26)
    D = (cx + s * 0.36, cy - s * 0.26)
    l1, l2 = math.dist(A, B), math.dist(B, D)
    L = (l1 + l2) * clamp(p)
    if L <= 0:
        return
    if L <= l1:
        c.line([A, lerp_pt(A, B, L / l1)], col, a, w)
    else:
        c.line([A, B, lerp_pt(B, D, (L - l1) / l2)], col, a, w)


def ic_cross(c, cx, cy, s, col, a=1.0, p=1.0, width=None):
    w = width or max(3, int(s / 7))
    r = s * 0.28
    p1, p2 = clamp(p * 2), clamp(p * 2 - 1)
    if p1 > 0:
        c.line([(cx - r, cy - r), lerp_pt((cx - r, cy - r), (cx + r, cy + r), p1)], col, a, w)
    if p2 > 0:
        c.line([(cx + r, cy - r), lerp_pt((cx + r, cy - r), (cx - r, cy + r), p2)], col, a, w)


def ic_db(c, cx, cy, s, col, a=1.0):
    w, h, eh = s * 0.8, s, s * 0.26
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    if a <= 0.02:
        return
    c.d.ellipse([x0, y0, x1, y0 + eh], outline=rgba(col, a), width=lw(s))
    c.line([(x0, y0 + eh / 2), (x0, y1 - eh / 2)], col, a, lw(s))
    c.line([(x1, y0 + eh / 2), (x1, y1 - eh / 2)], col, a, lw(s))
    for yy in (y0 + h * 0.4, y0 + h * 0.68):
        c.d.arc([x0, yy - eh / 2, x1, yy + eh / 2], 0, 180, fill=rgba(col, a), width=lw(s))
    c.d.arc([x0, y1 - eh, x1, y1], 0, 180, fill=rgba(col, a), width=lw(s))


def ic_folder(c, cx, cy, s, col, a=1.0, fill=None):
    w, h = s, s * 0.74
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    if a <= 0.02:
        return
    c.d.polygon([(x0, y0), (x0 + w * 0.38, y0), (x0 + w * 0.46, y0 + h * 0.14), (x1, y0 + h * 0.14),
                 (x1, y1), (x0, y1)], fill=rgba(fill, a) if fill else None, outline=rgba(col, a), width=lw(s))
    c.line([(x0, y0 + h * 0.3), (x1, y0 + h * 0.3)], col, a, lw(s))


def ic_clock(c, cx, cy, s, col, a=1.0, ang=0.0):
    r = s / 2
    c.circle(cx, cy, r, outline=col, a=a, width=lw(s))
    c.line([(cx, cy), (cx + r * 0.7 * math.cos(ang - math.pi / 2), cy + r * 0.7 * math.sin(ang - math.pi / 2))], col, a, lw(s))
    h = ang / 12 + 1.2
    c.line([(cx, cy), (cx + r * 0.45 * math.cos(h - math.pi / 2), cy + r * 0.45 * math.sin(h - math.pi / 2))], col, a, lw(s))


def ic_lock(c, cx, cy, s, col, a=1.0):
    w, h = s * 0.7, s * 0.5
    c.box([cx - w / 2, cy - h * 0.1, cx + w / 2, cy + h * 0.9], a, fill=col, outline=None, r=max(2, int(s * 0.08)))
    if a > 0.02:
        c.d.arc([cx - w * 0.32, cy - h * 0.95, cx + w * 0.32, cy + h * 0.35], 180, 360, fill=rgba(col, a), width=lw(s) + 1)
    c.line([(cx - w * 0.32, cy - h * 0.3), (cx - w * 0.32, cy - h * 0.1)], col, a, lw(s) + 1)
    c.line([(cx + w * 0.32, cy - h * 0.3), (cx + w * 0.32, cy - h * 0.1)], col, a, lw(s) + 1)


def ic_server(c, cx, cy, s, col, a=1.0, t=0.0):
    w, hh = s * 0.9, s * 0.27
    for k in range(3):
        y0 = cy - s / 2 + k * (hh + s * 0.09)
        c.box([cx - w / 2, y0, cx + w / 2, y0 + hh], a, fill=None, outline=col, r=4, width=lw(s))
        on = math.sin(t * 5 + k * 1.7) > 0
        c.circle(cx + w / 2 - hh * 0.5, y0 + hh / 2, hh * 0.16, fill=GREEN if on else col, a=a)
        c.line([(cx - w / 2 + hh * 0.4, y0 + hh / 2), (cx, y0 + hh / 2)], col, a, lw(s))


def ic_calendar(c, cx, cy, s, col, a=1.0):
    w, h = s, s * 0.9
    x0, y0 = cx - w / 2, cy - h / 2
    c.box([x0, y0, x0 + w, y0 + h], a, fill=None, outline=col, r=6, width=lw(s))
    c.box([x0, y0, x0 + w, y0 + h * 0.26], a, fill=col, outline=None, r=6)
    for i in range(3):
        for j in range(2):
            px, py = x0 + w * (0.25 + 0.25 * i), y0 + h * (0.5 + 0.25 * j)
            c.d.rectangle([px - s * 0.05, py - s * 0.05, px + s * 0.05, py + s * 0.05], fill=rgba(col, a))


def ic_table(c, cx, cy, s, col, a=1.0):
    w, h = s, s * 0.8
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    c.box([x0, y0, x1, y1], a, fill=None, outline=col, r=5, width=lw(s))
    c.box([x0, y0, x1, y0 + h * 0.25], a, fill=col, outline=None, r=5)
    for k in (0.5, 0.75):
        c.line([(x0, y0 + h * k), (x1, y0 + h * k)], col, a, lw(s))
    c.line([(x0 + w * 0.35, y0), (x0 + w * 0.35, y1)], col, a, lw(s))


def ic_idcard(c, cx, cy, s, col, a=1.0, fill=None):
    w, h = s, s * 0.64
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    c.box([x0, y0, x1, y1], a, fill=fill, outline=col, r=max(3, int(s * 0.08)), width=lw(s))
    c.circle(x0 + w * 0.28, cy - h * 0.05, h * 0.2, fill=col, a=a)
    c.line([(x0 + w * 0.52, cy - h * 0.15), (x1 - w * 0.12, cy - h * 0.15)], col, a, lw(s))
    c.line([(x0 + w * 0.52, cy + h * 0.12), (x1 - w * 0.22, cy + h * 0.12)], col, a, lw(s))


def ic_search(c, cx, cy, s, col, a=1.0):
    r = s * 0.3
    c.circle(cx - s * 0.08, cy - s * 0.08, r, outline=col, a=a, width=lw(s) + 1)
    c.line([(cx + s * 0.13, cy + s * 0.13), (cx + s * 0.4, cy + s * 0.4)], col, a, lw(s) + 2)


def ic_ticket(c, cx, cy, s, col, a=1.0):
    w, h = s, s * 0.62
    c.box([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], a, fill=None, outline=col, r=max(3, int(s * 0.1)), width=lw(s))
    c.text((cx, cy), "#", int(s * 0.45), "bold", col, a, anchor="mm")


ICONS = {
    "envelope": ic_envelope, "doc": ic_doc, "gear": ic_gear, "person": ic_person, "check": ic_check,
    "cross": ic_cross, "db": ic_db, "folder": ic_folder, "clock": ic_clock, "lock": ic_lock,
    "server": ic_server, "calendar": ic_calendar, "table": ic_table, "idcard": ic_idcard,
    "search": ic_search, "ticket": ic_ticket,
}


def icon(name, c, cx, cy, s, col, a=1.0, **kw):
    ICONS[name](c, cx, cy, s, col, a, **kw)


# ---------------------------------------------------------------- widgets
OVERLINE_TRACKING = float(BRAND.get("overline_tracking", 0))   # em, for the upper-case kicker


def header(c, t, kicker, title, color=ACCENT):
    a = appear(t, 0.05, 0.5)
    k, y = tr(kicker).upper(), 78 + (1 - a) * 16
    sp = OVERLINE_TRACKING * 24
    if sp > 0.5 and not any(ch in SYM for ch in k):
        x, f = 120, font(24, "semibold")
        for ch in k:
            c.text((x, y), ch, 24, "semibold", color, a)
            x += f.getlength(ch) + sp
    else:
        c.text((120, y), k, 24, "semibold", color, a)
    a2 = appear(t, 0.18, 0.6)
    c.text((120, 112 + (1 - a2) * 26), title, 56, "bold", WHITE, a2)
    w = ease_out(prog(t, 0.4, 0.8)) * 140
    accent_bar(c, [120, 200, 120 + w, 206], 1, None if color == ACCENT else color)


def pill(c, x, y, s, size, col, a=1.0, fill=None, weight="semibold", center=False, pad=14, h=None, text_col=None):
    tw = c.textw(s, size, weight)
    h = h or size + 16
    if center:
        x = x - (tw + 2 * pad) / 2
    c.box([x, y, x + tw + 2 * pad, y + h], a, fill=fill or mix(col, CARD, 0.82), outline=col, r=int(h / 2), width=2)
    c.text((x + pad, y + h / 2), s, size, weight, text_col or col, a, anchor="lm")
    return x + tw + 2 * pad


def spinner(c, cx, cy, r, t, col, a=1.0):
    if a <= 0.02:
        return
    st = (t * 540) % 360
    c.d.arc([cx - r, cy - r, cx + r, cy + r], st, st + 270, fill=rgba(col, a), width=4)


def dashed(c, p0, p1, col, a=1.0, width=2, dash=12, gap=10, offset=0.0):
    L = math.dist(p0, p1)
    if L < 1 or a <= 0.02:
        return
    pos = -(offset % (dash + gap))
    while pos < L:
        s0, s1 = max(pos, 0), min(pos + dash, L)
        if s1 > s0:
            c.line([lerp_pt(p0, p1, s0 / L), lerp_pt(p0, p1, s1 / L)], col, a, width)
        pos += dash + gap


def flow_dots(c, p0, p1, t, col, a=1.0, n=3, speed=0.45, r=5):
    for k in range(n):
        u = (t * speed + k / n) % 1
        p = lerp_pt(p0, p1, u)
        c.circle(p[0], p[1], r, fill=col, a=a * math.sin(u * math.pi))


def cursor(c, x, y, a=1.0, s=34):
    if a <= 0.02:
        return
    pts = [(x, y), (x, y + s), (x + s * 0.28, y + s * 0.74), (x + s * 0.5, y + s * 1.1),
           (x + s * 0.64, y + s * 1.03), (x + s * 0.42, y + s * 0.68), (x + s * 0.76, y + s * 0.68)]
    c.d.polygon(pts, fill=rgba(WHITE, a), outline=rgba((0, 0, 0), a))


@lru_cache(maxsize=None)
def _stamp_mask(text):
    f = font(80, "bold")
    w = int(f.getlength(text) + 90)
    h = 140
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([5, 5, w - 6, h - 6], radius=18, outline=255, width=9)
    d.text((w / 2, h / 2), text, font=f, fill=255, anchor="mm")
    return im.rotate(10, expand=True, resample=Image.BICUBIC)


def stamp(img, cx, cy, text, col, scale=1.0, a=1.0):
    if a <= 0.02:
        return
    m = _stamp_mask(tr(text))
    if abs(scale - 1) > 0.01:
        m = m.resize((max(1, int(m.width * scale)), max(1, int(m.height * scale))), Image.BILINEAR)
    m = m.point([int(i * clamp(a) * 0.92) for i in range(256)])
    img.paste(_solid(col, m.width, m.height), (int(cx - m.width / 2), int(cy - m.height / 2)), m)



# ---------------------------------------------------------------- cinematic pieces
_rain_rng = random.Random(11)
RAIN = [(_rain_rng.uniform(80, W - 80), _rain_rng.uniform(0, 1), _rain_rng.uniform(0.2, 1.0),
         _rain_rng.choice(["envelope", "envelope", "doc", "idcard"])) for _ in range(46)]


def tracked(c, cx, y, s, size, weight, col, a, spacing):
    s = _TR.get(s, s)
    f = font(size, weight)
    total = sum(f.getlength(ch) for ch in s) + spacing * (len(s) - 1)
    x = cx - total / 2
    for ch in s:
        c.text((x, y), ch, size, weight, col, a, anchor="lm")
        x += f.getlength(ch) + spacing


def chapter(num, title, sub, word="CHAPTER"):
    """Full-screen chapter card. word: "CHAPTER", "CAPÍTULO", "ГЛАВА"..."""
    def fn(c, t, D):
        bg = brand_image("chapter")
        if bg is not None:          # the brand's section background, with its logo
            c.img.paste(bg, (0, 0))
            draw_logo(c.img, 120, 170, 46, appear(t, 0.2, 0.8))
        else:
            c.d.rectangle([0, 0, W, H], fill=(0, 0, 0, 215))
            sx = lerp(-300, W + 300, ease_in_out(prog(t, 0.2, D - 0.4)))
            glow(c.img, sx, 520, 420, (18, 64, 100), 0.9)
        a = appear(t, 0.3, 0.8)
        tracked(c, 960, 430, _TR.get(word, word) + " " + num, 26, "semibold", ACCENT, a, lerp(22, 12, a))
        p = ease_out(prog(t, 0.6, 1.8))
        tracked(c, 960, 530, tr(title), 92, "bold", WHITE, appear(t, 0.6, 1.0), lerp(26, 3, p))
        lw_ = 620 * ease_in_out(prog(t, 1.0, 1.2))
        if lw_ > 2:
            accent_bar(c, [960 - lw_ / 2, 607, 960 + lw_ / 2, 611], 0.95)
        c.text((960, 665), sub, 30, "regular", MUTED, appear(t, 1.5, 0.8), anchor="mm")
    fn.__name__ = "chapter"
    fn.chapter_card = (str(num), title, word)     # read by _from_script to narrate the card
    return fn


_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _spoken_num(num):
    """'IV' -> '4' (a voice reads a lone 'I' as the pronoun); anything else unchanged."""
    s = str(num).strip()
    if not s or any(ch not in _ROMAN for ch in s.upper()) or s != s.upper():
        return s
    vals = [_ROMAN[ch] for ch in s]
    return str(sum(-v if k + 1 < len(vals) and v < vals[k + 1] else v for k, v in enumerate(vals)))


def chapter_sentence(fn, script=None):
    """What the voice says on a chapter card, e.g. "Capítulo 2. Tu contraseña.": the matching
    "## Capítulo 2, ..." heading of the script (so it follows the script's language), otherwise
    the card's own word and title through translate(). None if fn is not a chapter card."""
    card = getattr(fn, "chapter_card", None)
    if not card:
        return None
    num, title, word = card
    word, title = _TR.get(word, word), tr(title)
    for cnum, ctitle, _, cword in (script.chapters if script else []):
        # "## Chapter 1, ..." in the script matches a card numbered "I" (and the other way round)
        if _spoken_num(cnum).lower() == _spoken_num(num).lower() and ctitle:
            word, title = cword, ctitle
            break
    word = word[:1].upper() + word[1:].lower()
    title = title.strip()
    return f"{word} {_spoken_num(num)}. {title}" + ("" if title[-1:] in ".!?…" else ".")



# ---------------------------------------------------------------- extra widgets
OUTLOOK = (0, 120, 212)
SHAREPOINT = (3, 131, 135)


def app_icon(c, cx, cy, s, col, letter, a=1.0):
    """Rounded square with a letter, e.g. app_icon(c, x, y, 56, EXCEL, "X") for Microsoft-style app tiles."""
    c.box([cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2], a, fill=col, outline=None, r=int(s * 0.22))
    c.text((cx, cy + 1), letter, int(s * 0.6), "bold", WHITE, a, anchor="mm")


def arrow(c, p0, p1, col, a=1.0, width=4, head=16):
    if a <= 0.02:
        return
    c.line([p0, p1], col, a, width)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    for s in (2.5, -2.5):
        c.line([p1, (p1[0] + head * math.cos(ang + s), p1[1] + head * math.sin(ang + s))], col, a, width)


def chevrons(c, x, y, t, col, a=1.0, span=60):
    """Three animated '>' marching to the right, starting at x (shows 'becomes' / 'goes to')."""
    for k in range(3):
        u = (t * 1.2 + k / 3) % 1
        xx = x + u * span
        c.line([(xx, y - 15), (xx + 14, y), (xx, y + 15)], col, a * math.sin(u * math.pi), 4)


def count(t, start, n, dur=1.2):
    """Number counting up from 0 to n, starting at `start`."""
    return int(round(n * ease_out(prog(t, start, dur))))


def numdot(c, cx, cy, r, n, col, a):
    c.circle(cx, cy, r, fill=col, a=a)
    c.text((cx, cy), str(n), int(r * 1.05), "bold", BG_TOP, a, anchor="mm")


def rise(t, st, dy=30, dur=0.6):
    """(alpha, y offset) for an element that fades in while rising `dy` px."""
    a = appear(t, st, dur)
    return a, (1 - a) * dy


def ic_bell(c, cx, cy, s, col, a=1.0):
    if a <= 0.02:
        return
    c.d.pieslice([cx - s * 0.36, cy - s * 0.42, cx + s * 0.36, cy + s * 0.3], 180, 360, fill=rgba(col, a))
    c.d.rectangle([cx - s * 0.36, cy - s * 0.06, cx + s * 0.36, cy + s * 0.22], fill=rgba(col, a))
    c.d.rectangle([cx - s * 0.46, cy + s * 0.2, cx + s * 0.46, cy + s * 0.28], fill=rgba(col, a))
    c.circle(cx, cy + s * 0.38, s * 0.09, fill=col, a=a)


ICONS["bell"] = ic_bell


def _recorded(name, fn):
    """Wrap an icon so lint knows where it was drawn (icons are about s x s around cx, cy)."""
    def wrapper(c, cx, cy, s, col, a=1.0, *args, **kw):
        rec = Canvas.LINT
        if rec is not None and a > 0.6:
            rec.append(("icon", (cx - s * 0.45, cy - s * 0.45, cx + s * 0.45, cy + s * 0.45), name, None))
        Canvas.LINT = None          # the icon's own strokes and glyphs are not layout
        try:
            return fn(c, cx, cy, s, col, a, *args, **kw)
        finally:
            Canvas.LINT = rec
    wrapper.__name__ = fn.__name__
    return wrapper


for _n, _f in list(ICONS.items()):
    ICONS[_n] = _recorded(_n, _f)
    globals()[_f.__name__] = ICONS[_n]


def cold_open(lines, icons=("doc",)):
    """Cinematic opening: icons drifting in the dark and up to three centred lines.
    lines = [(start, end, text, color), ...] in animation seconds (end=99 keeps the last line until
    the scene's crossfade). Only one line is on screen at a time: a line fades out before the next
    one starts, even if its `end` is later.
    icons = 2 to 4 icon names that evoke the topic, e.g. ("envelope", "doc", "idcard") for a mailbox
    process, ("laptop", "gear", "drive") for an installation, ("person", "calendar", "check") for
    onboarding. Any name registered in ICONS works (ui.py adds phone, wifi, laptop, shield...)."""
    missing = [n for n in icons if n not in ICONS]
    if missing:
        raise ValueError(f"cold_open: unknown icon(s) {missing}; import ui for device icons, or use {sorted(ICONS)}")
    rain = sorted(((x, ph, depth, icons[k % len(icons)]) for k, (x, ph, depth, _) in enumerate(RAIN)),
                  key=lambda r: r[2])
    lines = sorted(lines, key=lambda ln: ln[0])
    OUT = 0.5   # fade-out of a line

    def windows(D):
        """(start, fade-out start, fade-out length) per line. All lines sit at the same spot, so a
        line is gone before the next one starts, and the last one before the crossfade to the next
        scene (whose title is usually centred too), whatever `end` the scene gives."""
        res = []
        for k, (st, end, _, _) in enumerate(lines):
            nxt = lines[k + 1][0] if k + 1 < len(lines) else D - TR
            out = min(end, nxt - OUT)
            dur = OUT
            if out < st:                    # lines too close: fade out over the time there is
                out, dur = st, max(nxt - st, 0.0)
            res.append((st, out, dur))
        return res

    def fn(c, t, D):
        c.d.rectangle([0, 0, W, H], fill=(0, 0, 0, 160))
        fade = appear(t, 0.0, 2.0)
        for x, ph, depth, ic in rain:
            y = ((ph + t * 0.035 * (0.5 + depth)) % 1) * (H + 240) - 120
            icon(ic, c, x + 24 * math.sin(t * 0.4 + ph * 6), y, 26 + 70 * depth, mix(DIM, ACCENT, depth * 0.7),
                 fade * (0.1 + 0.45 * depth ** 2))
        glow(c.img, 960, 540, 520, (0, 0, 0), 0.9)
        for (st, out, dur), (_, _, txt, col) in zip(windows(D), lines):
            a = appear(t, st, 0.8) * (1 - prog(t, out, dur))
            c.text((960, 540 - 14 * appear(t, st, 2.0)), txt, 50, "semibold", col, a, anchor="mm")
    fn.__name__ = "cold_open"
    return fn


def closing(line1, line2, thanks="Thank you"):
    """Closing card: two big lines and a thank-you."""
    def fn(c, t, D):
        bg = brand_image("closing")
        if bg is not None:
            c.img.paste(bg, (0, 0))
            draw_logo(c.img, 120, 170, 46, appear(t, 0.2, 0.8))
        else:
            glow(c.img, 960, 470, 420, (20, 90, 140), 0.8 + 0.2 * math.sin(t * 1.8))
        a1, a2 = appear(t, 0.3, 0.8), appear(t, 1.2, 0.8)
        c.text((960, 380 + (1 - a1) * 20), line1, 76, "bold", WHITE, a1, anchor="mm")
        c.text((960, 490 + (1 - a2) * 20), line2, 76, "bold", ACCENT, a2, anchor="mm")
        a3 = appear(t, 2.9, 0.8)
        c.text((960, 680 + (1 - a3) * 20), thanks, 60, "bold", WHITE, a3, anchor="mm")
    fn.__name__ = "closing"
    return fn


# ================================================================ voice
VOICE = dict(engine="piper", voice="en_US-ryan-high",
             settings=dict(length_scale=1.02, noise_scale=0.667, noise_w_scale=0.8), pron=[])
SR = 22050


def voice_lang(voice):
    """Language code of a voice name: 'bg-BG-KalinaNeural' -> 'bg', 'en_US-ryan-high' -> 'en'."""
    m = re.match(r"([a-z]{2,3})[-_]", voice or "")
    return m.group(1) if m else ""


def brand_pron(lang, brand_dir=None):
    """Pronunciation rules of the brand for one language: brands/<name>/pron_<lang>.json, either
    {"pattern": "spoken", ...} or [["pattern", "spoken"], ...] (patterns are regexes). [] if none."""
    d = brand_dir if brand_dir is not None else BRAND_DIR
    path = os.path.join(d, f"pron_{lang}.json") if d and lang else None
    if not path or not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    items = data.items() if isinstance(data, dict) else data
    return [(str(p), str(r)) for p, r in items]


def _pron_literal(pat):
    """The text a pattern matches, without word boundaries and escapes ('\\bCRM\\b' -> 'CRM')."""
    return re.sub(r"\\b|\\B|\^|\$", "", pat).replace("\\", "").lower()


def order_pron(rules):
    """Rules apply in order, so a rule whose text contains another rule's text must come first,
    or the shorter one would eat it. Returns the rules in a safe order (stable otherwise) and
    drops later duplicates of the same pattern."""
    out, seen = [], set()
    for p, r in rules:
        if p not in seen:
            seen.add(p)
            out.append((p, r))
    for _ in range(len(out) * len(out) + 1):
        moved = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = _pron_literal(out[i][0]), _pron_literal(out[j][0])
                if a and b and a != b and a in b:          # later rule contains the earlier one
                    out.insert(i, out.pop(j))
                    moved = True
                    break
            if moved:
                break
        if not moved:
            break
    return out


def configure_voice(engine="piper", voice="en_US-ryan-high", pron=None, lang=None, brand_rules=True, **settings):
    """engine "piper" (local), "edge" (Microsoft cloud: the narration text leaves the machine)
    or "clone" (the user's cloned voice, local Qwen3-TTS, minutes per sentence; voice "voz-clonada").
    pron = [(regex, replacement), ...] applied to the spoken text only (subtitles keep the original).
    The brand's pron_<lang>.json rules (lang from the voice name unless given) are added after
    these, unless brand_rules=False; a rule given here wins over the brand's for the same pattern,
    and longer phrases are moved before the shorter ones they contain (order_pron).
    Piper settings: length_scale (higher = slower), noise_scale, noise_w_scale.
    Edge settings: rate="+0%", pitch="+0Hz". Clone settings: none."""
    if engine == "piper":
        base = dict(length_scale=1.02, noise_scale=0.667, noise_w_scale=0.8)
        base.update(settings)
        settings = base
    rules = list(pron or [])
    if brand_rules:
        rules += brand_pron(lang or voice_lang(voice))
    VOICE.update(engine=engine, voice=voice, settings=settings, pron=order_pron(rules))


def configure_voice_from_config(pron=None, lang=None):
    """The panel's voice for a language (config.json "voices"[lang], falling back to the
    legacy "voice"), defaulting to Álvaro at +10 % for Spanish and Christopher (en-US)
    at +0 % for English. A video that needs another voice calls configure_voice itself."""
    lang = lang or "es"
    v = (CONFIG.get("voices") or {}).get(lang) or (CONFIG.get("voice") if lang == "es" else None) or {}
    defaults = {"es": ("es-ES-AlvaroNeural", "+10%"), "en": ("en-US-ChristopherNeural", "+0%")}
    dvoice, drate = defaults.get(lang, defaults["es"])
    engine = v.get("engine", "edge")
    voice = v.get("voice", dvoice)
    settings = {}
    if engine == "edge":
        settings["rate"] = v.get("rate", drate)
    configure_voice(engine, voice, pron=pron, lang=lang, **settings)

def spoken(text):
    for pat, rep in VOICE["pron"]:
        text = re.sub(pat, rep, text)
    return text


def synth_text(text):
    """Narration for one sentence, from the shared voice cache (synthesised only on a miss)."""
    global SR
    from tts_cache import synth
    audio, SR = synth(spoken(text), engine=VOICE["engine"], voice=VOICE["voice"], **VOICE["settings"])
    return audio


# ================================================================ timeline
# Each scene: (function, animation length D0 in s, letterbox bar height, narration)
# Narration = list of (animation cue in s, sentence). The scene stretches to fit the voice
# and its animation is time-warped so that each cue happens when its sentence starts.
CINE, NORMAL = 130, 48
TR = 0.9            # crossfade between scenes
LEAD = 0.6          # silence at the start of a scene before the voice
TAIL = 1.1          # time after the last sentence before the next scene
GAP = 0.3           # pause between sentences
FADE_IN, FADE_OUT = 1.2, 2.5
GRAIN = False
FPS = 30            # set by run() from --fps; scene boundaries are aligned to its frame grid

SCENE_DEFS = []
SCENES = []         # filled by build_timeline(): dicts with fn, D, D0, bars, ka, kv, clips
STARTS = []
TOTAL = 0.0


def check_scene_defs():
    """Catch timing mistakes before spending minutes on synthesis or rendering."""
    problems = []
    for k, (fn, D0, bars, lines) in enumerate(SCENE_DEFS):
        name = getattr(fn, "__name__", "?")
        cues = [cue for cue, _ in lines]
        if cues != sorted(cues):
            problems.append(f"scene {k} ({name}): cues are not in increasing order {cues}")
        if cues and cues[-1] >= D0 - TR:
            problems.append(f"scene {k} ({name}): last cue {cues[-1]} must be < D0 - {TR} = {D0 - TR:.1f}")
        if cues and cues[0] < 0:
            problems.append(f"scene {k} ({name}): negative cue")
    if problems:
        raise SystemExit("Scene definition problems:\n  " + "\n  ".join(problems))


def build_timeline(narrate=True):
    """Synthesise the narration and fit each scene's length and animation to it."""
    global TOTAL
    check_scene_defs()
    SCENES.clear()
    STARTS.clear()
    acc = 0.0
    for k, (fn, D0, bars, lines) in enumerate(SCENE_DEFS):
        ka, kv, clips = [0.0], [0.0], []
        a = LEAD
        for cue, text in lines:
            ka.append(a)
            kv.append(cue)
            if narrate:
                audio = synth_text(text)
                clips.append((a, audio, text))
                a += len(audio) / SR + GAP
            else:
                a = cue + 1.0
        D = max(D0, a - GAP + TAIL) if narrate else D0
        # Whole frames between scene starts, so a scene renders identically wherever it sits
        # (needed to reuse rendered segments) and audio, subtitles and frames stay in step.
        D = TR + math.ceil(round((D - TR) * FPS, 6)) / FPS
        if not narrate:
            ka, kv = [0.0], [0.0]
        ka += [D - TR, D]
        kv += [D0 - TR, D0]
        SCENES.append(dict(fn=fn, D=D, D0=D0, bars=bars, ka=ka, kv=kv, clips=clips))
        STARTS.append(acc)
        acc += D - TR
        print(f"  scene {k:02d} {getattr(fn, '__name__', ''):<16} {acc - (D - TR):6.1f}s  {D:5.1f}s")
    TOTAL = acc + TR


MUSIC_STYLES = ("pad", "aureo", "arpegio", "pulso", "drone", "phi", "fibonacci")
_CHORDS = [[57, 60, 64], [53, 57, 60], [48, 52, 55, 60], [55, 59, 62]]        # Am F C G
_CHORDS7 = [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 59], [55, 59, 62, 65]]
_ROOTS = [110.0, 87.31, 130.81, 98.0]                                        # A2 F2 C3 G2
PROGRESSIONS = {
    "clasica": "Am F C G",                    # i-VI-III-VII en la menor
    "andaluza": "Am G F E",                   # cadencia andaluza
    "pachelbel": "D A Bm F#m G D G A",
    "jazz": "Dm7 G7 Cmaj7 Cmaj7",             # ii-V-I
    "epica": "Dm Bb F C",
    "luminosa": "C G Am F",                   # I-V-vi-IV en do mayor
}
_QUALITIES = {"": (0, 4, 7), "maj": (0, 4, 7), "m": (0, 3, 7), "min": (0, 3, 7),
              "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10),
              "dim": (0, 3, 6), "aug": (0, 4, 8), "sus4": (0, 5, 7), "add9": (0, 4, 7, 14)}
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def parse_progression(text):
    """Chord names to voicings: "Am G F E", "Dm7 G7 Cmaj7", "F#m", "Bb". Unknown or
    empty input falls back to Am-F-C-G, so a typo in the panel never silences a video."""
    chords = []
    for tok in re.split(r"[\s,]+", (text or "").strip()):
        m = re.match(r"^([A-G])(#|b)?(.*)$", tok)
        if not m or m.group(3) not in _QUALITIES:
            continue
        pc = (_PC[m.group(1)] + (1 if m.group(2) == "#" else -1 if m.group(2) == "b" else 0)) % 12
        root = 48 + pc
        chords.append([root + iv for iv in _QUALITIES[m.group(3)]])
    return chords or [list(c) for c in _CHORDS]


def _freq(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _pad_chord(freqs, dur, bright=0.12):
    t = np.arange(int(dur * SR), dtype=np.float64) / SR
    sig = np.zeros_like(t)
    for f in freqs:
        sig += (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 1.004 * t)
                + bright * np.sin(4 * np.pi * f * t))
    return sig * (np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2)


def _pluck(freq, dur=1.6, bright=0.5):
    t = np.arange(int(dur * SR), dtype=np.float64) / SR
    sig = (np.sin(2 * np.pi * freq * t) + bright * np.sin(4 * np.pi * freq * t)
           + 0.18 * np.sin(6 * np.pi * freq * t))
    return sig * np.exp(-3.2 * t) * (1 - np.exp(-90 * t))


def _mix(out, sig, start, gain=1.0):
    i = int(start * SR)
    j = min(len(out), i + len(sig))
    if i < j:
        out[i:j] += sig[:j - i] * gain


def make_music(n, style="pad", progression=None):
    """Procedural background music, no files and no licences: sine waves only.
    Styles (the panel offers them): pad (Am-F-C-G, 8 s chords), aureo (Fibonacci chord
    lengths 5-8-13-8, climax at the golden point), arpegio (plucked notes over the pad),
    pulso (seventh chords, soft bass pulse), drone (low cinematic), phi (chord notes in
    exact golden-ratio proportions) and fibonacci (frequencies 3:5:8:13, successive ratios
    approaching phi while staying harmonics of one fundamental)."""
    out = np.zeros(n, np.float64)
    total = n / SR
    chords_all = parse_progression(PROGRESSIONS.get(progression, progression))
    roots_all = [_freq(c[0] - 12) for c in chords_all]
    if style == "aureo":
        durs, t0 = [5, 8, 13, 8], 0.0
        k = 0
        while t0 < total:
            d = durs[k % 4]
            notes = chords_all[k % len(chords_all)]
            _mix(out, _pad_chord([_freq(m) for m in notes + [notes[0] - 12]], d + 3),
                 max(0.0, t0 - 1.5), 0.5)
            t0 += d
            k += 1
        t = np.arange(n, dtype=np.float64) / SR
        phi = (1 + math.sqrt(5)) / 2
        cycle = (t % 34) / 34
        out *= 0.78 + 0.4 * np.exp(-((cycle - 1 / phi) ** 2) / 0.02)
    elif style in ("phi", "fibonacci"):
        phi = (1 + math.sqrt(5)) / 2
        ratios = [0.5, 1, phi, phi ** 2] if style == "phi" else [0.5, 1, 5 / 3, 8 / 3, 13 / 3]
        for k in range(int(total / 8) + 1):
            root = roots_all[k % len(roots_all)]
            _mix(out, _pad_chord([root * r for r in ratios], 11, bright=0.18),
                 max(0.0, k * 8 - 1.5), 0.42)
    elif style == "drone":
        for k in range(int(total / 8) + 1):
            root = chords_all[k % len(chords_all)][0] - 12
            _mix(out, _pad_chord([_freq(root + d) for d in (12, 19, 24)], 11, bright=0.04),
                 max(0.0, k * 8 - 1.5), 0.55)
        t = np.arange(n, dtype=np.float64) / SR
        out *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.05 * t)
    else:
        chords = chords_all
        for k in range(int(total / 8) + 1):
            notes = chords[k % len(chords)]
            _mix(out, _pad_chord([_freq(m) for m in notes + [notes[0] - 12]], 11,
                                 bright=0.06 if style == "pulso" else 0.12),
                 max(0.0, k * 8 - 1.5), 0.36 if style != "pad" else 0.5)
            if style == "arpegio":
                pool = notes + [notes[0] + 12]
                for i, p in enumerate([0, 1, 2, 1, 2, 3, 2, 1] * 2):
                    _mix(out, _pluck(_freq(pool[p % len(pool)] + 12)), k * 8 + i * 0.5, 0.16)
            if style == "pulso":
                for beat in range(8):
                    _mix(out, _pluck(_freq(notes[0] - 12), 1.1, bright=0.25),
                         k * 8 + beat, 0.30 if beat % 2 == 0 else 0.16)
    out /= np.max(np.abs(out)) + 1e-9
    t = np.arange(n, dtype=np.float64) / SR
    out *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.07 * t)
    return out.astype(np.float32)


def make_pad(n):
    return make_music(n, "pad")


def build_audio(path, music=None):
    """Narration plus the panel's music (config.json "music": enabled, style, volume 0-1,
    0.5 = the level these videos have always used). music=False forces silence."""
    import wave
    n = int(TOTAL * SR)
    voice = np.zeros(n, np.float32)
    for st, sc in zip(STARTS, SCENES):
        for a, audio, _ in sc["clips"]:
            i = int((st + a) * SR)
            j = min(n, i + len(audio))
            voice[i:j] += audio[:j - i]
    peak = np.max(np.abs(voice)) + 1e-9
    voice *= 0.85 / peak
    mixd = voice.copy()
    cfg = CONFIG.get("music") or {}
    if music is None:
        music = cfg.get("enabled", True)
    if music:
        blk = int(SR * 0.05)
        nb = n // blk + 1
        pad_v = np.pad(np.abs(voice), (0, nb * blk - n))
        env = pad_v.reshape(nb, blk).mean(axis=1)
        env = np.convolve(env, np.ones(12) / 12, mode="same")
        env = np.repeat(np.clip(env / 0.08, 0, 1), blk)[:n]
        volume = float(cfg.get("volume", 0.5))
        gain = (0.11 - 0.07 * env) * (volume / 0.5)
        style = cfg.get("style", "pad")
        mixd += make_music(n, style if style in MUSIC_STYLES else "pad",
                           cfg.get("progression")) * gain
    tt = np.arange(n) / SR
    mixd *= np.clip(tt / FADE_IN, 0, 1) * np.clip((TOTAL - tt) / FADE_OUT, 0, 1)
    pcm = (np.clip(mixd, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _ts(x, sep=","):
    ms = int(round(x * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def write_subtitles(base):
    """base.srt and base.vtt from the narration timing."""
    srt, vtt = [], ["WEBVTT", ""]
    k = 0
    for st, sc in zip(STARTS, SCENES):
        for a, audio, text in sc["clips"]:
            k += 1
            t0, t1 = st + a, st + a + len(audio) / SR
            srt += [str(k), f"{_ts(t0)} --> {_ts(t1)}", text, ""]
            vtt += [str(k), f"{_ts(t0, '.')} --> {_ts(t1, '.')}", text, ""]
    for ext, lines in ((".srt", srt), (".vtt", vtt)):
        with open(base + ext, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def write_timing(base, title, lang, chapters):
    """base_scenes.json: the exact timing of every scene and spoken sentence (one entry per
    sentence of the script, as synthesised), for HTML presentations (presentation.py) and any
    other tool that has to follow the narration. Replaces parsing the console log."""
    import json
    scenes = []
    for k, (st, sc) in enumerate(zip(STARTS, SCENES)):
        scenes.append({
            "id": SCENE_IDS[k] if k < len(SCENE_IDS) else f"S{k:02d}",
            "start": round(st, 3), "end": round(min(st + sc["D"], TOTAL), 3), "D": round(sc["D"], 3),
            "chapter_card": bool(getattr(sc["fn"], "chapter_card", None)),
            "sentences": [{"start": round(st + a, 3), "end": round(st + a + len(audio) / SR, 3), "text": text}
                          for a, audio, text in sc["clips"]]})
    data = {"title": title, "lang": lang, "duration": round(TOTAL, 3), "transition": TR,
            "voice": f"{VOICE['engine']}:{VOICE['voice']}", "scenes": scenes,
            "chapters": [{"scene": scenes[i]["id"], "t": round(chapter_time(i), 3), "label": lab}
                         for i, lab in chapters]}
    with open(base + "_scenes.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


# ================================================================ chapter page
PAGE_TEXT = {   # h2, note, subtitle label, link note, "now"
    # Kept short: the note reads best on one line under the buttons.
    "en": ("Chapters", "Tap a chapter to jump to it.", "English",
           "On a phone, tap the link that lights up; on a computer, scan the QR code.", "now"),
    "es": ("Capítulos", "Pulsa un capítulo para ir a él.", "Español",
           "En el móvil, pulsa el enlace que se ilumina; en el ordenador, escanea el código QR.", "ahora"),
    "bg": ("Глави", "Натиснете глава, за да отидете на нея.", "Български",
           "На телефон натиснете осветената връзка; на компютър сканирайте QR кода.", "сега"),
}


def chapter_time(i):
    """Second a chapter button should seek to: just before the card's spoken line, so
    "Capítulo" is heard whole (start+crossfade lands inside the word)."""
    clips = SCENES[i]["clips"]
    return max(STARTS[i], STARTS[i] + clips[0][0] - 0.45) if clips else STARTS[i]


def write_html(path, title, mp4, vtt, chapters, lang="en", mp4_vertical=None):
    """Page with the video, subtitles, chapter buttons and, if links were declared with
    add_link(), one button per link that lights up while its scenes are on screen.
    With mp4_vertical, phones held upright get the vertical version."""
    import html as _html
    h2, note, label, link_note, now = PAGE_TEXT.get(lang, PAGE_TEXT["en"])
    chap = [dict(t=round(chapter_time(i), 1), label=tr(lab)) for i, lab in chapters]
    links = []
    for key, (lab, url, scenes) in LINKS.items():
        ranges = [[round(STARTS[i], 1), round(STARTS[i] + SCENES[i]["D"], 1)]
                  for i, sid in enumerate(SCENE_IDS) if sid in scenes]
        links.append(dict(label=tr(lab), url=url, ranges=ranges))
    # The subtitles go inside the page: browsers refuse a separate .vtt when the page is opened as a
    # file (file://), which is how people open it. The .vtt file stays as the fallback.
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(path)), vtt), encoding="utf-8") as f:
            cues = f.read()
    except OSError:
        cues = ""
    data = json.dumps(dict(chapters=chap, links=links, h=mp4, v=mp4_vertical or "", vtt=cues),
                      ensure_ascii=False).replace("</", "<\\/")
    page = (PAGE.replace("__LANG__", lang).replace("__TITLE__", _html.escape(tr(title)))
            .replace("__VTT__", _html.escape(vtt)).replace("__LABEL__", label).replace("__H2__", h2)
            .replace("__NOTE__", note + (" " + link_note if links else "")).replace("__NOW__", now)
            .replace("__DATA__", data))
    root, fontface, logo = _page_brand(PAGE_BRAND_DIR)
    page = page.replace("__ROOT__", root).replace("__FONTFACE__", fontface).replace("__LOGO__", logo)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)


def _data_uri(path, mime):
    import base64
    with open(path, "rb") as f:
        return f"data:{mime};base64," + base64.b64encode(f.read()).decode("ascii")


def _page_brand(bdir):
    """CSS variables, @font-face and logo <img> for the page, from the brand in bdir (None = neutral),
    which may differ from the video's (PAGE_BRAND_DIR). The font and logo are embedded, so the page
    works offline and makes no request outside its own folder."""
    b = {}
    if bdir:
        with open(os.path.join(bdir, "brand.json"), encoding="utf-8") as f:
            b = json.load(f)
    path = (lambda rel: os.path.join(bdir, rel) if bdir and rel else None)
    cols = b.get("colors", {})

    def col(key, default):
        return _hex(cols[key]) if cols.get(key) else default
    hx = "#%02x%02x%02x".__mod__
    acc = col("accent", (56, 189, 248))
    grad = [_hex(v) for v in b.get("accent_gradient", [])]
    grad = grad if len(grad) >= 2 else [acc, acc]
    shape = b.get("shape", {})
    k = max(6, int(shape.get("chamfer", 24)) // 2) if shape.get("cards") == "chamfer" else 0
    clip = (f"polygon({k}px 0,100% 0,100% calc(100% - {k}px),calc(100% - {k}px) 100%,0 100%,0 {k}px)"
            if k else "none")
    radius = 0 if k else min(int(shape.get("radius", 18)), 14)
    family = '"Segoe UI",system-ui,sans-serif'
    fontface = ""
    fonts = b.get("fonts", {})
    reg = fonts.get("regular")
    if reg and path(reg.get("file")) and os.path.isfile(path(reg["file"])):
        p = path(reg["file"])
        fam = b.get("web_font_family") or os.path.splitext(os.path.basename(p))[0].split("-")[0]
        same = all(fonts.get(w, {}).get("file") == reg["file"] for w in ("semibold", "bold"))
        weight = "100 900" if same and "wght" in reg else "400"
        fontface = (f'@font-face {{ font-family:"{fam}"; src:url("{_data_uri(p, "font/ttf")}") format("truetype"); '
                    f'font-weight:{weight}; font-display:swap; }}')
        family = f'"{fam}",' + (b.get("web_font_fallback") or 'Tahoma,"Segoe UI",system-ui,sans-serif')
    root = (f":root {{ --bg:{hx(col('bg_top', (7, 12, 26)))}; --bg2:{hx(col('bg_bot', (15, 25, 48)))}; "
            f"--card:{hx(col('card', (22, 32, 54)))}; --card-hi:{hx(col('card_hi', (30, 44, 72)))}; "
            f"--line:{hx(col('line', (51, 65, 95)))}; --txt:{hx(col('text', (241, 245, 249)))}; "
            f"--muted:{hx(col('muted', (148, 163, 184)))}; --acc:{hx(acc)}; --amb:{hx(col('warning', (251, 191, 36)))}; "
            f"--grad:linear-gradient(90deg,{','.join(hx(c) for c in grad)}); --clip:{clip}; "
            f"--radius:{radius}px; --font:{family}; --track:{float(b.get('overline_tracking', 0))}em; }}")
    logo = ""
    lp = path(b.get("logo", {}).get("on_dark"))
    if lp and os.path.isfile(lp):
        logo = f'<img class="logo" src="{_data_uri(lp, "image/png")}" alt="{b.get("name", "")}">'
    return root, fontface, logo


PAGE = """<!doctype html>
<html lang="__LANG__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  __FONTFACE__
  __ROOT__
  /* The page always fits the window: no page scroll. The video takes the free space; chapters and
     links sit beside it on wide screens and in a sideways row on narrow ones. */
  * { box-sizing:border-box; }
  html, body { height:100%; overflow:hidden; }
  html { font-size:clamp(15px, calc(8px + .5vw), 19px); }
  body { margin:0; background:linear-gradient(180deg,var(--bg),var(--bg2)); color:var(--txt);
         font-family:var(--font); font-variant-numeric:lining-nums; line-height:1.4; }
  /* As wide as a video filling the height plus the side column, so big and ultrawide screens use the
     space and the side column stays next to the video. */
  main { height:100vh; height:100dvh; margin:0 auto;
         max-width:max(1200px, calc((100dvh - 9rem) * 16 / 9 + clamp(240px,22vw,22rem) + 5rem));
         padding:clamp(10px,2vh,24px) clamp(12px,2vw,28px);
         display:grid; gap:clamp(8px,1.6vh,18px) clamp(16px,2vw,28px);
         grid-template-columns:minmax(0,1fr) clamp(240px,22vw,22rem); grid-template-rows:auto minmax(0,1fr) auto;
         grid-template-areas:"head head" "stage side" "note note"; }
  header { grid-area:head; display:flex; align-items:center; gap:clamp(12px,2vw,24px); min-width:0; }
  .logo { height:clamp(22px,3.2vh,32px); display:block; flex:none; }
  h1 { font-size:clamp(1.1rem,min(2.6vw,3.6vh),2rem); font-weight:700; line-height:1.15; margin:0; letter-spacing:0;
       white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .rule { width:96px; height:4px; background:var(--grad); margin:clamp(4px,1vh,10px) 0 0; }
  .titles { min-width:0; }
  .stage { grid-area:stage; min-height:0; min-width:0; display:grid; align-items:start; justify-items:center;
           container-type:size; }
  video { display:block; background:#000; border-radius:var(--radius); aspect-ratio:16/9;
          width:min(100%, calc(100cqh * 16 / 9)); max-height:100%; }
  video.vert { aspect-ratio:9/16; width:min(100%, calc(100cqh * 9 / 16)); }
  aside { grid-area:side; min-height:0; display:flex; flex-direction:column; gap:12px; overflow-y:auto;
          scrollbar-width:thin; }
  h2 { font-size:.75rem; color:var(--acc); margin:4px 0 0; font-weight:700; text-transform:uppercase;
       letter-spacing:var(--track); }
  .links { display:flex; flex-direction:column; gap:8px; }
  .links:empty { display:none; }
  .links a { display:block; padding:10px 14px; border-radius:var(--radius); clip-path:var(--clip); background:var(--card);
             border:2px solid var(--line); color:var(--txt); text-decoration:none; font-weight:600; font-size:.95rem;
             transition:background .15s ease, border-color .15s ease; }
  .links a:hover { background:var(--card-hi); }
  .links a small { display:block; color:var(--muted); font-weight:400; font-size:.75rem; margin-top:2px;
                   white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .links a.now { border-color:var(--amb); }
  .links a.now::after { content:"  ← __NOW__"; color:var(--amb); }
  .chapters { display:flex; flex-direction:column; gap:6px; }
  .chapters button { display:flex; justify-content:space-between; align-items:baseline; gap:10px; text-align:left;
                     background:var(--card); color:var(--txt); border:1px solid var(--line); border-radius:var(--radius);
                     clip-path:var(--clip); padding:8px 14px; font:inherit; font-size:.92rem; font-weight:600; cursor:pointer;
                     transition:background .15s ease, border-color .15s ease, color .15s ease; }
  .chapters button:hover { background:var(--card-hi); }
  .chapters button:active { transform:scale(.98); }
  .chapters button:focus-visible { outline:2px solid var(--acc); outline-offset:2px; }
  .chapters button small { color:var(--muted); font-size:.78rem; font-weight:400; flex:none; }
  .chapters button.now { border-color:var(--acc); color:var(--acc); }
  p.note { grid-area:note; color:var(--muted); font-size:.82rem; margin:0; text-wrap:balance;
           white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  /* Low windows: smaller buttons, so the chapters fit beside the video. */
  @media (max-height: 640px) {
    aside { gap:8px; }
    .links a { padding:6px 12px; font-size:.88rem; }
    .links a small { display:none; }
    .chapters button { padding:6px 12px; font-size:.86rem; }
  }
  /* Upright screens, or narrow ones that are not low: one column; chapters and links become rows
     that scroll sideways, with the right edge fading out to show there is more. */
  @media (orientation: portrait), (max-width: 860px) and (min-height: 521px) {
    main { grid-template-columns:minmax(0,1fr); grid-template-rows:auto minmax(0,1fr) auto auto;
           grid-template-areas:"head" "stage" "side" "note"; max-width:none; }
    aside { overflow:visible; gap:8px; }
    .links, .chapters { flex-direction:row; overflow-x:auto; scrollbar-width:none;
                        -webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 32px),transparent);
                        mask-image:linear-gradient(90deg,#000 calc(100% - 32px),transparent); }
    .links::-webkit-scrollbar, .chapters::-webkit-scrollbar { display:none; }
    .links a, .chapters button { flex:none; }
    h2 { display:none; }
    h1 { white-space:normal; font-size:clamp(1rem,4.6vw,1.4rem); }
    .stage { align-items:center; }
    p.note { white-space:normal; }
  }
  /* Phones: the buttons explain themselves; the note would only take room from the video. */
  @media (max-width: 480px) { p.note { display:none; } }
  /* Very low windows (a phone held sideways): video beside a narrow column, no extras. */
  @media (max-height: 520px) {
    main { grid-template-columns:minmax(0,1fr) clamp(170px,28vw,240px); padding:8px 12px; gap:6px 12px; }
    .logo, .rule, p.note, h2 { display:none; }
    h1 { font-size:1rem; }
    .stage { align-items:center; }
  }
</style>
</head>
<body>
<main>
  <header>__LOGO__<div class="titles"><h1>__TITLE__</h1><div class="rule"></div></div></header>
  <div class="stage">
    <video id="v" controls playsinline preload="metadata">
      <track id="cc" kind="subtitles" srclang="__LANG__" label="__LABEL__">
    </video>
  </div>
  <aside>
    <div class="links" id="links"></div>
    <h2>__H2__</h2>
    <div class="chapters" id="chapters"></div>
  </aside>
  <p class="note">__NOTE__</p>
</main>
<script>
const DATA = __DATA__;
const v = document.getElementById("v");
// Subtitles from the page itself (a blob is same-origin, so it also works when opened as a file).
document.getElementById("cc").src = DATA.vtt
  ? URL.createObjectURL(new Blob([DATA.vtt], { type: "text/vtt" })) : "__VTT__";
const fmt = t => Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0");
// Phone held upright: vertical version if there is one, otherwise the horizontal video.
const mq = window.matchMedia("(orientation: portrait) and (max-width: 820px)");
function pick(keep) {
  const t = v.currentTime, playing = !v.paused;
  const vert = !!(DATA.v && mq.matches);
  v.src = vert ? DATA.v : DATA.h;
  v.classList.toggle("vert", vert);
  if (keep) v.addEventListener("loadedmetadata", () => { v.currentTime = t; if (playing) v.play(); }, { once: true });
}
v.addEventListener("error", () => {
  if (DATA.v && v.currentSrc.endsWith(DATA.v)) { v.src = DATA.h; v.classList.remove("vert"); }
});
mq.addEventListener("change", () => pick(true));
pick(false);
const L = document.getElementById("links"), C = document.getElementById("chapters");
DATA.links.forEach(k => {
  const a = document.createElement("a");
  a.href = k.url; a.target = "_blank"; a.rel = "noopener";
  a.textContent = k.label; a.title = k.url;
  // The site is enough to recognise the link; the full address is in the tooltip.
  let site = k.url; try { site = new URL(k.url).hostname.replace(/^www[.]/, ""); } catch (e) {}
  const s = document.createElement("small"); s.textContent = site; a.appendChild(s);
  k.el = a; L.appendChild(a);
});
DATA.chapters.forEach(c => {
  const b = document.createElement("button");
  b.textContent = c.label;
  const s = document.createElement("small"); s.textContent = fmt(c.t); b.appendChild(s);
  b.onclick = () => { v.currentTime = c.t; v.play(); };
  c.el = b; C.appendChild(b);
});
v.addEventListener("timeupdate", () => {
  const t = v.currentTime;
  DATA.links.forEach(k => k.el.classList.toggle("now", k.ranges.some(r => t >= r[0] && t < r[1])));
  let cur = -1;
  DATA.chapters.forEach((c, i) => { if (t >= c.t) cur = i; });
  DATA.chapters.forEach((c, i) => c.el.classList.toggle("now", i === cur));
});
</script>
</body>
</html>
"""


# ================================================================ links and QR codes
LINKS = {}          # key -> (label, url, [scene ids where it is shown])
_QR = {}


def add_link(key, label, url, scenes=()):
    """Declare a link once: qr(c, key, ...) draws its QR code, and the HTML page shows a button
    that lights up while the listed scenes (ids from the script) are on screen."""
    LINKS[key] = (label, url, list(scenes))


def qr(c, key_or_url, cx, cy, size, a=1.0, pad=18):
    """QR code on a white rounded square, centred at cx, cy. Needs the `segno` package."""
    if a <= 0.02:
        return
    url = LINKS[key_or_url][1] if key_or_url in LINKS else key_or_url
    if url not in _QR:
        import segno
        m = segno.make(url, error="m").matrix
        n = len(m)
        im = Image.new("L", (n + 8, n + 8), 255)
        px = im.load()
        for y, row in enumerate(m):
            for x, v in enumerate(row):
                if v:
                    px[x + 4, y + 4] = 0
        _QR[url] = im.convert("RGB")
    c.box([cx - size / 2 - pad, cy - size / 2 - pad, cx + size / 2 + pad, cy + size / 2 + pad], a,
          fill=(255, 255, 255), outline=None, r=18)
    im = _QR[url].resize((int(size), int(size)), Image.NEAREST)
    c.img.paste(im, (int(cx - size / 2), int(cy - size / 2)), Image.new("L", im.size, int(255 * clamp(a))))
    if Canvas.LINT is not None and a > 0.6:
        Canvas.LINT.append(("icon", (cx - size / 2, cy - size / 2, cx + size / 2, cy + size / 2), "qr", None))


# ================================================================ images from the source
_IMG = {}


def image(c, path, box, a=1.0, crop=None, r=12, border=LINE, shadow=True, zoom=1.0):
    """Draw a picture (e.g. a screenshot saved by fetch_source.py) fitted inside box, keeping its
    aspect ratio and centred. crop=[x0, y0, x1, y1] in the image's own pixels shows only that part
    (to zoom into the button that matters); zoom > 1 enlarges slowly from the centre (use
    lerp(1, 1.08, prog(t, ...)) for a gentle push-in). Returns the rectangle actually covered."""
    if a <= 0.02:
        return None
    if path not in _IMG:
        _IMG[path] = Image.open(path).convert("RGBA")
    im = _IMG[path]
    if crop:
        im = im.crop(tuple(int(v) for v in crop))
    if zoom > 1.0:
        w, h = im.size
        cw, ch = w / zoom, h / zoom
        im = im.crop((int((w - cw) / 2), int((h - ch) / 2), int((w + cw) / 2), int((h + ch) / 2)))
    bw, bh = box[2] - box[0], box[3] - box[1]
    s = min(bw / im.width, bh / im.height)
    w, h = max(1, int(im.width * s)), max(1, int(im.height * s))
    x, y = int(box[0] + (bw - w) / 2), int(box[1] + (bh - h) / 2)
    pic = im.resize((w, h), Image.LANCZOS)
    if shadow:
        c.box([x + 10, y + 14, x + w + 10, y + h + 14], a * 0.35, fill=(0, 0, 0), outline=None, r=r)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=int(255 * clamp(a)))
    if pic.mode == "RGBA":
        from PIL import ImageChops
        mask = ImageChops.multiply(mask, pic.split()[3])
    c.img.paste(pic.convert("RGB"), (x, y), mask)
    if border:
        c.d.rounded_rectangle([x, y, x + w, y + h], radius=r, outline=rgba(border, a), width=2)
    if Canvas.LINT is not None and a > 0.6:
        Canvas.LINT.append(("icon", (x, y, x + w, y + h), "image", None))
        if s > 1.5:
            Canvas.LINT.append(("warn", None, f"image {os.path.basename(path)} is enlarged {s:.1f}x and will look blurry: show it smaller or crop less", None))
    return [x, y, x + w, y + h]


# ================================================================ script files
class Script:
    """A narration script in Markdown, the source of truth for what the voice says:

        ## Chapter 1, Your password          (or "## Capítulo 1, ...": groups the next scenes)
        ## E03, Change the temporary password
        **Screen:** what is shown (for people; not read aloud)
        **Voice:** What the narrator says. One or more sentences.

    "Pantalla"/"Voz" (Spanish) and "Екран"/"Глас" (Bulgarian) are accepted too. Scene ids are a
    letter prefix and a number, e.g. E03, E18b, S1. Text before the first heading is notes."""

    SCENE = re.compile(r"^##\s+([A-Z]{1,3}\d+[a-z]?)\s*[,.:\-–]\s*(.*)$")
    CHAPTER = re.compile(r"^##\s+(Cap[ií]tulo|Chapter|Глава|Part|Parte)\s+([\w]+)\s*[,.:\-–]?\s*(.*)$", re.I)
    FIELD = re.compile(r"^\*\*(Pantalla|Screen|Екран|Voz|Voice|Глас):\*\*\s*(.*)$", re.I)

    def __init__(self, path):
        self.path = path
        self.scenes = {}      # id -> dict(title, chapter, screen, voice)
        self.order = []
        self.chapters = []    # (number, title, first scene id, heading word: "Chapter", "Capítulo"...)
        cur, field, chap = None, None, None
        with open(path, encoding="utf-8") as f:
            for raw in f:
                row = raw.rstrip("\n")
                m = self.CHAPTER.match(row)
                if m:
                    chap = (m.group(2), m.group(3).strip())
                    self.chapters.append([chap[0], chap[1], None, m.group(1)])
                    cur = field = None
                    continue
                m = self.SCENE.match(row)
                if m:
                    cur = m.group(1)
                    self.scenes[cur] = dict(title=m.group(2).strip(), chapter=chap, screen="", voice="")
                    self.order.append(cur)
                    if self.chapters and self.chapters[-1][2] is None:
                        self.chapters[-1][2] = cur
                    field = None
                    continue
                if row.startswith("#") or row.strip() == "---":
                    field = None
                    continue
                m = self.FIELD.match(row.strip())
                if m and cur:
                    field = "voice" if m.group(1).lower() in ("voz", "voice", "глас") else "screen"
                    self.scenes[cur][field] = m.group(2).strip()
                    continue
                if not row.strip():
                    field = None
                elif field and cur:
                    self.scenes[cur][field] += " " + row.strip()

    def voice(self, sid):
        return self.scenes.get(sid, {}).get("voice", "")

    def sentences(self, sid):
        return split_sentences(self.voice(sid))


def split_sentences(text):
    """Split narration into sentences: each sentence is one synthesis and one cue."""
    parts = re.split(r"(?<=[.!?…])\s+(?=[¿¡«\"'(A-ZÁÉÍÓÚÑÜА-Я0-9])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def load_script(path):
    return Script(path)


SCENE_IDS = []      # id of each scene in SCENE_DEFS order (from the script, or S00, S01...)


def _from_script(scene_defs, script):
    """Accept (id, fn, D0, bars, cues) entries: the narration comes from the script by id.
    Plain (fn, D0, bars, [(cue, sentence)]) entries pass through unchanged."""
    defs, ids, notes = [], [], []
    for k, d in enumerate(scene_defs):
        if isinstance(d[0], str):
            sid, fn, D0, bars, cues = d
            sents = script.sentences(sid) if script else []
            cues = list(cues or [])
            spoken_title = None if sents else chapter_sentence(fn, script)
            if spoken_title:                # chapter card: the voice reads its title (and subtitles show it)
                sents, cues = [spoken_title], [min(0.6, max(0.0, D0 - TR - 0.1))]
            elif script and sid in script.scenes and not sents:
                notes.append(f"{sid}: the script has no voice text for this scene")
            if len(cues) != len(sents):
                if cues:
                    notes.append(f"{sid}: {len(sents)} sentences but {len(cues)} cues; cues spread evenly")
                hi = max(0.6, D0 - TR - 0.3)
                cues = [0.4 + (hi - 0.4) * j / max(1, len(sents)) for j in range(len(sents))]
            defs.append((fn, D0, bars, list(zip(cues, sents))))
            ids.append(sid)
        else:
            fn, D0, bars, lines = d
            spoken_title = None if lines else chapter_sentence(fn, script)
            if spoken_title:
                d = (fn, D0, bars, [(min(0.6, max(0.0, D0 - TR - 0.1)), spoken_title)])
            defs.append(d)
            ids.append(f"S{k:02d}")
    if script:
        unused = [s for s in script.order if s not in ids and script.voice(s)]
        if unused:
            notes.append("script scenes with voice not used in the video: " + ", ".join(unused))
    return defs, ids, notes


def language(default="en"):
    """Read --lang xx from the command line (and remove it), so one script can render
    several languages: pick the script file, voice, OUT name and translate() table from it."""
    import sys
    lang = default
    if "--lang" in sys.argv:
        i = sys.argv.index("--lang")
        lang = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    return lang


# ================================================================ rendering
# camera: alternate slow push-in / pull-out with a gentle lateral drift
ZOOM = 0.035
DRIFT = 14


def _scene_id(i):
    return SCENE_IDS[i] if i < len(SCENE_IDS) else f"S{i:02d}"


def _seed(i):
    """Stable number per scene id: camera direction and background phase depend on the scene, not
    on its position, so a scene looks the same when scenes before it change length."""
    import zlib
    return zlib.crc32(_scene_id(i).encode("utf-8"))


def camera(img, i, lt, d):
    s = _seed(i)
    u = ease_in_out(clamp(lt / d))
    z = 1 + ZOOM * (u if s % 2 == 0 else 1 - u)
    dx = DRIFT * (u - 0.5) * (1 if (s >> 1) % 2 == 0 else -1)
    dy = DRIFT * 0.4 * (u - 0.5)
    data = (1 / z, 0, W / 2 - W / 2 / z + dx, 0, 1 / z, H / 2 - H / 2 / z + dy)
    return img.transform((W, H), Image.AFFINE, data, resample=Image.BILINEAR)


def render_scene(i, lt):
    sc = SCENES[i]
    img = background(lt + (_seed(i) % 600) / 10)
    at = float(np.interp(lt, sc["ka"], sc["kv"]))   # time-warp animation to the narration
    sc["fn"](Canvas(img), at, sc["D0"])
    img = camera(img, i, lt, sc["D"])
    if sc["bars"] < CINE:
        scene_logo(img)             # after the camera, so the logo stays still like a TV bug
    return img


_VIG = None
_GRAIN = None
VIGNETTE = float(BRAND.get("vignette", 0.32))     # how much the frame edges darken (0 = flat)


def _post_assets():
    global _VIG, _GRAIN
    if _VIG is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
        _VIG = (1 - VIGNETTE * np.clip(r2, 0, 2) ** 1.4)[..., None].astype(np.float32)
        g = np.random.default_rng(5)
        _GRAIN = [g.normal(0, 5.5, (H, W, 1)).astype(np.float32) for _ in range(6)]
    return _VIG, _GRAIN


def make_frame(t):
    t = min(max(t, 0.0), TOTAL - 1e-3)
    active = [i for i, sc in enumerate(SCENES) if STARTS[i] <= t < STARTS[i] + sc["D"]]
    i = active[0]
    img = render_scene(i, t - STARTS[i])
    bars = SCENES[i]["bars"]
    if len(active) > 1:
        j = active[1]
        x = ease_in_out((t - STARTS[j]) / TR)
        img = Image.blend(img, render_scene(j, t - STARTS[j]), x)
        bars = lerp(bars, SCENES[j]["bars"], x)
    vig, grain = _post_assets()
    arr = np.asarray(img).astype(np.float32)
    arr *= vig
    if GRAIN:
        arr += grain[int((t - STARTS[i]) * 24) % len(grain)]
    f = min(prog(t, 0, FADE_IN), 1 - prog(t, TOTAL - FADE_OUT, FADE_OUT))
    if f < 1:
        arr *= f
    b = int(bars)
    if b > 0:
        arr[:b] = 0
        arr[H - b:] = 0
    return np.clip(arr, 0, 255).astype(np.uint8)


def save_still(t, path):
    Image.fromarray(make_frame(t)).save(path)


def contact_sheet(items, out, cols=3, tw=640):
    """One image with many frames as labelled thumbnails, so a whole video can be reviewed
    in a single look. items = [(png_path, label), ...]."""
    with Image.open(items[0][0]) as first:
        th = tw * first.height // first.width
    lab = 34
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * (th + lab) + (rows + 1) * 8), (40, 44, 52))
    d = ImageDraw.Draw(sheet)
    for k, (path, label) in enumerate(items):
        x = 8 + (k % cols) * (tw + 8)
        y = 8 + (k // cols) * (th + lab + 8)
        sheet.paste(Image.open(path).convert("RGB").resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x + 6, y + th + 5), label, font=font(22, "semibold"), fill=(230, 235, 240))
    sheet.save(out)
    return out


# ================================================================ layout lint
SAFE = 30       # px from the frame edge that text should keep clear of
MIN_TEXT = 18   # px: smaller text is hard to read on a laptop screen


def _lum(col):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in col[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(c1, c2):
    """WCAG contrast ratio between two colours (1 to 21)."""
    a, b = sorted((_lum(c1), _lum(c2)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def brand_check():
    """Warnings for palette colours that would be hard to read on the backgrounds they are used on."""
    out = []
    surfaces = [("background", BG_TOP), ("background", BG_BOT), ("card", CARD), ("card_hi", CARD_HI)]
    for name, col, need in [("text", WHITE, 4.5), ("muted", MUTED, 4.5), ("dim", DIM, 2.0),
                            ("accent", ACCENT, 3.0), ("accent2", INDIGO, 3.0), ("success", GREEN, 3.0),
                            ("warning", AMBER, 3.0), ("danger", RED, 3.0)]:
        sname, worst = min(((s, contrast(col, sc)) for s, sc in surfaces), key=lambda q: q[1])
        if worst < need:
            out.append(f"colour {name} has contrast {worst:.1f}:1 on the {sname} (needs {need}:1)")
    if contrast(INK, PAPER) < 4.5:
        out.append(f"ink on paper has contrast {contrast(INK, PAPER):.1f}:1 (needs 4.5:1)")
    return out


def lint(fracs=(0.35, 0.7, 1.0), tol=3):
    """Draw every scene at a few moments (no voice needed) and report layout problems:
    text that overflows its box, text off the frame, overlapping texts, text over an icon,
    a box covering text, text below the readable size, and big cards left mostly empty.
    Returns a list of warning strings. It cannot judge taste (balance, colour, spacing between
    unrelated elements): that is what the contact sheet is for."""
    out = []
    UNTRANSLATED.clear()
    for k, (fn, D0, bars, _) in enumerate(SCENE_DEFS):
        name = getattr(fn, "__name__", "?")
        seen = set()
        for f in fracs:
            t = max(0.0, (D0 - TR - 0.05) * f)
            rec = []
            Canvas.LINT = rec
            try:
                fn(Canvas(Image.new("RGB", (W, H))), t, D0)
            finally:
                Canvas.LINT = None
            if bars < CINE and scene_logo_box():
                rec.append(("icon", scene_logo_box(), "brand logo", None))
            texts = [(b, s, z) for kind, b, s, z in rec if kind == "text"]
            boxes = [b for kind, b, _, _ in rec if kind == "box"]
            icons = [(b, s) for kind, b, s, _ in rec if kind == "icon"]
            seen.update(s for kind, _, s, _ in rec if kind == "warn")
            top, bottom = max(SAFE, bars), H - max(SAFE, bars)
            for (x0, y0, x1, y1), s, z in texts:
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                if z < MIN_TEXT and len(s) > 2:
                    seen.add(f"text smaller than {MIN_TEXT}px is hard to read: {s!r}")
                if x0 < SAFE or x1 > W - SAFE or y0 < top or y1 > bottom:
                    seen.add(f"text outside the safe frame: {s!r}")
                inside = [b for b in boxes if b[0] <= cx <= b[2] and b[1] <= cy <= b[3]]
                if inside:
                    b = min(inside, key=lambda q: (q[2] - q[0]) * (q[3] - q[1]))
                    over = max(b[0] - x0, x1 - b[2], b[1] - y0, y1 - b[3])
                    if over > tol:
                        seen.add(f"text overflows its box by {over:.0f}px: {s!r}")
                for b in boxes:
                    if b[0] <= cx <= b[2] and b[1] <= cy <= b[3]:
                        continue
                    w, h = min(x1, b[2]) - max(x0, b[0]), min(y1, b[3]) - max(y0, b[1])
                    if w > tol and h > tol:
                        seen.add(f"a box covers part of the text: {s!r}")
                for b, icn in icons:
                    w, h = min(x1, b[2]) - max(x0, b[0]), min(y1, b[3]) - max(y0, b[1])
                    if w > 6 and h > 6 and w * h > 0.25 * min((x1 - x0) * (y1 - y0), (b[2] - b[0]) * (b[3] - b[1])):
                        seen.add(f"the {icn} icon overlaps the text: {s!r}")
            for i in range(len(texts)):
                (a0, a1, a2, a3), s1, _ = texts[i]
                for j in range(i + 1, len(texts)):
                    (b0, b1, b2, b3), s2, _ = texts[j]
                    if len(s1) == 1 and len(s2) == 1:
                        continue   # letter-spaced titles
                    w, h = min(a2, b2) - max(a0, b0), min(a3, b3) - max(a1, b1)
                    if w > tol and h > tol:
                        small = min((a2 - a0) * (a3 - a1), (b2 - b0) * (b3 - b1)) or 1
                        if w * h / small > 0.15:
                            seen.add(f"texts overlap: {s1!r} / {s2!r}")
            if f == fracs[-1]:
                for b in boxes:
                    bh = b[3] - b[1]
                    if bh < 300:
                        continue
                    content = [tb[3] for tb, _, _ in texts if b[0] <= (tb[0] + tb[2]) / 2 <= b[2] and b[1] <= (tb[1] + tb[3]) / 2 <= b[3]]
                    content += [ib[3] for ib, _ in icons if b[0] <= (ib[0] + ib[2]) / 2 <= b[2] and b[1] <= (ib[1] + ib[3]) / 2 <= b[3]]
                    if content and (b[3] - max(content)) > 0.38 * bh:
                        seen.add(f"card {int(b[2] - b[0])}x{int(bh)} at x={int(b[0])} is {100 * (b[3] - max(content)) / bh:.0f}% empty at the bottom: make it shorter")
        out += [f"scene {k:02d} {name}: {m}" for m in sorted(seen)]
    if UNTRANSLATED:
        out.append("not in the translate() table (shown in the original language): "
                   + "; ".join(repr(s) for s in sorted(UNTRANSLATED)))
    return out

# ================================================================ vertical version (1080x1920)
VW, VH = 1080, 1920
V_TOP, V_BOTTOM, V_GAP = 120, 1840, 28
VCROPS = {}         # scene id -> [[x0, y0, x1, y1], ...] or callable(t) -> list, in landscape coordinates
_vbg = None
_feather = {}
_vvig = None


def default_vcrops(i):
    """Without explicit crops: chapter/cinematic scenes keep their centre band, content scenes
    keep the header and then the content area, scaled to the phone width."""
    if SCENES[i]["bars"] >= CINE:
        return [[260, 340, 1660, 740]]
    return [[100, 50, 1820, 215], [100, 230, 1820, 1000]]


def _vbackground(gt):
    global _vbg
    if _vbg is None and brand_image("image", VW, VH) is not None:
        _vbg = brand_image("image", VW, VH)
    if _vbg is None:
        y = np.linspace(0, 1, VH)[:, None]
        x = np.linspace(0, 1, VW)[None, :]
        g = y * 0.8 + x * 0.2
        arr = np.zeros((VH, VW, 3), np.float32)
        for k in range(3):
            arr[..., k] = BG_TOP[k] + (BG_BOT[k] - BG_TOP[k]) * g
        _vbg = Image.fromarray(arr.astype(np.uint8))
    img = _vbg.copy()
    if BG_GLOW:
        glow(img, 760 + 120 * math.sin(gt * 0.21), 420 + 90 * math.cos(gt * 0.17), 520, GLOW1, 1.0)
        glow(img, 300 + 120 * math.cos(gt * 0.15), 1500 + 80 * math.sin(gt * 0.23), 480, GLOW2, 1.0)
    return img


def _feather_mask(w, h, e=8):
    if (w, h) not in _feather:
        yy = np.minimum(np.arange(h), np.arange(h)[::-1])[:, None]
        xx = np.minimum(np.arange(w), np.arange(w)[::-1])[None, :]
        _feather[(w, h)] = Image.fromarray((np.clip(np.minimum(xx, yy) / e, 0, 1) * 255).astype(np.uint8))
    return _feather[(w, h)]


def _compose(out, land, crops):
    from PIL import ImageFilter
    n = len(crops)
    sc = [min(1.6, (VW - 40) / (b[2] - b[0])) for b in crops]
    hs = [(b[3] - b[1]) * s for b, s in zip(crops, sc)]
    avail = V_BOTTOM - V_TOP - V_GAP * (n - 1)
    if sum(hs) > avail:
        f = avail / sum(hs)
        sc = [s * f for s in sc]
        hs = [h * f for h in hs]
    y = V_TOP + (avail - sum(hs)) / 2
    for b, s in zip(crops, sc):
        w, h = int((b[2] - b[0]) * s), int((b[3] - b[1]) * s)
        im = land.crop(tuple(int(v) for v in b)).resize((w, h), Image.LANCZOS)
        if s > 1.05:
            im = im.filter(ImageFilter.UnsharpMask(radius=1.4, percent=55, threshold=2))
        out.paste(im, (int((VW - w) / 2), int(y)), _feather_mask(w, h))
        y += h + V_GAP


def render_scene_v(i, lt):
    """The landscape scene is drawn as usual, then its crops are stacked on a portrait canvas:
    three cards side by side become three cards one above the other, readable on a phone."""
    sc = SCENES[i]
    gt = lt + (_seed(i) % 600) / 10
    # A brand background image would leave pieces of its shapes inside the crops: draw on its flat colour.
    land = background(gt) if brand_image("image") is None else _solid(BG_BOT, W, H).copy()
    at = float(np.interp(lt, sc["ka"], sc["kv"]))
    sc["fn"](Canvas(land), at, sc["D0"])
    out = _vbackground(gt)
    if sc["bars"] >= CINE:
        Canvas(out).d.rectangle([0, 0, VW, VH], fill=(0, 0, 0, 200))
    crops = VCROPS.get(SCENE_IDS[i]) if i < len(SCENE_IDS) else None
    crops = getattr(sc["fn"], "vcrop", None) if crops is None else crops
    crops = default_vcrops(i) if crops is None else crops
    _compose(out, land, crops(at) if callable(crops) else crops)
    u = ease_in_out(clamp(lt / sc["D"]))
    z = 1 + 0.015 * (u if _seed(i) % 2 == 0 else 1 - u)
    data = (1 / z, 0, VW / 2 - VW / 2 / z, 0, 1 / z, VH / 2 - VH / 2 / z)
    out = out.transform((VW, VH), Image.AFFINE, data, resample=Image.BILINEAR)
    if sc["bars"] < CINE and _LOGOOPT.get("scenes"):
        draw_logo(out, 60, 46, 34, float(_LOGOOPT.get("scene_opacity", 0.9)))
    return out


def make_frame_v(t):
    global _vvig
    t = min(max(t, 0.0), TOTAL - 1e-3)
    active = [i for i, sc in enumerate(SCENES) if STARTS[i] <= t < STARTS[i] + sc["D"]]
    i = active[0]
    img = render_scene_v(i, t - STARTS[i])
    if len(active) > 1:
        j = active[1]
        img = Image.blend(img, render_scene_v(j, t - STARTS[j]), ease_in_out((t - STARTS[j]) / TR))
    if _vvig is None:
        yy, xx = np.mgrid[0:VH, 0:VW].astype(np.float32)
        r2 = ((xx - VW / 2) / (VW / 2)) ** 2 + ((yy - VH / 2) / (VH / 2)) ** 2
        _vvig = (1 - VIGNETTE * 0.7 * np.clip(r2, 0, 2) ** 1.4)[..., None].astype(np.float32)
    arr = np.asarray(img).astype(np.float32) * _vvig
    f = min(prog(t, 0, FADE_IN), 1 - prog(t, TOTAL - FADE_OUT, FADE_OUT))
    if f < 1:
        arr *= f
    return np.clip(arr, 0, 255).astype(np.uint8)


# ================================================================ segments (scenes rendered and kept separately)
# The video is written as one MP4 per scene in <name>_segments/ and then joined without
# re-encoding. Each segment has a fingerprint (the scene's code, how it looks at several moments,
# its timing, the previous scene, which it crossfades from, the brand and the engine); a segment
# whose fingerprint has not changed is reused, so changing one scene re-renders that scene and the
# start of the next one instead of the whole video.
SEGMENTS = bool(_config().get("segments", True))   # --segments / --no-segments override it per run


def _sha(*parts):
    import hashlib
    h = hashlib.sha1()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def _code_sig(fn, depth=0):
    """Source of a scene function and of what its closure holds (for factories like chapter())."""
    import inspect
    parts = [getattr(fn, "__qualname__", type(fn).__name__)]
    try:
        parts.append(inspect.getsource(fn))
    except (OSError, TypeError):
        pass
    for cell in getattr(fn, "__closure__", None) or ():
        try:
            v = cell.cell_contents
        except ValueError:
            continue
        if callable(v) and depth < 2:
            parts.append(_code_sig(v, depth + 1))
        else:
            parts.append(re.sub(r" at 0x[0-9a-fA-F]+", "", repr(v)))
    return "\n".join(parts)


def _scene_sig(i):
    """Fingerprint of scene i on its own: code, look at eight moments (catches changes in helpers,
    texts, translations and data the code reads), and timing."""
    sc = SCENES[i]
    looks = []
    for f in (0.0, 0.12, 0.25, 0.4, 0.55, 0.7, 0.85, 1.0):
        img = Image.new("RGB", (W, H))
        sc["fn"](Canvas(img), sc["D0"] * f, sc["D0"])
        looks.append(img.tobytes())
    timing = (round(sc["D"], 4), sc["D0"], sc["bars"], [round(x, 4) for x in sc["ka"]],
              [round(x, 4) for x in sc["kv"]])
    return _sha(_scene_id(i), _code_sig(sc["fn"]), *looks, repr(timing))


# Engine parts that never change a frame (page, subtitles, voice, checks, render control): editing them
# must not make every scene render again. Timing and narration are in each scene's own fingerprint.
OFF_FRAME = {
    "_brand_choice", "brand_dirs", "_brand_dir", "_page_brand_choice", "PAGE_BRAND_CHOICE", "PAGE_BRAND_FROM",
    "PAGE_BRAND_DIR", "VOICE", "configure_voice", "spoken", "synth_text", "make_pad", "build_audio", "_ts",
    "write_subtitles", "PAGE_TEXT", "chapter_time", "write_html", "_data_uri", "_page_brand", "PAGE", "add_link",
    "split_sentences", "load_script", "_from_script", "language", "check_scene_defs", "save_still",
    "contact_sheet", "SAFE", "MIN_TEXT", "_lum", "contrast", "brand_check", "lint", "_config", "SEGMENTS",
    "_sha", "_code_sig", "_scene_sig", "OFF_FRAME", "_code_only", "_global_sig", "_segment_plan",
    "render_segments", "_scene_index", "run", "_BLAS",
}


def _code_only(path):
    """A Python file without comments, docstrings, line-ending differences or OFF_FRAME parts."""
    import ast
    with open(path, "rb") as f:
        tree = ast.parse(f.read())

    def names(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return {node.name}
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            return {n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)}
        return set()
    tree.body = [n for n in tree.body if not (names(n) and names(n) <= OFF_FRAME)]
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and body
                and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            node.body = body[1:] or [ast.Pass()]
    return ast.dump(tree)


def _global_sig(vertical):
    """What every scene depends on: the engine's code (not its comments), the brand's files (not its
    notes), translations and video constants. Links are left out: a QR code shows in the scene's pixels."""
    parts = []
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("engine.py", "ui.py"):
        p = os.path.join(here, name)
        if os.path.isfile(p):
            parts.append(_code_only(p))
    parts.append(json.dumps(BRAND, sort_keys=True))
    if BRAND_DIR:
        for root, _, files in sorted(os.walk(BRAND_DIR)):
            for n in sorted(files):
                if n.lower().endswith((".md", ".txt")):
                    continue
                with open(os.path.join(root, n), "rb") as f:
                    parts.append(n.encode() + f.read())
    parts.append(repr(sorted(_TR.items())))
    parts.append(repr((W, H, VW, VH, FPS, TR, ZOOM, DRIFT, VIGNETTE, GRAIN, FADE_IN, FADE_OUT, vertical,
                       SEG_CRF)))
    return _sha(*parts)


SEG_CRF = "20"


def _segment_plan(vertical):
    """[(scene index, first frame, end frame, key)]: segment i holds the crossfade from scene i-1
    and scene i up to where scene i+1 starts."""
    g = _global_sig(vertical)
    sig = [_scene_sig(i) for i in range(len(SCENES))]
    plan = []
    for i in range(len(SCENES)):
        n0 = round(STARTS[i] * FPS)
        if i + 1 < len(SCENES):
            n1 = round(STARTS[i + 1] * FPS)
        else:   # measured from the segment start, so the rounding does not depend on its position
            n1 = n0 + round((TOTAL - STARTS[i]) * FPS)
        t0 = n0 / FPS
        crops = ""
        if vertical:
            crops = repr([VCROPS.get(_scene_id(j)) for j in (i - 1, i) if j >= 0])
        # Only the first and last seconds of the video fade: what matters is how close the segment is.
        to_end = min(TOTAL - t0, (n1 - n0) / FPS + FADE_OUT + 1)
        key = _sha(g, sig[i], sig[i - 1] if i else "-", n1 - n0,
                   f"{min(t0, FADE_IN + 1):.3f}", f"{to_end:.3f}", crops)[:12]
        plan.append((i, n0, n1, key))
    return plan


def render_segments(frame, target, audio, vertical=False, rerender=()):
    """Render missing or changed segments, reuse the rest, join them and add the audio."""
    import subprocess
    import time
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    folder = os.path.splitext(target)[0] + "_segments"
    os.makedirs(folder, exist_ok=True)
    print("Checking which scenes changed...")
    plan = _segment_plan(vertical)
    size = (VW, VH) if vertical else (W, H)
    keep, files, done = set(), [], []
    t_start = time.time()
    for i, n0, n1, key in plan:
        sid = _scene_id(i)
        name = f"{i:02d}_{sid}_{key}.mp4"
        path = os.path.join(folder, name)
        keep.add(name)
        files.append(path)
        if os.path.exists(path) and not ({"all", sid} & set(rerender)):
            print(f"  segment {i:02d} {sid:<6} reused")
            continue
        t0 = time.time()
        tmp = path[:-4] + ".part.mp4"
        w = imageio_ffmpeg.write_frames(tmp, size, fps=FPS, codec="libx264", quality=None, macro_block_size=1,
                                        output_params=["-crf", SEG_CRF, "-preset", "medium"],
                                        ffmpeg_log_level="error")
        w.send(None)
        for f in range(n0, n1):
            w.send(np.ascontiguousarray(frame(f / FPS)))
        w.close()
        os.replace(tmp, path)       # only complete segments ever carry a final name
        done.append(sid)
        print(f"  segment {i:02d} {sid:<6} rendered: {(n1 - n0) / FPS:5.1f}s of video in {time.time() - t0:5.1f}s")
    for old in os.listdir(folder):
        if old.endswith(".mp4") and old not in keep:
            os.remove(os.path.join(folder, old))
    lst = os.path.join(folder, "_concat.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for p in files:
            f.write("file '" + os.path.abspath(p).replace("\\", "/").replace("'", "'\\''") + "'\n")
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst]
    if audio:
        cmd += ["-i", audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "copy", "-movflags", "+faststart", "-t", f"{plan[-1][2] / FPS:.3f}", target]
    subprocess.run(cmd, check=True)
    print(f"Segments: {len(plan) - len(done)} reused, {len(done)} rendered"
          + (f" ({', '.join(done)})" if done else "") + f", {time.time() - t_start:.0f}s in total. Kept in {folder}")


# ================================================================ command line
def unbuffered():
    """Progress lines reach a redirected log as they are printed (python x.py *> render.log would
    otherwise show nothing until the end, and a long run would look stuck)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except (AttributeError, ValueError):
            pass


def _scene_index(x):
    return SCENE_IDS.index(x) if x in SCENE_IDS else int(x)


def run(scene_defs, out, title, chapters=None, lang="en", argv=None, script=None, vcrops=None):
    """Entry point for the video code.

    scene_defs: (fn, D0, bars, [(cue, sentence), ...]) entries, or with script=Script:
                (scene_id, fn, D0, bars, [cue per sentence]) entries whose narration is read
                from the script's **Voice:** line for that id.
    chapters:   [(scene index or id, label)]; None with a script = one per "## Chapter" heading.
    vcrops:     {scene id: [[x0, y0, x1, y1], ...]} regions stacked in the vertical version.

    Options:
      (none)                  full render: MP4 + _audio.wav + .srt + .vtt + .html
      --vertical              1080x1920 version for phones (<out>_vertical.mp4); the page switches to it
      --preview DIR           one PNG per scene (its final state) + DIR/_sheet.png with all of them
      --scene N|ID DIR        five PNGs across that scene + DIR/_sheet_<scene>.png (animation mid-way)
      --stills DIR T [T ...]  PNGs at absolute seconds
      --lint                  check timing and layout only (seconds, no voice)
      --audio-only            narration WAV + subtitles + HTML, no video
      --fps N, --no-music, --grain, --silent (no narration, original timing)
      --no-segments           render in one pass instead of scene by scene (segments are the default:
                              unchanged scenes are reused from <out>_segments/ on the next render)
      --rerender ID [ID ...]  render these scenes again even if their fingerprint did not change ('all')
      --lang xx               read by language() in the video code, before run()
    """
    global GRAIN
    unbuffered()
    ap = argparse.ArgumentParser(description=run.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=out)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--vertical", action="store_true")
    ap.add_argument("--preview", metavar="DIR")
    ap.add_argument("--scene", nargs=2, metavar=("N", "DIR"))
    ap.add_argument("--stills", nargs="+", metavar="DIR_THEN_SECONDS")
    ap.add_argument("--audio-only", action="store_true")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--grain", action="store_true")
    ap.add_argument("--silent", action="store_true")
    ap.add_argument("--lint", action="store_true", help="only check layout and timing, no voice, no render")
    ap.add_argument("--brand", help="none, a brand name or a brand folder (read when the engine is imported)")
    ap.add_argument("--page-brand", help="brand of the HTML page only (default: the video's brand)")
    seg = ap.add_mutually_exclusive_group()
    seg.add_argument("--segments", dest="segments", action="store_true", default=None,
                     help="render scene by scene into <out>_segments/ and reuse unchanged ones (default)")
    seg.add_argument("--no-segments", dest="segments", action="store_false",
                     help="render the whole video in one pass, keeping nothing")
    ap.add_argument("--rerender", nargs="+", metavar="ID", default=[],
                    help="render these scenes again even if unchanged (scene ids, or 'all')")
    args = ap.parse_args(argv)
    global FPS
    FPS = args.fps
    GRAIN = args.grain
    VCROPS.update(vcrops or {})
    print(f"Brand: {BRAND_NAME}" + (f" ({BRAND_DIR})" if BRAND_DIR else "") + f", chosen by {BRAND_FROM}")
    if PAGE_BRAND_DIR != BRAND_DIR:
        print(f"Page brand: {os.path.basename(PAGE_BRAND_DIR) if PAGE_BRAND_DIR else 'neutral'}, "
              f"chosen by {PAGE_BRAND_FROM}")
    for wmsg in brand_check() + sorted(set(FONT_WARNINGS)):
        print("  BRAND", wmsg)

    defs, ids, notes = _from_script(scene_defs, script)
    SCENE_DEFS[:] = defs
    SCENE_IDS[:] = ids
    for n in notes:
        print("  SCRIPT", n)
    if chapters is None:
        chapters = []
        if script and script.chapters:
            if ids and (not script.chapters[0][2] or script.chapters[0][2] != ids[0]):
                chapters.append((0, {"es": "Inicio", "bg": "Начало"}.get(lang, "Intro")))
            chapters += [(cid, f"{num} · {ttl}") for num, ttl, cid, _ in script.chapters if cid in ids]
    chapters = [(_scene_index(i), lab) for i, lab in chapters]
    check_scene_defs()
    problems = lint()
    print(f"Layout lint: {len(problems)} warning(s)")
    for p in problems:
        print("  LINT", p)
    if args.lint:
        return
    print("Building timeline" + ("" if args.silent else " and narration") + "...")
    build_timeline(not args.silent)
    print(f"Total length: {TOTAL:.1f}s ({TOTAL / 60:.1f} min), voice {VOICE['engine']}:{VOICE['voice']}")
    for i, lab in chapters:
        print(f"  chapter {chapter_time(i):6.1f}s  {lab}")

    frame = make_frame_v if args.vertical else make_frame
    vtag = "v_" if args.vertical else ""
    shots = []
    if args.preview:
        shots = [(args.preview, min(STARTS[i] + sc["D"] - TR - 0.15, TOTAL - FADE_OUT - 0.1), f"{vtag}s{i:02d}")
                 for i, sc in enumerate(SCENES)]   # last scene: before the final fade-out
    elif args.scene:
        n, d = _scene_index(args.scene[0]), args.scene[1]
        sc = SCENES[n]
        shots = [(d, STARTS[n] + TR + (sc["D"] - 2 * TR - 0.15) * f, f"{vtag}s{n:02d}_{int(f * 100):03d}")
                 for f in (0.0, 0.25, 0.5, 0.75, 1.0)]
    elif args.stills:
        shots = [(args.stills[0], float(x), f"{vtag}t") for x in args.stills[1:]]
    if shots:
        made = []
        for d, tt, tag in shots:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, f"{tag}_{tt:07.2f}s.png")
            Image.fromarray(frame(tt)).save(p)
            made.append((p, tag, tt))
            print("saved", p)
        cols, tw = (5, 380) if args.vertical else (3, 640)
        if args.preview:
            items = [(p, f"{i:02d} {ids[i]} {getattr(SCENES[i]['fn'], '__name__', '')}  {tt:.0f}s")
                     for i, (p, _, tt) in enumerate(made)]
            print("CONTACT SHEET", contact_sheet(items, os.path.join(args.preview, f"_{vtag}sheet.png"), cols, tw))
        elif args.scene:
            items = [(p, f"{ids[n]}  {k * 25}%  {tt:.1f}s") for k, (p, _, tt) in enumerate(made)]
            print("CONTACT SHEET", contact_sheet(items, os.path.join(args.scene[1], f"_{vtag}sheet_{ids[n]}.png"), cols, tw))
        return

    base = os.path.splitext(args.out)[0]
    vout = base + "_vertical.mp4"
    audio = None
    if not args.silent:
        audio = base + "_audio.wav"
        if not (args.vertical and os.path.exists(audio)):
            build_audio(audio, music=False if args.no_music else None)
        write_subtitles(base)
        write_timing(base, title, lang, chapters)
        has_v = args.vertical or os.path.exists(vout)
        write_html(base + ".html", title, os.path.basename(args.out), os.path.basename(base) + ".vtt",
                   chapters, lang, os.path.basename(vout) if has_v else None)
        print("saved", audio, base + ".srt", base + ".vtt", base + ".html", base + "_scenes.json")
        if args.audio_only:
            return
    target = vout if args.vertical else args.out
    if SEGMENTS if args.segments is None else args.segments:
        render_segments(frame, target, audio, args.vertical, args.rerender)
        print("Done:", target)
        return
    from moviepy import AudioFileClip, VideoClip
    clip = VideoClip(frame_function=frame, duration=TOTAL)
    if audio:
        clip = clip.with_audio(AudioFileClip(audio).with_duration(TOTAL))
    clip.write_videofile(target, fps=args.fps, codec="libx264", audio=bool(audio), audio_codec="aac",
                         audio_bitrate="192k", threads=4, preset="medium",
                         ffmpeg_params=["-crf", "20", "-movflags", "+faststart"])
    print("Done:", target)
