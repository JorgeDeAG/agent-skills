---
name: explainer-video
description: Turn a document, script or web page into a narrated HTML presentation by default (MP4 1080p, optional vertical, only when necessary or asked), with subtitles, chapters, procedural background music with configurable styles and chord progressions, a control panel for defaults (format, voice, music, design), local Piper voices, Microsoft Edge voices and an optional local cloned voice (Qwen3-TTS). Use whenever the user asks for an explainer, tutorial, walkthrough or onboarding video or to fix one made this way.
---

# Explainer videos

Use this skill whenever the user asks for an explainer video, a narrated animation,
walkthrough, tutorial or onboarding video, a narrated version of a document or script
(Voz/Voice and Pantalla/Screen lines), a version of such a video in another language, or a
fix to text, timing or voice in a video made this way, even if they do not say "explainer".

Make a 2 to 6 minute narrated, animated piece. Every frame is drawn in Python (Pillow) by
short code written per video; a shared engine handles voice, timing, camera, transitions,
procedural background music, subtitles, the vertical version and the HTML page. The
narration lives in a Markdown script the user can read and edit.

## Defaults and the control panel

Defaults live in `~/.cache/explainer-video/config.json`, edited with the control panel:
`python scripts/panel.py` serves `assets/panel.html` locally (format, voice and rate,
subtitles, music on/off + style + volume + chord progression, and the neutral design:
palette presets or hand-picked colours, rounded or chamfered cards, radius, with live
preview and music samples). The engine reads that file as its defaults (`E.CONFIG`,
`E.configure_voice_from_config()`, music in `build_audio`, design when the brand is
`none`); a video's own code and the user's words in chat always win over the panel. When
the user changes a default in chat, update `config.json` to match.

- **Format: HTML presentation by default.** Render an MP4 only when the user asks, or when
  it is genuinely necessary: the destination only accepts video files, a vertical phone
  version is needed, or the piece depends on cursor/camera moves the page cannot do. The
  script is the same for both routes. In chat, HTML and MP3 attachments do not stay side
  by side, so deliver a single-file HTML with the MP3 embedded as a
  `data:audio/mpeg;base64,...` URI in the `<audio>` src, versioned filename; keep the
  page+MP3 pair for folders and packages.
- **Brand: `none`** until the user brings a brand design. The neutral look is an ink-slate
  background with soft sky/violet glows, sky accent, violet second accent, rounded cards
  with a fine border and shadow. The chamfer survives only as a brand option
  (`shape.cards: "chamfer"` in a `brand.json`). To build a brand, follow
  `brands/README.md` and ask before making it the default.
- **Voice:** the panel's voice per language (`config.json` `voices.es` / `voices.en`,
  `E.configure_voice_from_config(lang=...)`), defaulting to Microsoft Edge
  `es-ES-AlvaroNeural` at `rate="+10%"` for Spanish and `en-US-ChristopherNeural` at
  `rate="+0%"` for English. Edge is a cloud voice: each new sentence's text is
  sent to Microsoft once, then cached. For internal or confidential material, say so
  before synthesising and use a local voice: a Piper voice (`get_voice.py <name>`) or the
  user's cloned voice (below), or keep names and figures on screen only.
- **Cloned voice (option):** `E.configure_voice("clone", "voz-clonada")` runs Qwen3-TTS
  locally with a reference recording at `~/.cache/explainer-video/voices/voz-referencia.wav`
  plus its exact transcript in `voz-referencia.txt`. Nothing leaves the machine. It is
  slow (minutes per sentence on CPU): run it in the background, warn about the scale, and
  rely on the sentence cache. Its worker lives in its own venv
  (`~/.cache/explainer-video/qwen-venv`, torch CPU + `qwen-tts`); `scripts/tts_cache.py`
  prints how to rebuild it if missing. Only clone a voice with its owner's express
  authorisation.
- **Music:** procedural, sine waves only, no files and no licences; it ducks under the
  voice. Styles: `pad` (default), `aureo` (Fibonacci chord lengths, climax at the golden
  point), `fibonacci` (frequencies 3:5:8:13), `phi` (exact golden-ratio frequencies),
  `arpegio`, `pulso`, `drone`. Chord progressions are configurable (`music.progression`:
  `clasica` Am-F-C-G default, `andaluza`, `pachelbel`, `jazz`, `epica`, `luminosa`, or
  chord names like `"Em C G D"`).

## Where work lives

One folder per video: script, `<name>.py`, previews, segments and outputs together.
Deliver the HTML page with its audio, subtitles and script; a new versioned filename for
every corrected version, never overwriting a file the user has already seen.

Paths: `SKILL_DIR` is the folder holding this file; `ENGINE` is `SKILL_DIR/scripts`; the
engine runs in its own venv at `~/.cache/explainer-video/venv` (`EXPLAINER_VIDEO_HOME`
overrides the cache home).

## 1. Environment

