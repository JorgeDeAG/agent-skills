# Script-driven videos and tutorials

Read this when the video comes from (or should start with) a script file, when it shows
recreated app screens ("tap here, then type this"), links or QR codes, a phone version, or
more than one language. Starter: `assets/template_tutorial.py` + `assets/script_template.md`.

## Contents
1. The script file
2. Connecting scenes to the script
3. Recreated screens (`ui.py`)
4. Links and QR codes
5. Vertical version for phones
6. Several languages from one video's code

## 1. The script file

A Markdown file is the source of truth for the narration. The person reviews and edits plain
text; the video code only draws. Changing a sentence later means editing the .md and
re-running: only that sentence is synthesised again.

```markdown
# Title, then free notes: source, voice, audience, takeaway, pronunciation notes

## E00, Opening
**Screen:** what is shown (for the reviewer, never spoken)
**Voice:** What the narrator says. Each sentence becomes one cue.

## Chapter 1, Your password            ("## Capítulo 1, ..." also works)

## E03, Change the temporary password
**Screen:** browser with the password page; QR on the right.
**Voice:** If you were given a temporary password, change it first. Open this page and type it.
```

- Scene ids: letters + number (+ optional letter): `E03`, `E18b`. Keep them stable: chapters,
  links and vertical crops refer to them.
- `**Pantalla:**`/`**Voz:**` and `**Екран:**`/`**Глас:**` are accepted; a Voice text may continue on
  the next lines until a blank line.
- **When the person brings a script, it is theirs: use every Voice line verbatim.** Typos or
  facts that look wrong are raised with them, not silently fixed. Screen lines are direction;
  follow them unless they cannot work, and say what you changed.
- **When there is no script**, write one from the document (`script_template.md`) and show it to the
  person before writing any scene code, unless they asked for the finished video without review.
  It is the cheapest moment to change content, tone and length.
- Tone and register belong in the script notes (e.g. Argentine "vos", Spain "tú", formal English)
  and the voice must match them (an Argentine voice for "vos").

## 2. Connecting scenes to the script

```python
SCRIPT = E.load_script(os.path.join(HERE, "script_es.md"))
SCENES = [
    ("E00", E.cold_open([...]), 6.0, E.CINE, [0.8, 3.0]),       # cue per sentence of E00's Voice
    ("CH1", E.chapter("1", "Tu contraseña", "Solo si es temporal", "CAPÍTULO"), 3.4, E.CINE, []),
    ("E03", s_password, 6.0, E.NORMAL, [0.3, 3.4]),
]
E.run(SCENES, out=..., title=..., lang="es", script=SCRIPT, vcrops=VCROPS)
```

- Ids not in the script (`CH1`) have no narration, except chapter cards: the voice reads the title of
  the matching `## Capítulo 1, ...` heading ("Capítulo 1. Tu contraseña."), with its subtitle. A Voice scene left out of `SCENES` is reported.
- Wrong number of cues → the engine spreads them evenly and prints `SCRIPT ...`: fix the list so
  each visual change lands on its sentence.
- `chapters=None` (default) builds the chapter buttons from the `## Chapter` headings.
- `--scene E03 previews` accepts ids.

## 3. Recreated screens (`ui.py`)

`import ui as U` (it lives next to the engine). Light palette: `U.WBLUE, PAPER, SOFT, GRAYT, LGRAY`.

