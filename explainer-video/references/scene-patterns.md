# Scene patterns

Layouts that have been used in real videos and render cleanly at 1080p. Adapt the data and
cues; keep the geometry unless lint or a preview says otherwise. All assume
`from engine import *`-style names as in the template.

Choose by what the narration is doing:

| The narration... | Pattern |
|---|---|
| lists 3 or 4 parallel ideas | A. Cards |
| contrasts problems and fixes, before and after | B. Before → after rows |
| walks through ordered steps or phases | C. Step timeline |
| explains who talks to whom, data flows | D. Hub and spokes |
| gives a checklist or procedure with durations | E. Checklist that ticks itself |
| compares quantities or durations | F. Bars / Gantt |
| reports several facts with a status each | G. Status rows |
| asks for decisions, open questions | H. Numbered grid |

## A. Cards (3 columns)

```python
CARDS = [(0.5, GREEN, "check", "Title", "Body of about twelve words."), ...]   # (cue, colour, icon, title, body)

def s_cards(c, t, D):
    header(c, t, "1 · Section", "Headline of the scene")
    for k, (st, col, ic, title, desc) in enumerate(CARDS):
        a, dy = rise(t, st, 40)
        x, y = 120 + k * 573, 270 + dy
        c.box([x, y, x + 533, y + 480], a, outline=col)
        glow(c.img, x + 266, y + 140, 100, dark(col, 0.45), a * 0.8)
        icon(ic, c, x + 266, y + 140, 96, col, a)
        c.text((x + 266, y + 260), title, 30, "bold", WHITE, a, anchor="mm")
        c.para_c(x + 266, y + 310, desc, 22, "regular", MUTED, a, 450)
```
Four cards: `x = 120 + k * 430`, width 400, `para_c` maxw 340.

## B. Before → after rows

```python
ROWS = [("Problem title", "detail", "Fix title", "detail"), ...]   # up to 5 rows

def s_rows(c, t, D):
    header(c, t, "2 · Why change", "Five risks today, five fixes")
    left = [0.5, 2.6, 3.6, 5.2, 6.0]          # cue for each problem
    for k, (l1, l2, r1, r2) in enumerate(ROWS):
        y = 262 + k * 142
        a = appear(t, left[k]); xo = (1 - a) * -40
        c.box([120 + xo, y, 860 + xo, y + 112], a, outline=RED)
        ic_cross(c, 165 + xo, y + 56, 34, RED, a, p=prog(t, left[k] + 0.2, 0.4))
        c.text((205 + xo, y + 38), l1, 27, "bold", WHITE, a, anchor="lm")
        c.text((205 + xo, y + 78), l2, 20, "regular", MUTED, a, anchor="lm")
        ra = appear(t, 7.4 + k * 0.2)       # all fixes on the last sentence's cue
        chevrons(c, 900, y + 56, t + k * 0.2, GREEN, ra, 70)
        c.box([1060, y, 1800, y + 112], ra, outline=GREEN, fill=mix(GREEN, CARD, 0.9))
        ic_check(c, 1105, y + 56, 34, GREEN, ra, p=prog(t, 7.6 + k * 0.2, 0.4))
        c.text((1145, y + 38), r1, 27, "bold", WHITE, ra, anchor="lm")
        c.text((1145, y + 78), r2, 20, "regular", MUTED, ra, anchor="lm")
```
Titles here fit about 40 characters at 27 px. A progress bar can replace a detail line:
`c.box([x, y+68, x+400, y+88], a, fill=CARD_HI, outline=None, r=10)` then the filled part on top.

## C. Step timeline (up to 8 nodes)

```python
STEPS = [("lock", "Prerequisites", "1 to 5 days"), ...]

def s_steps(c, t, D):
    header(c, t, "3 · The plan", "Six phases")
    xs = [170 + i * 225 for i in range(len(STEPS))]   # 8 nodes; use 200 + i*253 for 7
    y = 560
    g = ease_in_out(prog(t, 0.4, 1.0))
    c.line([(xs[0], y), (lerp(xs[0], xs[-1], g), y)], LINE, 1, 6)
    px = lerp(xs[0], xs[-1], ease_in_out(prog(t, 2.6, 4.0)))   # progress sweeps with the narration
    c.line([(xs[0], y), (px, y)], ACCENT, 1, 6)
    for i, x in enumerate(xs):
        sc = ease_back(prog(t, 0.4 + i * 0.12, 0.6)); al = clamp(sc)
        active = px >= x - 1
        c.circle(x, y, 48 * sc, fill=ACCENT if active else CARD, outline=ACCENT, a=1, width=4)
        c.text((x, y), str(i), 34, "bold", BG_TOP if active else WHITE, al, anchor="mm")
        ic, l1, l2 = STEPS[i]
        icon(ic, c, x, y - 118, 52, ACCENT if active else MUTED, al)
        c.text((x, y + 85), l1, 24, "semibold", WHITE, al, anchor="mm")
        c.text((x, y + 118), l2, 19, "regular", MUTED, al, anchor="mm")
```
Node labels must stay under about 200 px (16 characters at 24 px). A bracket above a group of
nodes with a caption explains "these happen in parallel" or "out of hours".

## D. Hub and spokes (who connects to what)

Left source box → central node → 3 cards on the right, joined by lines with `flow_dots`:

```python
def s_hub(c, t, D):
    header(c, t, "1 · Today", "Everything runs through one account", AMBER)
    cx, cy = 960, 560
    a = appear(t, 0.4)
    c.circle(cx, cy, 105, fill=CARD, outline=AMBER, a=a, width=5)
    ic_person(c, cx, cy + 8, 110, AMBER, a)
    c.text((cx, 710), "user@company.com", 30, "bold", WHITE, a, anchor="mm")
    b = [120, 440, 560, 680]; c.box(b, appear(t, 0.5), outline=ACCENT)        # source
    arrow(c, (575, cy), (840, cy), LINE, appear(t, 1.2)); flow_dots(c, (575, cy), (840, cy), t, ACCENT, appear(t, 1.2))
    for k, (st, title, desc, col, letter) in enumerate(TARGETS):               # 3 targets
        a2, dy = rise(t, st); y = 270 + k * 225 + dy
        c.line([(1062, cy), (1300, y + 95)], LINE, a2, 3)
        flow_dots(c, (1062, cy), (1300, y + 95), t + k * 0.3, AMBER, a2, n=2)
        c.box([1300, y, 1800, y + 190], a2, outline=col)
        app_icon(c, 1360, y + 58, 56, col, letter, a2)
        c.text((1410, y + 58), title, 30, "bold", WHITE, a2, anchor="lm")
        c.para(1335, y + 102, desc, 21, "regular", MUTED, a2, 440)
```
For "two processes must not run together", draw the source, two process boxes, and red outcome
cards that appear one per cue; at the last cue switch the old one off (`sw` blend, alpha down,
an "OFF" pill in a free corner) and replace the red cards with one green result.

## E. Checklist that ticks itself

```python
def s_checklist(c, t, D):
    header(c, t, "9 · Cutover", "Seven steps in one window", AMBER)
    for k, (txt, dur) in enumerate(STEPS):
        y = 262 + k * 94
        done = t > 1.6 + k * 0.9; cur = not done and t > 0.7 + k * 0.9
        c.box([120, y, 1100, y + 80], appear(t, 0.5 + k * 0.12), r=14,
              outline=GREEN if done else (ACCENT if cur else LINE), fill=CARD_HI if cur else CARD)
        if done:
            c.circle(168, y + 40, 22, fill=GREEN); ic_check(c, 168, y + 40, 26, BG_TOP)
        else:
            numdot(c, 168, y + 40, 22, k + 1, ACCENT if cur else MUTED, 1)
        c.text((212, y + 40), txt, 24, "semibold", WHITE, 1, anchor="lm")
        c.text((1075, y + 40), dur, 21, "regular", MUTED, 1, anchor="rm")
```
The right column (x 1160 to 1800) holds 3 cards of 196 px for the "important" notes, each on its cue.

## F. Bars and Gantt

```python
x0, unit = 400, 115                                  # px per week (or per day)
for k, (name, a_val, b_val, col) in enumerate(ROWS):
    yy = 620 + k * 92; a = appear(t, st[k]); p = ease_out(prog(t, st[k] + 0.1, 1.2))
    c.text((120, yy + 30), name, 27, "semibold", WHITE, a, anchor="lm")
    c.box([x0, yy, x0 + unit * b_val * p, yy + 60], a, fill=mix(col, CARD, 0.7), outline=None, r=10)
    c.box([x0, yy, x0 + unit * a_val * p, yy + 60], a, fill=col, outline=None, r=10)
    c.text((x0 + 18, yy + 30), f"{a_val} weeks", 21, "bold", BG_TOP, a * clamp(p * 3 - 2), anchor="lm")
for wk in range(0, 13, 2):                           # axis
    c.text((x0 + wk * unit, 936), f"{wk} wk", 18, "regular", MUTED, 1, anchor="mm")
```
Put labels inside the bar only when the bar is long enough; otherwise right after it.
A range (2.5 to 3 days) = solid bar to the low value plus a hatched outline to the high value.

## G. Status rows

Full-width rows (x 120 to 1800, height 100, 122 apart): icon, name (28 bold) at x+105,
explanation (22 MUTED) at x+660, and a status `pill` right-aligned with
`pill(c, 1770 - c.textw(s, 21, "semibold") - 40, y + 27, s, 21, col, a, h=46, pad=20)`.
Highlight the one that needs action with an AMBER outline and a pulsing `glow`.

## H. Numbered grid (decisions, questions)

2 × 3 cards, `x = 120 + (k % 3) * 570`, `y = 280 + (k // 3) * 320`, 540 × 280: `numdot` top-left,
question in 29 bold `para` (maxw 470), hint in 21 MUTED below (GREEN for the recommended answer).
Outline the newest card in AMBER for one second after it appears so the eye follows the narration.

## Cinematic pieces

- `E.cold_open([(0.8, 3.4, "Hook line.", WHITE), (4.0, 6.5, "Second line.", WHITE), (7.1, 99, "The stake.", AMBER)],
  icons=("doc", "gear", "check"))` with the same sentences as narration. Three short lines, under 45
  characters each. **Pick 2 to 4 icons that evoke the topic**: envelopes suit a mailbox process, not an
  installation (`laptop, gear, drive`), onboarding (`person, calendar, check`), security (`lock, shield,
  idcard`, with `import ui`) or finance (`table, db, doc`).
- `E.chapter("II", "What depends on it", "Credentials, code and stored data")`: the title is
  letter-spaced at 92 px, so keep it under about 26 characters.
- `E.closing("Same automation.", "No longer tied to one person.")`: two lines under 30 characters.
