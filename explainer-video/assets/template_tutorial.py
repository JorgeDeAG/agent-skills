"""
__VIDEO_NAME__.py - Tutorial video driven by a script file: __ONE_LINE_TOPIC__

The narration lives in the script .md (one **Voice:** line per scene); this file only draws.
Edit the text there, re-run, and only the changed sentences are synthesised again.

  python __VIDEO_NAME__.py --lint
  python __VIDEO_NAME__.py --preview previews            # + previews/_sheet.png
  python __VIDEO_NAME__.py --scene E02 previews          # five moments of one scene
  python __VIDEO_NAME__.py --vertical --preview previews # phone version, + previews/_v_sheet.png
  python __VIDEO_NAME__.py                               # MP4 + SRT + VTT + HTML
  python __VIDEO_NAME__.py --vertical                    # __VIDEO_NAME___vertical.mp4 (page switches on phones)
  python __VIDEO_NAME__.py --lang es                     # optional second language (script, voice, texts)
"""
import os
import sys

def _engine_dir(made_with):
    """The skill's engine: EXPLAINER_VIDEO_ENGINE, the folder this video was made with, the user's
    Muse skill, or the plugin installed in Claude Code (newest version). So the video can be
    shared between Muse and Claude."""
    import glob
    home = os.path.expanduser("~")
    claude = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude")
    found = [os.environ.get("EXPLAINER_VIDEO_ENGINE", ""), made_with,
             os.path.join(home, "workspace", "custom-skills", "explainer_video", "scripts")]
    found += sorted(glob.glob(os.path.join(claude, "plugins", "cache", "*", "explainer-video", "*",
                                           "skills", "explainer-video", "scripts")),
                    key=os.path.getmtime, reverse=True)
    for d in found:
        if d and os.path.isfile(os.path.join(d, "engine.py")):
            return d
    raise SystemExit("The explainer-video engine was not found. Install the skill, or set "
                     "EXPLAINER_VIDEO_ENGINE to its scripts folder.")


ENGINE_DIR = _engine_dir(r"__ENGINE_DIR__")
sys.path.insert(0, ENGINE_DIR)
HERE = os.path.dirname(os.path.abspath(__file__))
# Brand (colours, font, backgrounds, logo): "" = the person's default, "none" = neutral look, or a
# brand name / folder. It must be set before importing the engine; --brand on the command line wins.
os.environ.setdefault("EXPLAINER_VIDEO_BRAND", "__BRAND__")
# Brand of the HTML page only ("" = the same as the video), e.g. a corporate page around a neutral video.
os.environ.setdefault("EXPLAINER_VIDEO_PAGE_BRAND", "__PAGE_BRAND__")

import engine as E  # noqa: E402
import ui as U  # noqa: E402
from engine import WHITE, MUTED, ACCENT, GREEN, AMBER, INK, appear, rise, header  # noqa: E402,F401

# ---------------------------------------------------------------- languages
# English is the main language. Other languages are optional: delete the "es" entry and the table
# if the video is English only. A second language needs its own script file and voice
# (get_voice.ps1 -Voice es_ES-davefx-medium).
LANG = E.language("en")                     # --lang es selects the Spanish version
CONF = {
    "en": dict(script="script_en.md", voice="en_US-ryan-high", out="__VIDEO_NAME__.mp4",
               title="__PAGE_TITLE_EN__", word="CHAPTER", pron=[(r"\bIT\b", "I T")]),
    "es": dict(script="script_es.md", voice="es_ES-davefx-medium", out="__VIDEO_NAME___es.mp4",
               title="__PAGE_TITLE_ES__", word="CAPÍTULO",
               pron=[(r"\bIntune\b", "Intiún"), (r"\biPhone\b", "aifon")]),
}[LANG]
# On-screen texts are written once, in English; the table translates them for the other language.
# Key = the exact string used in the code. A value of "" hides that text in that language.
ES = {
    "Your new laptop, ready in three steps.": "Tu portátil nuevo, listo en tres pasos.",
    "Your password": "Tu contraseña", "Only if it's temporary": "Solo si es temporal",
    "Step 1 · Password": "Paso 1 · Contraseña", "Change the temporary password": "Cambia la contraseña temporal",
    "Change password": "Cambiar contraseña", "Current password": "Contraseña actual",
    "New password": "Contraseña nueva", "Send": "Enviar",
    "Password": "Contraseña", "Phone": "Móvil", "Laptop": "Portátil",
    "Done.": "Listo.", "Questions? IT Support.": "¿Dudas? Soporte IT.", "Thank you": "Gracias",
}
# `--lang es --lint` lists every on-screen text missing from this table.
if LANG == "es":
    E.translate(ES)

E.configure_voice("piper", CONF["voice"], length_scale=1.0, pron=CONF["pron"])
SCRIPT = E.load_script(os.path.join(HERE, CONF["script"]))

# Links: QR on screen (E.qr(c, "password", ...)) and a button on the page lit during these scenes.
E.add_link("password", "Change password", "https://example.com/password", scenes=["E02"])

STEPS = ["Password", "Phone", "Laptop"]


# ================================================================ scenes
def s_password(c, t, D):
    header(c, t, "Step 1 · Password", "Change the temporary password")
    U.step_tracker(c, t, STEPS, 1)
    a = appear(t, 0.3)
    page = U.browser(c, [120, 260, 1140, 960], "example.com/password", a, tab="Change password")
    x, y = page[0] + 80, page[1] + 90
    c.text((x, y), "Change password", 34, "semibold", INK, a)
    for k, (lab, val, st) in enumerate([("Current password", "temporary1", 1.0),
                                        ("New password", "my-strong-password", 2.0)]):
        U.field(c, [x, y + 120 + k * 110, x + 620, y + 172 + k * 110], lab, E.typed(val, t, st, 18), a,
                focus=st <= t < st + 1.0, password=True)
    b = [x, y + 380, x + 220, y + 432]
    U.button(c, b, "Send", a)
    U.highlight(c, b, t, 3.4)
    U.tap(c, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, t, 3.8)
    qa = appear(t, 0.8)
    E.qr(c, "password", 1480, 520, 300, qa)
    c.text((1480, 730), "example.com/password", 22, "semibold", WHITE, qa, anchor="mm")


# ================================================================ timeline
# (scene id in the script, function, animation length D0, bars, [cue per sentence of its **Voice:**])
# Ids not in the script (like CH1) have no narration. Wrong number of cues -> spread evenly + warning.
SCENES = [
    ("E00", E.cold_open([(0.8, 99, "Your new laptop, ready in three steps.", WHITE)],
                         icons=("laptop", "lock", "phone")), 6.0, E.CINE, [0.8, 3.0]),
    ("CH1", E.chapter("1", "Your password", "Only if it's temporary", CONF["word"]), 3.4, E.CINE, []),
    ("E02", s_password, 6.0, E.NORMAL, [0.3, 3.4]),
    ("E99", E.closing("Done.", "Questions? IT Support.", thanks="Thank you"), 7.0, E.CINE, [0.3]),
]

# Vertical version: which parts of each landscape scene to stack on the phone screen, top to bottom.
VCROPS = {
    "E02": [[100, 50, 1820, 215], [120, 260, 1140, 960], [1290, 330, 1670, 760]],
}

if __name__ == "__main__":
    E.run(SCENES, out=os.path.join(HERE, CONF["out"]), title=CONF["title"], lang=LANG,
          script=SCRIPT, vcrops=VCROPS)
