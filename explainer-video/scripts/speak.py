"""
speak.py - Narration audio and subtitles without a video: try a voice, or listen to a whole script first.
Writes <out>.wav plus <out>.srt and <out>.vtt (one subtitle per sentence, in step with the WAV).

  <venv python> speak.py "Здравейте! Това е кратък тест на гласа." --voice bg-BG-KalinaNeural
  <venv python> speak.py "Здравейте! Това е кратък тест на гласа." --voice bg-BG-BorislavNeural --rate +5%
  <venv python> speak.py --script script_bg.md --voice bg-BG-KalinaNeural            # script_bg.wav
  <venv python> speak.py --script script_bg.md --voice bg-BG-KalinaNeural --split narration_bg
  <venv python> speak.py --script script_bg.md --voice bg-BG-KalinaNeural --scenes E03 E04
  <venv python> speak.py --script script_bg.md --voice bg-BG-KalinaNeural --pron "IT=ай ти" --pron "MFG=ем еф джи"
  <venv python> speak.py "Hello, this is a test." --voice en_US-ryan-high --out hello.wav

Voices whose name ends in "Neural" are Microsoft cloud voices (Edge): each new sentence is sent to
Microsoft once and then kept in the shared cache, so running it again sends nothing. Other names are
local Piper voices (nothing leaves the PC). The video uses the same cache, so sentences heard here are
not synthesised again when the video is rendered with the same voice and settings.
"""
import argparse
import os
import sys
import wave

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy fails to start on a PC short of memory otherwise
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tts_cache import synth  # noqa: E402

GAP, SCENE_GAP = 0.3, 1.0     # silence between sentences / between scenes, as in the video


def sentences(text):
    import re
    parts = re.split(r"(?<=[.!?…])\s+(?=[¿¡«\"'(A-ZÁÉÍÓÚÑÜА-Я0-9])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def read_script(path):
    """[(scene id, narration)] from a script_<lang>.md (same format the video reads)."""
    import re
    scene = re.compile(r"^##\s+([A-Z]{1,3}\d+[a-z]?)\s*[,.:\-–]")
    field = re.compile(r"^\*\*(Pantalla|Screen|Екран|Voz|Voice|Глас):\*\*\s*(.*)$", re.I)
    out, cur, in_voice = [], None, False
    with open(path, encoding="utf-8") as f:
        for row in (r.rstrip("\n") for r in f):
            m = scene.match(row)
            if m:
                cur, in_voice = m.group(1), False
                out.append([cur, ""])
                continue
            if row.startswith("#") or row.strip() == "---" or not row.strip():
                in_voice = False
                continue
            m = field.match(row.strip())
            if m and cur:
                in_voice = m.group(1).lower() in ("voz", "voice", "глас")
                if in_voice:
                    out[-1][1] = m.group(2).strip()
                continue
            if in_voice and cur:
                out[-1][1] += " " + row.strip()
    return [(sid, txt) for sid, txt in out if txt]


def save(path, audio, sr):
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print(f"saved {path} ({len(audio) / sr:.1f} s)")


def main():
    ap = argparse.ArgumentParser(description="Narration audio without a video.")
    ap.add_argument("text", nargs="?", help="a sentence to say (or use --script)")
    ap.add_argument("--script", help="script_<lang>.md: say every **Voice:** line")
    ap.add_argument("--voice", required=True, help="bg-BG-KalinaNeural, bg-BG-BorislavNeural, en_US-ryan-high...")
    ap.add_argument("--scenes", nargs="+", help="only these scene ids")
    ap.add_argument("--split", metavar="DIR", help="also one WAV per scene in DIR")
    ap.add_argument("--out", help="WAV file (default: sample_<voice>.wav, or the script name)")
    ap.add_argument("--rate", help='cloud voices: speed, e.g. "+5%%" or "-10%%"')
    ap.add_argument("--length-scale", type=float, help="local voices: speed, higher is slower (1.0 default)")
    ap.add_argument("--pron", action="append", default=[], metavar="WORD=SAY",
                    help='how to say a word, e.g. --pron "IT=ай ти" (voice only; subtitles keep the text)')
    ap.add_argument("--brand", help="brand whose pron_<lang>.json rules apply (default: the video default brand)")
    ap.add_argument("--no-brand-pron", action="store_true", help="leave out the brand's pronunciation rules")
    a = ap.parse_args()
    import re
    rules = [(r"\b" + re.escape(w) + r"\b", s) for w, s in (p.split("=", 1) for p in a.pron)]
    if not a.no_brand_pron:
        # the same rules the video applies: the brand's pron_<lang>.json, longer phrases first
        import engine as E
        rules += E.brand_pron(E.voice_lang(a.voice))
        rules = E.order_pron(rules)
    rules = [(re.compile(p), s) for p, s in rules]
    if not a.text and not a.script:
        ap.error("give a sentence or --script")

    engine = "clone" if a.voice == "voz-clonada" else ("edge" if a.voice.endswith("Neural") else "piper")
    settings = {}
    if engine == "edge" and a.rate:
        settings["rate"] = a.rate
    if engine == "piper":
        settings = dict(length_scale=a.length_scale or 1.02, noise_scale=0.667, noise_w_scale=0.8)
    if engine == "edge":
        print("Cloud voice: new sentences are sent to Microsoft's speech service (cached afterwards).")

    items = [("sample", a.text)] if a.text else read_script(a.script)
    if a.scenes:
        items = [it for it in items if it[0] in a.scenes]
    if not items:
        raise SystemExit("Nothing to say (no **Voice:** lines, or no scene with those ids).")
    out = a.out or (f"sample_{a.voice}.wav" if a.text else os.path.splitext(a.script)[0] + ".wav")
    if a.split:
        os.makedirs(a.split, exist_ok=True)

    sr, whole, cues, t = None, [], [], 0.0
    for sid, text in items:
        parts = []
        for s in sentences(text):
            said = s
            for pat, rep in rules:
                said = pat.sub(rep, said)
            audio, sr = synth(said, engine=engine, voice=a.voice, **settings)
            cues.append((t, t + len(audio) / sr, s))
            t += len(audio) / sr + GAP
            parts += [audio, np.zeros(int(GAP * sr), np.float32)]
        t += SCENE_GAP - GAP
        scene_audio = np.concatenate(parts[:-1])
        if a.split:
            save(os.path.join(a.split, f"{sid}.wav"), scene_audio, sr)
        whole += [scene_audio, np.zeros(int(SCENE_GAP * sr), np.float32)]
    save(out, np.concatenate(whole[:-1]), sr)
    write_subtitles(os.path.splitext(out)[0], cues)


def _ts(x, sep):
    ms = int(round(x * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def write_subtitles(base, cues):
    """base.srt and base.vtt, one cue per sentence, in step with the WAV."""
    srt, vtt = [], ["WEBVTT", ""]
    for k, (t0, t1, s) in enumerate(cues, 1):
        srt += [str(k), f"{_ts(t0, ',')} --> {_ts(t1, ',')}", s, ""]
        vtt += [str(k), f"{_ts(t0, '.')} --> {_ts(t1, '.')}", s, ""]
    for ext, lines in ((".srt", srt), (".vtt", vtt)):
        with open(base + ext, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print(f"saved {base}.srt and {base}.vtt ({len(cues)} subtitles)")


if __name__ == "__main__":
    main()