Run `<venv python> ENGINE/check_setup.py` at the start of a video session; it ends in
`READY`. If the venv is missing, rebuild it with `sh ENGINE/setup.sh` (or `setup.ps1` on
Windows), then download voices with `ENGINE/get_voice.py <name>`. The HTML page check,
presentation `shots` and `record` need a headless Chrome; point the tools at one with
`EXPLAINER_VIDEO_BROWSER=/path/to/chrome-headless-shell`. Without it the page check says
so and skips: report that rather than claiming the check.

## 2. Source

Sources are text: `.md`/`.txt`, a script file, or a URL. Convert with
`ENGINE/fetch_source.py <file or URL> source.md`, which keeps headings, lists, tables and
code and saves content images. Word/PDF/slides: convert to Markdown first, keeping
headings, tables and figures exact. For images, recreate app screens with `ui.py` by
default; show the exact picture only when it is the point, cropped, checked for personal
data.

## 3. Brief

Settle kind (presentation vs tutorial), audience and goal, language/register/voice,
length (about 130-150 spoken words per minute; cut detail rather than speed up), brand,
and extras (links/QR, vertical, other languages). Ask only what is unclear.

## 4. Script first

One block per scene: `## E03, Title`, a `**Screen:**` line and a `**Voice:**` line
(`references/tutorials.md` §1; starter `assets/script_template.md`). A script the user
brought is theirs: use every Voice line verbatim. Otherwise write `script_<lang>.md` and
show it before writing scene code, unless the user asked for the finished result.

## 5. Video code

Copy `assets/template_video.py` (presentations) or `assets/template_tutorial.py`
(tutorials, links, vertical, several languages) into the video folder; replace the
placeholders (`__ENGINE_DIR__`, `__BRAND__` with `none` unless a brand exists,
`__PAGE_BRAND__`, language, script name, chapter word). Both read narration from the
script by scene id. Read what the video needs: `references/scene-patterns.md` for
presentations, `references/tutorials.md` for tutorials/links/QR/vertical/languages,
`references/engine-api.md` only for the widget or option the others do not show. One idea
per scene; elements appear on the cue of the sentence that names them; on-screen text is
short labels, not the narration written out. Numbers, names and IDs from the source
exactly.

## 6. Check before rendering

`<venv python> <name>.py --lint` until 0 warnings, then `--preview previews` and look at
`previews/_sheet.png`. Open full-size PNGs only where the sheet leaves a doubt. The voice
is cached per sentence, so re-runs are fast and timings stable.

## 7. Render and deliver

Full render in the background with a log; it prints `Done: <file>`. Rendering is scene by
scene: unchanged segments are reused, so say how many scenes were rendered again after a
fix. Check the HTML page with `ENGINE/check_page.py <name>.html` (25 window sizes).
Verify the delivered file itself: duration and streams with `ffprobe`, frames from start,
middle and end looked at, narration checked against the script. Never call it checked on
the render log's say-so.

## HTML presentation instead of an MP4

Read `references/html-presentations.md` first. In short: `assets/template_presentation.py`
to `<name>.py` (`P.stand_in` per scene, `E.chapter(...)` for chapter cards, cues `None`)
and `assets/template_presentation.scenes.html` to `<name>.scenes.html` (one
`<section data-id>` per scene, `data-cue` reveals on the scene's sentences). Always start
from these templates. Subtitles in other languages: `script_<lang>.md` with the same
sentences per scene. Then `lint` until 0, build (narration + page), `shots shots` and
look at `shots/_sheet.png`. `record` makes an MP4 of the page when the destination only
plays MP4. Chapter buttons seek to just before the card's spoken line, so "Chapter" is
heard whole.

## Someone hands you a finished video

Render that script, do not rewrite it: environment, `--lint`, preview sheet, render.
Templates find the engine by themselves; if a script stops with "engine was not found",
set `EXPLAINER_VIDEO_ENGINE` to `ENGINE`.

## Another language

`script_<lang>.md` with the same scene ids and sentence counts, the language added to
`CONF`, an on-screen translation table, then `--lang <lang> --lint`.

## Narration only

`ENGINE/speak.py` turns a sample sentence or a whole script into WAV plus `.srt`/`.vtt`
through the same voice cache. See `references/narration-and-voices.md`.

## Things that go wrong

- Text too long for its box: `--lint`; prefer shorter wording over smaller font.
- `SCRIPT E05: 3 sentences but 2 cues`: adjust cues after a script edit.
- A word sounds wrong: `pron` rule in `configure_voice` (voice only; subtitles keep the
  text). Try it first with `speak.py`.
- Piper voice not installed: `get_voice.py`. Venv missing: setup, then `--smoke`.
- `No Edge or Chrome found`: set `EXPLAINER_VIDEO_BROWSER`; if unavailable, say the page
  check was skipped.
- Video too long: cut sentences in the script, not the gaps.
