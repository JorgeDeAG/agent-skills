# Engine API (`scripts/engine.py`)

Import it as `import engine as E` after putting `ENGINE` on `sys.path` (the template does this).
Import the engine **before numpy**: it limits numpy to one thread, without which numpy fails to start
on a PC short of memory ("OpenBLAS error: Memory allocation still failed").

## Contents
1. Scene contract
2. Canvas and layout grid
3. Animation helpers
4. Widgets
5. Icons
6. Colours and fonts
7. Voice
8. Timeline, SCENE_DEFS and run()

## 1. Scene contract

A scene is a function `fn(c, t, D)`:

- `c` is a `Canvas` over a 1920x1080 image whose background (gradient, grid, particles) is already drawn.
- `t` is **animation time** in seconds, from 0 to `D0` (the animation length you declared).
  The engine stretches the scene to fit the narration and warps `t` so that each cue second
  you wrote in SCENE_DEFS is reached exactly when its sentence starts. So write the animation
  as if it lasted D0 seconds and put each reveal at its cue: `appear(t, cue)`.
- `D` is D0. The function must be pure: draw everything from `t`, keep no state between calls
  (frames are rendered out of order during previews and crossfades).

Factories that return scenes: `E.chapter(num, title, sub, word="CHAPTER")`, `E.cold_open(lines, icons)`
(icons: 2 to 4 names that evoke the topic; one line on screen at a time),
`E.closing(line1, line2, thanks="Thank you")`.

A chapter card is narrated on its own: the voice reads "Chapter 2. Your password." from the script's
matching `## Chapter 2, ...` heading (so it follows the script's language and gets a subtitle), or from
the card's `word` and `title` through `translate()` without one. A `**Voice:**` line under a
`## CH2, ...` scene in the script replaces it.

## 2. Canvas and layout grid

| Method | Notes |
|---|---|
| `c.text((x, y), s, size, weight="regular", color=WHITE, a=1.0, anchor="la")` | Pillow anchors: `la` left-top, `lm` left-middle, `mm` centre, `ma` centre-top, `rm` right-middle |
| `c.textw(s, size, weight)` | width in px, to place things after a label |
| `c.para(x, y, s, size, weight, color, a, maxw, lh=None)` | wrapped left-aligned paragraph, returns the y after it |
| `c.para_c(cx, y, ...)` | same, centred on cx |
| `c.box([x0, y0, x1, y1], a=1.0, fill=CARD, outline=LINE, r=None, width=2)` | card in the brand's shape; explicit `r` = rounded; `fill=None` for outline only |
| `c.circle(cx, cy, r, fill=None, outline=None, a=1.0, width=3)` | |
| `c.line([(x, y), ...], color, a=1.0, width=3)` | polyline |
| `c.d` / `c.img` | raw `ImageDraw` (RGBA) / `Image`, for polygons, arcs, `glow`, `stamp` |

Grid that reads well at 1080p:

- `header(c, t, kicker, title, color)` occupies y 60 to 210 (kicker 24 px caps, title 56 px bold, underline).
- Content: x 120 to 1800, y 250 to 980. Letterbox bars: `NORMAL` 48 px, `CINE` 130 px top and bottom.
- Three columns: `x = 120 + k * 573`, width 533. Four: `x = 120 + k * 430`, width 400.
  Two: `x = 120 + k * 860`, width 820. Rows of cards: 90 to 140 px apart.
- Sizes: titles 28 to 32 bold, body 20 to 24 regular in MUTED, big numbers 60 to 80 bold.
  Below 18 px is hard to read on a laptop.
- Width estimate (Segoe UI): regular ≈ 0.5 × size per character, bold ≈ 0.55 × size. A 27 px bold
  title of 34 characters is about 510 px. `--lint` measures it exactly.

## 3. Animation helpers

| Helper | Use |
|---|---|
| `prog(t, start, dur=0.6)` | 0 → 1 linearly between start and start+dur |
| `appear(t, start, dur=0.6)` | eased prog, the usual alpha for a reveal |
| `rise(t, start, dy=30)` | `(alpha, y_offset)`: fade in while rising; add the offset to y |
| `ease_out`, `ease_in_out`, `ease_back(x)` | easings; ease_back overshoots (pop-in for circles) |
| `lerp(a, b, x)`, `mix(c1, c2, x)` | numbers / colours |
| `typed(s, t, start, cps=40)` | typewriter substring |
| `count(t, start, n)` | integer counting up to n |
| `math.sin(t * k)` | continuous motion: pulses, rotating gears (`ang=t`) |

Patterns: reveal sequence `appear(t, 0.5 + k * 0.4)`; something that turns on at a cue
`on = t > cue`; a switch `sw = ease_in_out(prog(t, cue, 0.8))` then `mix(OLD, NEW, sw)`.

## 4. Widgets

| Widget | Notes |
|---|---|
| `header(c, t, kicker, title, color=ACCENT)` | top-left section header, animates itself |
| `pill(c, x, y, s, size, col, a, center=False, h=None, pad=14)` | rounded tag; returns its right x, so pills can be chained |
| `numdot(c, cx, cy, r, n, col, a)` | filled circle with a number |
| `arrow(c, p0, p1, col, a, width=4)` | line with arrow head |
| `chevrons(c, x, y, t, col, a, span=60)` | animated `>>>`, means "becomes / goes to" |
| `flow_dots(c, p0, p1, t, col, a, n=3)` | dots travelling along a line: data flowing |
| `dashed(c, p0, p1, col, a, offset=t*40)` | dashed line, animate with offset |
| `glow(c.img, cx, cy, r, col, a)` | soft light behind something; use `dark(col, 0.45)` |
| `spinner(c, cx, cy, r, t, col, a)` | busy indicator |
| `cursor(c, x, y, a)` | mouse pointer, for UI walkthroughs |
| `stamp(c.img, cx, cy, text, col, scale, a)` | rubber stamp ("APPROVED") |
| `app_icon(c, cx, cy, s, col, letter, a)` | Microsoft-style tile: `app_icon(..., EXCEL, "X")` |
| `tracked(c, cx, y, s, size, weight, col, a, spacing)` | letter-spaced centred title |

## 5. Icons

`icon(name, c, cx, cy, size, col, a, **kw)` or the `ic_*` functions directly. Names:
`envelope, doc, gear (ang=), person, check (p= draw progress), cross (p=), db, folder, clock (ang=),
lock, server (t=), calendar, table, idcard, search, ticket, bell`.
Register your own: write `ic_x(c, cx, cy, s, col, a=1.0)` and `E.ICONS["x"] = ic_x`.

## 6. Colours and fonts

`BG_TOP, BG_BOT, CARD, CARD_HI, LINE, WHITE (main text), MUTED, DIM, ACCENT, INDIGO (second accent),
GREEN, AMBER, RED, PRIMARY (the brand's own colour), PAPER, INK, TEAMS, EXCEL, WORD, OUTLOOK, SHAREPOINT`.
The active brand sets their values (`brands/README.md`), so always draw with these names, not
literal colours; only the product colours (TEAMS, EXCEL...) never change. Meaning stays consistent
within a video: GREEN good / done / recommended, AMBER attention / today / waiting, RED risk / wrong,
ACCENT neutral highlight. A tinted card: `fill=mix(GREEN, CARD, 0.9)`.

Weights: `regular, semibold, bold, mono` (the brand's font, else Segoe UI / Consolas, falling back to
Arial or DejaVu). Use `mono` for file names, paths, IDs and code.

Brand helpers: `E.BRAND_NAME`, `E.accent_bar(c, [x0, y0, x1, y1], a)` (thin rule in the brand
gradient), `E.draw_logo(c.img, x, y, height, a, variant="on_dark"|"on_light")` (returns its box, None
without a logo), `E.brand_image("chapter")` (a brand background at 1920x1080, or None),
`E.contrast(col1, col2)` (WCAG ratio). `c.box()` without `r` takes the brand's card shape (rounded
or chamfered); pass `r` for elements that must stay rounded.

