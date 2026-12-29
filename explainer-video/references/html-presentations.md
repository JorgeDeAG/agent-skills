# HTML presentations (`scripts/presentation.py`)

An HTML presentation is a narrated video whose scenes are HTML instead of Pillow drawings: the engine
synthesises the narration and fits each scene's length to it, exactly as for an MP4, and a 1920x1080
stage in the page shows each scene and reveals its parts on the sentences of the narration. The
result is one self-contained page (fonts, images, timeline and subtitles inline, about 0.7 MB) plus
one MP3 (about 3 MB for 5 minutes).

## Contents
1. When to choose it
2. Files
3. Workflow
4. Writing the scenes
5. Comparisons, value by value
6. Subtitles and languages
7. Confidential data and cloud voices
8. Checks
9. MP4 from the page
10. Things that go wrong
11. Procedure videos about a web application

## 1. When to choose it

Choose an HTML presentation instead of an MP4 when:
- the screens carry **exact data**: tables, amounts, hours, side-by-side comparisons of two systems,
  per-company breakdowns. HTML tables are sharp at any size and copyable, and every figure is text
  that can be corrected in seconds;
- the content **will change** after review (a figure, a label, a row): edit the scenes file and run
  `page`, a few seconds, no voice, no render;
- the audience reads it on **phones and laptops** with switchable subtitles (the page has full
  screen, and an immersive mode on iPhone, where Safari refuses real full screen);
- size matters: under 4 MB in total instead of 10 to 30 MB;
- the narration language only has a **cloud voice** (Bulgarian: Edge `bg-BG-KalinaNeural`): the voice
  stays generic, so the data must be on screen anyway (section 7);
- it is a **procedure inside a web application** (where to click, which field to fill): its screens
  recreated with the application-screen kit (section 4) and its real labels (section 11).

Choose the MP4 (the rest of this skill) for phones and devices, cursor movements, camera moves or a
vertical version: the Pillow engine does those, the page does not. A presentation can still be
delivered as an MP4: `record` (section 9). SKILL.md step 3 asks the person which of the two they want.

## 2. Files

| File | Written by | What it is |
|---|---|---|
| `script_<lang>.md` | you | The narration, as for any video (`## E03, Title` / `**Screen:**` / `**Voice:**`) |
| `script_<sub>.md` | you | One per subtitle language: same scene ids, **same number of sentences per scene**, same chapter headings, only `**Voice:**` needed |
| `<name>.py` | you, from `assets/template_presentation.py` | Voice, SCENE_DEFS (ids and chapter cards only) and `P.main(...)` |
| `<name>.scenes.html` | you, from `assets/template_presentation.scenes.html` | The scenes: one `<section class="scene" data-id="E03">` per scene |
| `<name>_narration_audio.wav`, `_narration.srt`, `_narration_scenes.json` | `narrate` | The narration and its exact timing per scene and sentence |
| `<name>.html` | `page` | The presentation (player + scenes + timeline + brand assets). Do not edit it |
| `<name>.mp3`, `<name>_timeline.json`, `<name>.<lang>.srt/.vtt` | `page` | Narration, timeline, subtitles per language |
| `shots/` | `shots` | One PNG per scene with everything revealed, `_sheet.png` |
| `<name>.mp4` | `record` | Optional recording of the page |

The page needs `<name>.mp3` next to it. A package for another system (a CRM, a LMS) takes `.html`,
`.mp3`, `_timeline.json` and the `.vtt` files; write that packaging in the project's own script.

## 3. Workflow

