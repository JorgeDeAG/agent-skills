# Brands

A brand gives every video a company's look: colours, font, backgrounds, logo, card shape and the
tone notes the assistant follows when writing on-screen text. The engine contains no company: without a
brand it uses its neutral dark look, and any company can add its own brand without changing code.

| Folder | What it is |
|---|---|
| `default.txt` | The brand used when nothing else says which: `none` gives the neutral look.
  the user has no brand yet, so this file says `none` (2026-12-28) |

## Which brand a video uses

First match wins:

1. `--brand <value>` on the command line (`python video.py --brand none --preview previews`).
2. The `EXPLAINER_VIDEO_BRAND` environment variable. The templates set it at the top of each video
   script, so a video keeps its look when someone else renders it.
3. A `brand/` folder (with `brand.json`) next to the video code.
4. The person's default, saved with `check_setup.py --brand <value>` in
   `~/.cache/explainer-video/config.json`.
5. `default.txt` in this folder.

A value is `none` (neutral look), a brand name (a folder in `~/.cache/explainer-video/brands/` or
here), or the path of a brand folder. `--lint`, `--preview` and the render print which brand is
active and why, and warn about colours that would be hard to read.

## Another company

Make a folder in this `brands/` folder (so it travels with the skill), in
`~/.cache/explainer-video/brands/<name>/` (only on this machine), or anywhere and pass its path:

```
<name>/
  brand.json     what the engine applies (below)
  notes.md       voice, copy and visual rules for the assistant, in plain words
  assets/        logo(s) and backgrounds, PNG
  fonts/         font files, with their licence (use fonts whose licence allows sharing them)
  pron_<lang>.json   optional: how the voice says the brand's product names and acronyms
```

## Pronunciation tables

`pron_<lang>.json` holds the pronunciation rules of the brand's names for one narration language
(`pron_bg.json`: `"\\bCRM\\b": "си ар ем"`). `E.configure_voice(...)` adds them to the video's own
`pron=[...]` rules when the voice is in that language (taken from the voice name, `bg-BG-KalinaNeural` →
`bg`, or `lang=`); `brand_rules=False` leaves them out. Keys are regular expressions applied to the
spoken text only. The engine orders the rules so that a longer phrase comes before a shorter rule it
contains; a rule in the video code wins over the brand's rule with the same pattern.

Muse can build it from a brand book, a design system, a slide template or a website: ask
"create a brand from <source>". Change `default.txt` so new videos use it, only when the user
says so. To stop using a brand, set it back to `none`.

## brand.json

Every key is optional; what is missing keeps the neutral value.

```json
{
  "name": "Acme",
  "source": "where the values come from",
  "colors": {
    "bg_top": "#..", "bg_bot": "#..",           "the background gradient (when there is no image)",
    "card": "#..", "card_hi": "#..", "line": "#..",
    "text": "#..", "muted": "#..", "dim": "#..",
    "accent": "#..", "accent2": "#..", "primary": "#..",
    "success": "#..", "warning": "#..", "danger": "#..",
    "paper": "#..", "ink": "#..",               "light surfaces and their text (documents, forms)",
    "glow1": "#..", "glow2": "#.."              "the slow background lights of the neutral look"
  },
  "accent_gradient": ["#..", "#..", "#.."],     "thin rules under titles and in chapter cards",
  "fonts": {
    "regular":  {"file": "fonts/X.ttf", "wght": 400},
    "semibold": {"file": "fonts/X.ttf", "wght": 600},
    "bold":     {"file": "fonts/X.ttf", "wght": 700}
  },
  "font_features": ["lnum"],                    "OpenType features, e.g. lining numbers",
  "overline_tracking": 0.16,                    "letter spacing of the upper-case kicker, in em",
  "vignette": 0.1,                              "how much the frame edges darken, 0 = flat",
  "shape": {"cards": "chamfer", "chamfer": 24, "radius": 8},
  "background": {
    "image": "assets/bg.png",                   "content scenes (cover-scaled to 1920x1080)",
    "chapter": "assets/bg-section.png",         "chapter cards",
    "closing": "assets/bg.png",                 "closing card",
    "glow": false, "particles": false, "grid": false
  },
  "logo": {
    "on_dark": "assets/logo-white.png", "on_light": "assets/logo-color.png",
    "scenes": "bottom-left",                    "small logo on content scenes: top-left, top-right, bottom-left, bottom-right or null",
    "scene_height": 30, "scene_opacity": 0.85
  }
}
```

(The strings after the values above are explanations, not part of the file.)

- Colours are for a **dark** background: text light, surfaces dark. If the brand's own success,
  warning or danger colours are meant for white pages, use lighter versions; the contrast check
  says when a colour is too dark.
- `wght` is for variable fonts; with one file per weight, leave it out.
- Recreated product screens (Windows, Outlook, phones) keep the product's real colours.
