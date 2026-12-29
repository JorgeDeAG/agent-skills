"""
check_setup.py - Is this PC ready to make explainer videos?

  <venv python> check_setup.py            # report packages, voices, fonts, cache
  <venv python> check_setup.py --smoke    # also render a 10-second test video in the current folder
  <venv python> check_setup.py --brand none|<name>|<folder>   # save your default brand (look of the videos)
"""
import importlib
import os
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy fails to start on a PC short of memory otherwise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ok = True
print("Python:", sys.executable, sys.version.split()[0])
for mod in ("moviepy", "PIL", "numpy", "imageio_ffmpeg", "piper", "segno", "edge_tts"):
    try:
        importlib.import_module(mod)
        print(f"  [ok] {mod}")
    except Exception as e:  # noqa: BLE001
        optional = mod == "edge_tts"
        ok = ok and optional
        print(f"  [{'--' if optional else 'MISSING'}] {mod}: {e.__class__.__name__}")

from tts_cache import CACHE_DIR, VOICES_DIR  # noqa: E402
voices = sorted(f[:-5] for f in os.listdir(VOICES_DIR) if f.endswith(".onnx")) if os.path.isdir(VOICES_DIR) else []
print("Piper voices in", VOICES_DIR, ":", ", ".join(voices) or "NONE (run get_voice)")
ok = ok and bool(voices)
n = len([f for f in os.listdir(CACHE_DIR) if f.endswith(".wav")]) if os.path.isdir(CACHE_DIR) else 0
print("Cached sentences:", n, "in", CACHE_DIR)

import json  # noqa: E402

import engine  # noqa: E402   (reads --brand from the command line, which also validates the name)

if "--brand" in sys.argv:       # save this person's default brand
    value = sys.argv[sys.argv.index("--brand") + 1]
    cfg_path = os.path.join(engine.HOME_DIR, "config.json")
    try:
        with open(cfg_path, encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        cfg = {}
    cfg["brand"] = value
    os.makedirs(engine.HOME_DIR, exist_ok=True)
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
    print(f"Default brand saved in {cfg_path}: {value}")

print(f"Brand: {engine.BRAND_NAME}" + (f" ({engine.BRAND_DIR})" if engine.BRAND_DIR else "")
      + f", chosen by {engine.BRAND_FROM}")
names = sorted({n for b in engine.brand_dirs() if os.path.isdir(b) for n in os.listdir(b)
                if os.path.isfile(os.path.join(b, n, "brand.json"))})
print("  available:", ", ".join(names + ["none"]))
for w in engine.brand_check():
    print("  [warn]", w)
f = engine.font(20, "bold")
print("Font:", getattr(f, "path", "PIL default (install Segoe UI, Arial or DejaVu Sans)"))
for w in sorted(set(engine.FONT_WARNINGS)):
    print("  [warn]", w)

if "--smoke" in sys.argv and ok:
    E = engine
    E.configure_voice("piper", voices[0] if "en_US-ryan-high" not in voices else "en_US-ryan-high")

    def s_demo(c, t, D):
        E.header(c, t, "Smoke test", "The video engine works")
        for k, (col, txt) in enumerate([(E.GREEN, "Python"), (E.ACCENT, "Voice"), (E.AMBER, "Video")]):
            a, dy = E.rise(t, 0.6 + k * 0.5)
            x = 260 + k * 480
            c.box([x, 420 + dy, x + 420, 640 + dy], a, outline=col)
            E.ic_check(c, x + 80, 530 + dy, 60, col, a, p=E.prog(t, 0.8 + k * 0.5, 0.4))
            c.text((x + 140, 530 + dy), txt, 44, "bold", E.WHITE, a, anchor="lm")

    E.run([(s_demo, 5.0, E.NORMAL, [(0.6, "This is a test of the explainer video engine.")])],
          out="explainer_smoke_test.mp4", title="Smoke test", argv=["--fps", "15", "--no-segments"])
print("READY" if ok else "NOT READY: see above")