1. Script first, reviewed as for any video (SKILL.md step 4). Then the subtitle scripts.
2. `<name>.py` from `assets/template_presentation.py`: `P.stand_in(E, "E03")` for every scene the page
   draws and `E.chapter(...)` for chapter cards (they speak "Chapter 1. Title" in the script's language),
   cues `None` (one per sentence).
3. `<name>.scenes.html` from `assets/template_presentation.scenes.html`.
4. `<venv python> <name>.py lint`: engine lint plus the scenes file (section 8). Fix until 0.
5. `<venv python> <name>.py` = `narrate` + `page`. The voice is cached per sentence: re-running after a
   script change only synthesises the changed sentences. Run it in the background with a log; the
   progress lines reach the log as they happen. On Windows, with the PowerShell tool, put
   `Set-Location <folder>;` at the start of every command line (the working folder is reset after each
   command): `Set-Location D:\videos\x; & "$env:USERPROFILE\.cache\explainer-video\venv\Scripts\python.exe" x.py *> render.log`.
   A cloud voice takes about one minute per minute of narration.
6. `<venv python> <name>.py shots shots`: look at `shots/_sheet.png`; open a full-size PNG only where
   the sheet leaves a doubt.
7. Fix the scenes and run `page` + `shots` again (seconds). Change the script → `narrate` again.
8. Optional: `record` for an MP4.

## 4. Writing the scenes

The player (`assets/presentation/player.html`) gives the stage, the brand (colours as CSS variables
`--navy --card --mint --peach --ok --warn --bad`..., the web font, backgrounds `.bg-dark` `.bg-chev`,
`{{LOGO}}`) and these components, all sized for the 1920x1080 stage:

| Component | Markup |
|---|---|
| Heading | `<div class="h"><div class="kicker">…</div><div class="title">…</div><div class="rule"></div></div>` |
| Card | `<div class="card">` (`.hot` `.amber` `.green` `.red`) `<div class="in">…</div></div>` |
| Stack | `<div class="stack" style="top:240px">` cards and pills one under the other, each card as tall as its content. Prefer it to absolute heights: no empty card bottoms, nothing to re-measure when a row is added |
| Pill | `<span class="pill">` (`.small` `.amber` `.green` `.red` `.muted`) |
| Table | `<table class="t">`, `td.n` numbers right-aligned, `td.key` ids, `tr.sum` total, `<small>` second line |
| Comparison | `<table class="t cmp">` with `th.side` / `th.side.b`, `td.va` / `td.vb` values and `td.vd` verdict `<i class="eq">=</i>` or `<i class="ne">≠</i>` (section 5) |
| Diverging bars | `.bars` > `.brow` with `--w`, `.b.neg` / `.b.pos`, `.v` value |
| People chips | `.people` > `.chip.qa/.ba/.dev/.pr` (`.miss` dashed, `.extra` marked, `.mini` inline in a table cell) |
| Timeline | `.tl` > `.rail`, `.pt` (`.amber`), `.lab` with `<b>` |
| Checklist, numbers | `.check` > `.tick`; `.num` |
| Full-screen cards | cold open `.cold .line`, title `.center`, chapter `.chap .no/.name/.bar/.sub` |
| Options overview | `.card.opt` with `.tag`, `.concept`, `.calc`, `.amt` (one card per option) |
| Combination matrix | `<table class="mx">`, `td.yes` (✓) / `td.no` (—): which option applies to which case |

**Application-screen kit.** A light panel with the application's real labels reads as the application
at a glance on the dark stage and keeps the reveal on cue. Accent inside the panel: `--app-accent`
(the brand's primary, readable on white).

| Component | Markup |
|---|---|
| Window or dialog | `<div class="app" style="left:…;top:…;width:…">` > `.top` (title bar, breadcrumb, `<b>` current, `.x` close) + `.body` + `.ftr` (button row). **No height**: it grows with its content (`lint` flags a fixed one). Inside a `.stack` it takes the full width |
| Tabs | `.tabs` > `<span>` / `<span class="on">` (underlined in the accent) |
| Table | `<table class="ui">`, `td.n` numbers, `<tfoot>` total row, `<small>` second line |
| Field | `.fld` > `<label>` + `.v` value (`.v.empty` for a placeholder in grey) + `.h2` hint; `.grid2` for two columns |
| Checkbox row | `.cbx` > `.b.on` (ticked) / `.b` (empty) / `.b.off` (disabled) + `.t2` text, `.p` price on the right, `<small>` note |
| Buttons | `.btn` (primary), `.btn.ghost`, `.btn.red` |
| Pointing at a control | `.callout` (always outlined) or `now-able ring` with `data-cue` (outlined while its sentence is spoken) |
| Success message | `.toast` (bottom right of its panel) |
| Status pill | `.spill.warn` / `.ok` / `.info` / `.bad` ("Чака одобрение") |
| Versions over months | `.gantt` with `--months:N` > `.months` (N `<span>`), `.grow` > `.lbl` + `.seg` (`--from`, `--to`, month index from 0; `.seg.old` greyed), `.cut` and `.cutlbl` with `--at`. Every position comes from these variables, never from pixels |

Patterns that worked:
- Show the dialog whole from the start of the scene, give each field `now-able ring` with the cue of
  the sentence that names it, and reveal only the `.ftr` (Save row) on the last sentence: the viewer
  reads the fields while the voice names them (template scene E05).
- Two dialogs side by side for "change or stop" (edit with the pencil, stop with the bin).
- An options overview (`.card.opt`, one per option: tag, concept name, calculation, amount) followed
  by a combination matrix (`table.mx`) explains "which option applies to which kind of company"
  better than prose.
- A version that ends and the next that starts on the same month: `.gantt` (template scene E06).

Reveals follow the narration:
- `class="a" data-cue="2"`: appears when sentence 3 of the scene starts (cues count from 0);
  `data-d="0.8"` adds seconds; no `data-cue` = at the start of the scene; `data-off="3"` hides it again
  when sentence 4 starts (cold open lines that replace each other).
- `class="now-able" data-cue="2"`: highlighted while sentence 3 is spoken (until the next sentence, or
  `data-until="4"`). Put it on the row the voice is talking about.
- A scene's own CSS goes in a `<style>` at the top of the scenes file; scope it with
  `section[data-id="E14"] …` when only one scene needs it.

Rules that held up:
- One idea per scene, one row or element per sentence. The screen shows the figures; the voice says
  what to look at ("in the first two companies the CRM has fewer hours").
- Copy every figure from the source verbatim, in the audience's number format (`1.112,06 €`), and check
  that rows add up to their totals before narrating. A wrong figure discredits the rest.
- Keep at least 60 px of margin and the bottom 150 px free for the subtitles (the logo sits there).
- A table of 15 to 20 rows fits at 19 to 20 px; comparison tables read best at 25 to 29 px.

## 5. Comparisons, value by value

For "A versus B" videos (two systems, two invoices, before and after), build every data scene as a
comparison table: label | A | verdict | B | difference, and give each row its own sentence:

```html
<div class="stack" style="top:230px">
  <div class="card a"><div class="in">
    <table class="t cmp">
      <tr><th>Role</th><th class="side">IC</th><th class="vd"></th><th class="side b">CRM</th><th class="n">CRM − IC</th></tr>
      <tr class="a now-able" data-cue="1"><td class="lbl">BA</td><td class="va">2</td><td class="vd"><i class="eq">=</i></td><td class="vb">2</td><td class="n">0,00</td></tr>
      <tr class="a now-able" data-cue="2"><td class="lbl">QA</td><td class="va">2</td><td class="vd"><i class="ne">≠</i></td><td class="vb">3</td><td class="n ok">+337,46</td></tr>
      <tr class="sum a" data-cue="3"><td>Team per day</td><td class="va">4.448,24 €</td><td class="vd"><i class="ne">≠</i></td><td class="vb">3.405,22 €</td><td class="n bad">−1.043,02</td></tr>
    </table>
  </div></div>
  <div class="a" data-cue="4"><span class="pill amber">Decision: which composition is right?</span></div>
</div>
```

Order that works: sources compared field by field → summary bars (where the difference is) → one
chapter per cause, from the largest → what matches (so the viewer trusts the rest) → a per-item
summary table → decisions, if the source states any. Do not invent decisions or rules the source does
not contain.

## 6. Subtitles and languages

- Narration language: `lang` in `P.main`. Subtitle languages: `subs={"en": "script_en.md"}`; the
  narration's own subtitles are always included. `default_subs` picks the one shown first (the
  audience's working language, e.g. English subtitles on a Bulgarian narration); the viewer's choice
  is remembered per page.
- A subtitle script has the same scene ids and the same number of sentences per scene as the
  narration; `page` stops and lists the scenes that differ. Sentences end in `.` `!` `?` `…` followed
  by a capital letter or a digit, so avoid abbreviations with a period inside a sentence.
- Chapter headings: `## Chapter 1, Title` (or `## Глава 1, …`, `## Capítulo 1, …`) in every script;
  they give the chapter card's spoken line, its subtitle and the chapter button labels. A card numbered
  "I" matches a heading numbered "1".
- Captions keep amounts and thousands groups together (no-break spaces are added).
- The player's own texts (play, subtitles, full screen) exist in bg, en, es, pl, ro (`UI` in
  presentation.py); add a language there if needed.

## 7. Confidential data and cloud voices

The narration text goes to the voice engine. A **local** Piper voice keeps it on the PC: the voice may
name companies, people and amounts. A **cloud** voice (Edge, the only good option for Bulgarian, for
example) sends it to Microsoft: keep the `**Voice:**` lines generic (roles, "one company", "the
team", "fewer hours") and put every real name, amount and id **on screen only**, in full detail. State
the rule in the script's header notes so whoever edits it later keeps it. The subtitles of the other
languages translate the generic narration, so they are generic too.

## 8. Checks

- `lint`: run after every change of the script or the scenes file. Besides the engine lint, it reports:
  - a scene without its `<section data-id>`, a section not in SCENE_DEFS, a `data-cue` / `data-off` /
    `data-until` past the scene's last sentence;
  - a Voice sentence with an unclosed quote: a quoted label with a period inside („Запазено. Изчислете…“)
    is split into two sentences, which shifts every cue after it. Write such labels without the period;
  - markup of older presentations: `__LOGO__` (now `{{LOGO}}`), `data-hl` (now `now-able` + `data-cue`),
    `.num` as the chapter number (now `.no`; `.num` is the numbered circle);
  - i18n placeholders left in visible text (`:count`, `{n}`, `{{ n }}`, `%s`), pasted from a resource
    file: put a realistic value;
  - an `.app` panel with a fixed height (empty bottom);
  - with `labels=[...]` in `P.main` (resource files, `.json` nested or `.txt` one label per line) and
    `extra_labels=[...]`: every label inside an `.app` panel (`<label>`, `.btn`, `.toast`, `.spill`,
    `.tabs` entries, `table.ui` headers, and any element with `data-label`) that the application does
    not have. A resource with a placeholder (`:count без одобрена цена`) matches any value
    (`3 без одобрена цена`). `data-label="no"` exempts one element.
- `shots DIR [IDS]`: headless Edge/Chrome (nothing downloaded) renders every scene 1.6 s after its last
  sentence starts, with transitions off, and writes `DIR/_sheet.png`. Look at the sheet after every
  change; full-size PNGs only where needed.
- The page also takes `?t=SECONDS` (start there), `?shot` (no transitions, no start button, for still
  frames) and `?subs=en|none`.

## 9. MP4 from the page

`record` plays the page in a headless browser on the wall clock (CSS transitions included), captures
the browser's screencast and encodes it with the narration: `<name>.mp4`, 1920x1080, 30 fps, H.264,
about the length of the presentation to make. Use it when the destination only plays MP4; the HTML stays
the source.

## 10. Things that go wrong

- **`page` stops: "Subtitles do not follow the narration"** → a subtitle script has a different number
  of sentences in that scene (often a sentence split by a period, or one missing).
- **`SCENES E05: data-cue="3" but the scene has 3 sentence(s)`** → cues count from 0; a sentence was
  removed from the script.
- **A chapter card speaks the English word in another language** → the chapter heading is missing from
  the script, or its number does not match the card.
- **A part never appears** → it has `class="a"` inside an element that is itself never revealed, or a
  `data-off` before its `data-cue`.
- **`placeholders not replaced`** → a `{{…}}` in the scenes file that is not `{{LOGO}}` or
  `{{brand:path}}`.
- **Empty space under a card** → use `.stack` instead of fixed heights.
- **A marker one month (or one column) off** → it was placed in pixels; use the `.gantt` variables
  (`--months`, `--from`, `--to`, `--at`) or compute it from the same values as the columns.
- **The log stays empty during a long run** → an old `presentation.py`; this one flushes each line. With
  another script, `python -u` or `PYTHONUNBUFFERED=1`.
- **A product name or acronym sounds wrong in every video** → add it to the brand's
  `pron_<lang>.json`; a longer phrase that contains a shorter rule is ordered first automatically.

## 11. Procedure videos about a web application

What separates a plausible video from a correct one, learned on the CRM presentations:

- **Labels from the application's resource files, verbatim.** Every button, tab, field and message on
  screen is copied from its language file (`src/lang/ui/bg.json`): grep the keys the page uses (`t('…')`
  in the page component) instead of translating. Pass the files as `labels=[...]` so `lint` checks them.
  If a label is not in the resource files or the database, it does not go on screen.
- **Names from the database are not in the language files.** Concept names and catalog items come from
  the database: query them, and give them as `extra_labels` (or a `.txt` file). When a name has no
  translation (only `en`), the application shows it untranslated: so does the video.
- **Defaults that depend on today.** A "from month" defaulting to next month shows January 2027 in a
  video made in December 2026. Check such defaults in the component code.
- **Roles and permissions from the code**: who has the permission (seeders, policies) and who sees the
  buttons (the component), not from memory.
- **Examples that are still true.** Read the latest data migrations of the feature before choosing an
  example: an export from before a migration can show a state that no longer exists. Prefer examples
  whose state the code confirms.
- **Recompute every total** shown (the rows against the source's own total, amount = quantity × price −
  discount) before narrating it.
- **One research pass.** A read-only agent mapping the screens (page file, route, labels in both
  languages, roles, versioning rules, manual sections) gives the script everything at once: brief it
  with the exact list of facts the script needs and ask for file paths and line numbers.
- **Voice lines for a cloud voice**: no company, person or amount; names of pages, tabs, buttons and
  fields are fine. Numbers that must be spoken go in words ("раздел четири точка пет"); figures with
  decimals stay off the voice.