## 7. Voice

```python
E.configure_voice("piper", "en_US-ryan-high", length_scale=1.02, pron=[(r"\bSQL\b", "sequel")])
E.configure_voice("edge", "bg-BG-BorislavNeural", rate="+0%")   # cloud: text goes to Microsoft
# + the brand's pron_<lang>.json (lang from the voice name, or lang="bg"); brand_rules=False leaves it out.
# Rules are reordered so a longer phrase precedes a shorter one it contains (E.order_pron).
```

`pron` rules are regexes applied to the spoken text only. Every sentence is cached in
`~/.cache/explainer-video/tts_cache`, keyed by engine, voice, settings and the final spoken text.

## 8. Timeline, SCENE_DEFS and run()

```python
SCRIPT = E.load_script("script_en.md")          # narration by scene id (see tutorials.md §1-2)
SCENE_DEFS = [
    ("E03", scene_fn, D0, E.NORMAL or E.CINE, [cue_seconds_per_sentence, ...]),
    # or, without a script: (scene_fn, D0, bars, [(cue_seconds, "Sentence."), ...])
]
E.run(SCENE_DEFS, out="name.mp4", title="Page title", lang="en", script=SCRIPT,
      chapters=None,          # None: from the script's "## Chapter" headings; or [(index or id, label)]
      vcrops=None)            # {id: [[x0, y0, x1, y1], ...]} for --vertical (tutorials.md §5)
```
Also in the engine: `E.add_link(key, label, url, scenes)` and `E.qr(c, key, cx, cy, size, a)`
(§4 of tutorials.md), `E.translate(table)` and `E.language(default)` (§6), `E.tr(s)`.

- Scene length = max(D0, 0.6 + voice + 0.3 per pause + 1.1). Consecutive scenes crossfade 0.9 s.
- Cues must increase and be < D0 - 0.9. A cue with no visual change is fine; a visual change
  with no sentence will still happen at its animation time, warped proportionally.
- `CINE` bars suit chapter cards, cold open and closing; `NORMAL` suits content.
- `lang` picks the HTML page texts (`en`, `es`, `bg`; add more in `PAGE_TEXT`).
- Command line options: see `run.__doc__` or the docstring of the template
  (`--lint`, `--preview DIR`, `--scene ID DIR`, `--stills`, `--vertical`, `--audio-only`, `--lang`,
  `--brand`, `--page-brand` (the HTML page only), `--no-segments`, `--rerender ID ...|all`).
- Renders are scene by scene into `<out>_segments/`, reused while a scene's fingerprint (code, look at
  eight moments, timing, previous scene, brand, engine) is unchanged. A scene must therefore draw only
  from `t` and its own data: no randomness without a fixed seed, no reading files that change between
  renders without that showing on screen at the sampled moments (otherwise use `--rerender`).
- Scene length is rounded up to whole frames; camera direction and background phase follow the scene id.
- Symbols `✓ ✗ ↺ ▾ ⋮` are drawn with Segoe UI Symbol automatically, so they can be used in labels.

### Timing file and HTML presentations

Every narration run (`--audio-only` or a full render) also writes `<out>_scenes.json`: duration, transition, voice,
and per scene its id, start, end, length, whether it is a chapter card and every spoken sentence with
its start and end. Tools that follow the narration read it instead of the console log. HTML
presentations (`scripts/presentation.py`, `references/html-presentations.md`) are built from it.

