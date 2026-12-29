# Narration and voices

## Writing the narration

- **Spoken, not written.** Short sentences, one idea each, 8 to 25 words. Read it aloud in your
  head: if you would run out of breath, split it.
- **Lead with the point.** "The cutover takes one to two hours." then the detail. Listeners cannot
  re-read a sentence.
- **Numbers as words when they matter for rhythm** ("eighty six percent", "twenty nine workflows")
  but exact. Avoid long lists of figures in one sentence; put them on screen and say the one that matters.
- **Names on screen, roles in the voice** when a name is hard to pronounce, or add a `pron` rule.
- **Don't read the screen.** The screen shows labels; the voice explains why they matter.
  The subtitles carry the narration, so viewers with sound off still get it.
- **Each sentence is one cue.** Put the cue where the element it names appears. A scene of
  10 seconds of animation typically has 2 to 4 sentences.
- **Chapter scenes** say "Chapter two. <title>." and nothing else.
- **No offers or promises the author did not make** (e.g. "happy to show it live"). The video
  speaks for the person who will share it; when unsure, leave it out.
- Pace: Piper at length_scale 1.0 speaks about 150 words per minute; 1.1 is calmer for training.

## Choosing a voice

Local Piper voices (nothing leaves this machine); Piper voices are neural (VITS) models
that run offline. Installed for the user: `es_ES-davefx-medium`, `es_ES-sharvard-medium`,
`es_ES-carlfm-medium` and `en_US-ryan-high` (unused unless he asks for English).
the user's default voice is Microsoft's `es-ES-AlvaroNeural` at `rate="+10%"` (chosen
2026-12-29 after comparing samples); Latin American voices are discarded at his say-so
(daniela and claude were deleted), so only Spanish-from-Spain voices are offered.
His cloned voice is integrated as an option (`configure_voice("clone", "voz-clonada")`,
Qwen3-TTS local, reference recording): minutes per sentence on CPU, nothing leaves the
machine, sentence cache makes corrections cheap. Álvaro stays the default. The last two rows are untested suggestions:

| Language | Voice | Notes |
|---|---|---|
| English (US) | `en_US-ryan-high` | clear male, the default |
| English (US) | `en_US-lessac-high` | female |
| English (UK) | `en_GB-alan-medium`, `en_GB-cori-high` | |
| Spanish (Spain) | `es_ES-davefx-medium`, `es_ES-sharvard-medium`, `es_ES-carlfm-medium` | all installed |
| Spanish (Latin America) | `es_AR-daniela-high`, `es_MX-claude-high` | discarded for the user, do not use |
| German (untested) | `de_DE-thorsten-high` | |
| French (untested) | `fr_FR-siwis-medium` | |

Full list: https://huggingface.co/rhasspy/piper-voices (pattern `<locale>-<name>-<quality>`).
Download with `<venv python> ENGINE/get_voice.py <name>`.

**Cloud voices (Microsoft Edge neural)**, via `configure_voice("edge", "<voice>")`, e.g.
`bg-BG-BorislavNeural`, `bg-BG-KalinaNeural`. Use them when Piper has no good voice for the
language (Bulgarian, for instance). The sentence text is sent to Microsoft once per new sentence
(then cached), so ask before using them with internal or personal data. Settings: `rate="+10%"`,
`pitch="+0Hz"`. List voices with `<venv python> -m edge_tts --list-voices`.

When the person is unsure, synthesise one sample sentence with two candidate voices into WAV
files next to their script and let them listen before generating 50 sentences.

## Audio and subtitles without the video (`scripts/speak.py`)

Writes a WAV plus `.srt` and `.vtt` (one subtitle per sentence, in step with the WAV). It uses the
same sentence cache as the video, so whatever is heard here is not synthesised again at render time
(same voice, settings and spoken text). Voices ending in `Neural` are Edge (cloud), others Piper.

```bash
# compare the two Bulgarian voices on one sentence (sample_<voice>.wav)
<venv python> ENGINE/speak.py "Здравейте! Това е кратък тест на гласа." --voice bg-BG-KalinaNeural
<venv python> ENGINE/speak.py "Здравейте! Това е кратък тест на гласа." --voice bg-BG-BorislavNeural
# the whole Bulgarian narration: script_bg.wav + script_bg.srt + script_bg.vtt
<venv python> ENGINE/speak.py --script script_bg.md --voice bg-BG-KalinaNeural --pron "IT=ай ти"
# a few scenes, one WAV per scene in narration_bg/, a bit faster
<venv python> ENGINE/speak.py --script script_bg.md --voice bg-BG-KalinaNeural --scenes E03 E04 --split narration_bg --rate +5%
```

For a Bulgarian **video**, translate the script to `script_bg.md` keeping the scene ids and the
number of sentences of each scene (the cues depend on it), add `"bg"` to the video code's languages
(`references/tutorials.md` §6) with `configure_voice("edge", "bg-BG-KalinaNeural", pron=[...])`, and
render with `--lang bg`: the MP4, its Bulgarian subtitles and the page (texts in Bulgarian) come out
together. `--audio-only --lang bg` gives the narration, subtitles and page without rendering frames.
Bulgarian pronunciation rules that help: `IT` → `ай ти`, Latin acronyms spelled in Bulgarian
(`MFG` → `ем еф джи`, `SN` → `ес ен`), product names usually read well as they are.

## Pronunciation

`configure_voice(..., pron=[(regex, replacement), ...])` rewrites the spoken text only. The brand's
`pron_<lang>.json` (for {brand}: `brands/{brand}/pron_es.json`) is added automatically for a voice in that language, and `speak.py` applies the same rules.
Rules apply in order; a longer phrase is moved before a shorter rule it contains. Rules that have been needed:

| Written | Spoken (English voice) |
|---|---|
| `n8n` | `n eight n` |
| `IT` (the department) | `I T` |
| `MFA`, `DPO`, `ERP`, `OCR` | `M F A`, `D P O`... (spell acronyms that are not words) |
| Spanish name `the user` | `Hor-hay` |

Use word boundaries (`\bIT\b`) so "IT" inside other words is untouched. After adding rules,
only the affected sentences are synthesised again.

## Timing knobs

`LEAD` 0.6 s before the first sentence, `GAP` 0.3 s between sentences, `TAIL` 1.1 s after the
last, crossfade `TR` 0.9 s. Change them as `E.GAP = 0.4` before `E.run(...)` if the person finds
the pace rushed; prefer cutting text to shrinking gaps.
