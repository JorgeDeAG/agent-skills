#!/usr/bin/env python3
"""clone_worker.py - the user's cloned voice, as a persistent worker for tts_cache.

Runs in its own venv (~/.cache/explainer-video/qwen-venv, torch CPU + qwen-tts) so the
explainer venv stays light. tts_cache starts it lazily and keeps it alive for the whole
build: the model loads once, then each sentence arrives as one JSON line on stdin,
{"text": "...", "out": "/path/to.wav"}, and one JSON line answers on stdout,
{"ok": true, "sr": 24000, "seconds": 5.2} or {"ok": false, "error": "..."}.

The clone is Qwen3-TTS-12Hz-0.6B-Base with the user's reference recording, the
Everything is local: no text
leaves this machine. Generation is slow on CPU (minutes per sentence); the sentence
cache in tts_cache means each sentence is only ever generated once.

Reference audio/text: ~/.cache/explainer-video/voices/voz-referencia.wav (+ .txt),
kept with the skill's voices.
Model cache: EXPLAINER_VIDEO_QWEN_HF_HOME if set,
else the default Hugging Face cache (the model re-downloads if missing).
"""
import json
import os
import re
import sys
import time
import wave

HOME = os.environ.get("EXPLAINER_VIDEO_HOME") or os.path.join(
    os.path.expanduser("~"), ".cache", "explainer-video")
REF_AUDIO = os.path.join(HOME, "voices", "voz-referencia.wav")
REF_TEXT_PATH = os.path.join(HOME, "voices", "voz-referencia.txt")
if "HF_HOME" not in os.environ:
    hf = os.environ.get("EXPLAINER_VIDEO_QWEN_HF_HOME", "")
    if hf:
        os.environ["HF_HOME"] = hf


def spoken(text):
    """Pronunciation fixes the clone needs:
    it reads an initial H as a J, so the H goes; a few names are spelled as they sound."""
    text = text.replace("Alfonso XII", "Alfonso doce").replace("Luis I", "Luis primero")
    text = text.replace("Lhardy", "Lardí")

    def _sin_h(m):
        return m.group(2).upper() if m.group(1).isupper() else m.group(2)

    return re.sub(r"(?<![A-Za-zÁÉÍÓÚÜÑáéíóúüñ])([Hh])([aeiouáéíóúAEIOUÁÉÍÓÚ])", _sin_h, text)


def trim_head(audio, sr):
    """Cut only the leading silence; keep the whole natural tail (let the
    last letter decay), with a 30 ms fade at the very end and 0.25 s of padding."""
    import numpy as np

    x = np.asarray(audio, dtype=np.float32).reshape(-1)
    w = int(sr * 0.01)
    n = len(x) // w
    if n:
        rms = np.sqrt((x[:n * w].reshape(n, w) ** 2).mean(1) + 1e-12)
        db = 20 * np.log10(rms)
        idx = np.where(db > -62)[0]
        start = max(0.0, idx[0] * 0.01 - 0.08) if len(idx) else 0.0
        x = x[int(start * sr):]
    fade = int(sr * 0.03)
    if len(x) > fade:
        x[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return np.concatenate([x, np.zeros(int(sr * 0.25), dtype=np.float32)])


def write_wav(path, audio, sr):
    import numpy as np

    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


OUT = sys.stdout  # the JSON protocol; libraries print banners, so they get stderr


def reply(obj):
    print(json.dumps(obj), file=OUT, flush=True)


def main():
    sys.stdout = sys.stderr
    if not os.path.isfile(REF_AUDIO) or not os.path.isfile(REF_TEXT_PATH):
        reply({"ok": False, "error":
               f"reference voice missing: {REF_AUDIO} / {REF_TEXT_PATH}"})
        return 1
    ref_text = open(REF_TEXT_PATH, encoding="utf-8").read().strip()
    import torch
    from qwen_tts import Qwen3TTSModel

    model = Qwen3TTSModel.from_pretrained(
        "Qwen/Qwen3-TTS-12Hz-0.6B-Base", device_map="cpu", dtype=torch.bfloat16)
    reply({"ready": True})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            text = spoken(req["text"])
            # ~13 chars/s of speech + 2.5 s of margin so the tail can decay 
            max_tok = int((len(text) / 11 + 2.5) * 12)
            t0 = time.time()
            wavs, sr = model.generate_voice_clone(
                text=text, language="Spanish", ref_audio=REF_AUDIO, ref_text=ref_text,
                max_new_tokens=max_tok)
            audio = trim_head(wavs[0], sr)
            write_wav(req["out"], audio, sr)
            reply({"ok": True, "sr": sr, "seconds": round(len(audio) / sr, 2),
                   "gen_seconds": round(time.time() - t0)})
        except Exception as e:  # keep the worker alive for the next sentence
            reply({"ok": False, "error": f"{e.__class__.__name__}: {e}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
