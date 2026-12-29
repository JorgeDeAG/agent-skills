"""get_voice.py - Download a Piper voice into ~/.cache/explainer-video/voices (macOS / Linux).
On Windows prefer get_voice.ps1.   python get_voice.py en_US-ryan-high"""
import os
import re
import sys
import urllib.request

from tts_cache import VOICES_DIR

voice = sys.argv[1] if len(sys.argv) > 1 else ""
m = re.fullmatch(r"(([a-z]{2,3})_[A-Z]{2})-([A-Za-z0-9_]+)-(x_low|low|medium|high)", voice)
if not m:
    sys.exit("usage: python get_voice.py en_US-ryan-high")
locale, lang, name, quality = m.groups()
base = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{lang}/{locale}/{name}/{quality}/{voice}"
os.makedirs(VOICES_DIR, exist_ok=True)
for ext in (".onnx.json", ".onnx"):
    out = os.path.join(VOICES_DIR, voice + ext)
    if os.path.exists(out):
        print("already present:", out)
        continue
    print("downloading", base + ext)
    urllib.request.urlretrieve(base + ext, out + ".part")
    os.replace(out + ".part", out)
print("OK:", voice, "in", VOICES_DIR)