| Function | Returns / use |
|---|---|
| `U.phone(c, cx, cy, a)` | screen rect of a 380x780 phone; draw the app inside it |
| `U.laptop(c, cx, top, screen_w, a)`, `U.big_laptop(c, a)` | screen rect |
| `U.browser(c, box, url, a, tab="")` | page rect under the address bar |
| `U.window(c, box, title, a)` | content rect of a desktop app window |
| `U.terminal(c, box, title, a)` + `U.term_lines(c, area, t, [(start, text, kind)], a, size, prompt)` | PowerShell / Claude Code / shell window; "cmd" lines are typed after the prompt, "out"/"ok"/"note"/"err" appear coloured. Size the box to its lines (lint flags a mostly empty one) |
| `U.setup_card(c, screen, a, title, sub, illus)` | Windows-style first-run page; dict with x, y, x1, y1 |
| `U.setup_button(z, idx)` | box of the idx-th button from the right of a setup card |
| `U.button(c, box, label, a, primary=True)`, `U.field(c, box, label, value, a, focus, password)` | controls |
| `U.toggle`, `U.checkbox`, `U.listbox`, `U.progress`, `U.app_tile` | more controls; app_tile = neutral app icon |
| `U.highlight(c, box, t, start)` | pulsing frame around what to click, from `start` |
| `U.tap(c, x, y, t, start)` | finger/click approaching, ripple at `start` |
| `U.tag(c, cx, y, text, a)` | dark pill under a button: translation or hint |
| `U.step_tracker(c, t, steps, current)` | "✓ 1 Password · 2 Phone · 3 Laptop" pills at the top right |
| `U.caption_steps(c, t, [(start, text, hint)], x, y)` | numbered instructions beside a device |

Extra icons registered for `icon()`: `phone, wifi, power, plug, drive, shield, laptop`.

How tutorial scenes read well:
- Device on the left (or centre), instruction on the right (`caption_steps`), one action per cue:
  the field fills (`E.typed`) or the button pulses (`highlight`) and is tapped (`tap`) when the
  voice says it.
- Recreate screens generically: real wording of buttons, but neutral colours and tiles, sample data
  (`firstname.lastname@company.com`), no real logos or screenshots of third-party products.
- If the app is in another language than the video (e.g. Windows in English, video in Spanish),
  show the real button text and the translation in a `tag` under it; the voice says the translation.

## 4. Links and QR codes

```python
E.add_link("password", "Change password", "https://login.example.com/password", scenes=["E03"])
...
E.qr(c, "password", 1480, 520, 300, a)       # inside the scene; needs the `segno` package
```
The HTML page shows a button per link that lights up while its scenes play, so someone watching
on the phone taps it and someone watching on a computer scans the QR. Show the URL as text under
the QR too.

## 5. Vertical version for phones

`python video.py --vertical` renders `<out>_vertical.mp4` (1080x1920) from the same scenes and the
same audio; the page switches to it on phones held upright. Each landscape scene is cut into
regions stacked top to bottom:

```python
VCROPS = {
    "E03": [[100, 50, 1820, 215],      # header
            [120, 260, 1140, 960],     # the browser
            [1290, 330, 1670, 760]],   # the QR
    "E18": lambda t: [[...]] if t < 8.0 else [[...]],   # crops can change during the scene
}
```
Without crops: CINE scenes keep their centre band; others keep the header and the content area
scaled down (often too small: give crops to every content scene). A region is scaled up to 1.6x
at most and all regions shrink together if they don't fit. Check with
`--vertical --preview previews` and the `_v_sheet.png`.

## 6. Several languages from one video's code

```python
LANG = E.language("en")                  # reads --lang es
CONF = {"en": dict(script="script_en.md", voice="en_US-ryan-high", out="x.mp4", word="CHAPTER"),
        "es": dict(script="script_es.md", voice="es_ES-davefx-medium", out="x_es.mp4", word="CAPÍTULO")}[LANG]
if LANG == "es":
    E.translate(ES)                      # {"text as written in the code": "translation"}
```
- the user's installed voices are Spanish `es_ES-davefx-medium` and English `en_US-ryan-high`;
  another language's voice is a one-time download when needed.
- One script file per language (same scene ids), one voice per language, a different `out`.
- On-screen strings are written once in the main language; `translate()` swaps them at draw time.
  `""` as a translation hides a string (e.g. a translation tag that is pointless in English).
- `--lang en --lint` lists every on-screen text missing from the table. Translations are usually
  longer: the same lint run reports any that no longer fit.
