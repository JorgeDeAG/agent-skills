# Explainer videos — agent skill (Muse, Claude, Codex, Gemini)

Turn a document, script or web page into a **narrated HTML presentation** by default
(MP4 1080p, optional vertical, only when necessary or asked), with subtitles, chapters,
procedural background music and a control panel for your defaults.

Convierte un documento, guion o página web en una **presentación HTML narrada** por
defecto (MP4 1080p, vertical opcional, solo si es necesario o lo pides), con subtítulos,
capítulos, música de fondo procedural y un panel de control para tus ajustes.

## What it does / Qué hace

- **HTML first**: one page plus narration audio, sharp tables and figures, subtitles in
  several languages, chapter buttons that seek to just before the spoken chapter line.
  MP4 when the destination only plays video, recorded from the page or rendered by the
  Pillow engine with camera moves and a vertical version.
- **Voices**: Microsoft Edge voices (cloud, cached per sentence), local Piper voices
  (offline, for confidential material) and an optional **local cloned voice**
  (Qwen3-TTS with your own reference recording; only clone a voice with its owner's
  express authorisation).
- **Procedural music**: sine waves only, no files and no licences, ducking under the
  voice. Styles: classic pad, golden-ratio timing (Fibonacci chord lengths), Fibonacci
  frequencies (3:5:8:13), exact φ frequencies, arpeggio, soft pulse, cinematic drone.
  Chord progressions are configurable: Am–F–C–G, Andalusian cadence, Pachelbel, jazz
  ii–V–I, epic, luminous, or your own chords by name (`Em C G D`).
- **Control panel**: `python scripts/panel.py` serves a local panel to define format,
  voice and rate, subtitles, music style/volume/progression and the design (palette
  presets or hand-picked colours, rounded or chamfered cards), with live preview and
  music samples in the browser. Settings live in `~/.cache/explainer-video/config.json`
  and can also be edited by hand.
- **Neutral design**: ink-slate background, sky/violet accents, rounded cards. Bring
  your own brand under `brands/<name>/` (see `brands/README.md`).

## Install / Instalación

This is an Agent Skills folder (`SKILL.md` with name/description frontmatter, plus
`scripts/`, `references/` and `assets/`), so the same folder works everywhere; only the
destination changes:

- Muse: `~/workspace/custom-skills/explainer_video/` (`skill.yaml` is Muse's file;
  the other tools ignore it)
- Claude Code: `~/.claude/skills/explainer-video/`
- OpenAI Codex: `~/.agents/skills/explainer-video/`
- Gemini CLI: `~/.agents/skills/explainer-video/` (or `~/.gemini/skills/`)

Then build the engine environment once:

```bash
sh scripts/setup.sh            # or scripts/setup.ps1 on Windows
~/.cache/explainer-video/venv/bin/python scripts/check_setup.py
~/.cache/explainer-video/venv/bin/python scripts/get_voice.py es_ES-davefx-medium
```

The HTML page check, presentation screenshots and `record` need a headless Chrome;
point the tools at one with `EXPLAINER_VIDEO_BROWSER=/path/to/chrome-headless-shell`.

## Layout / Estructura

| Path | What |
|---|---|
| `SKILL.md` | The skill instructions the agent follows |
| `scripts/` | Engine, presentation builder, panel server, voice cache, setup |
| `assets/` | Templates, HTML player, control panel page |
| `references/` | Scene patterns, tutorials, voices, engine API |
| `brands/` | Brand folders (`none` = neutral look) |

## License / Licencia

MIT. The Qwen3-TTS model and Piper voices keep their own licences (Apache 2.0 and
their respective voice licences); Microsoft Edge voices are a cloud service.
