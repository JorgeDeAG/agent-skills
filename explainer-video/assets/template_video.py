"""
__VIDEO_NAME__.py - Explainer video: __ONE_LINE_TOPIC__
Source: __SOURCE_DOCUMENT__

The narration is in script_en.md (one **Voice:** line per scene, by id); this file only draws.

  python __VIDEO_NAME__.py --lint                 # layout and timing, seconds
  python __VIDEO_NAME__.py --preview previews     # one PNG per scene + previews/_sheet.png
  python __VIDEO_NAME__.py --scene E03 previews   # five moments of scene E03
  python __VIDEO_NAME__.py                        # full render: MP4 + SRT + VTT + HTML
"""
import math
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
# Brand (colours, font, backgrounds, logo): "" = the person's default, "none" = neutral look, or a
# brand name / folder. It must be set before importing the engine; --brand on the command line wins.
os.environ.setdefault("EXPLAINER_VIDEO_BRAND", "__BRAND__")
# Brand of the HTML page only ("" = the same as the video), e.g. a corporate page around a neutral video.
os.environ.setdefault("EXPLAINER_VIDEO_PAGE_BRAND", "__PAGE_BRAND__")

import engine as E  # noqa: E402
from engine import (W, H, WHITE, MUTED, DIM, ACCENT, INDIGO, GREEN, AMBER, RED, CARD, CARD_HI, LINE,  # noqa: E402,F401
                    BG_TOP, PRIMARY, TEAMS, EXCEL, WORD, OUTLOOK, SHAREPOINT, clamp, prog, appear, ease_out,
                    ease_in_out, ease_back, lerp, mix, typed, glow, pill, icon, dark, flow_dots, header,
                    rise, count, numdot, arrow, chevrons, app_icon, ic_check, ic_cross)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "__VIDEO_NAME__.mp4")
SCRIPT = E.load_script(os.path.join(HERE, "script_en.md"))
TITLE = "__PAGE_TITLE__"
LANG = "en"

# Voice: local Piper by default. pron fixes words the voice reads badly (voice only, subtitles keep the text).
E.configure_voice("piper", "en_US-ryan-high", length_scale=1.02,
                  pron=[(r"\bn8n\b", "n eight n"), (r"\bIT\b", "I T")])


# ================================================================ scenes
# Each scene draws one frame at animation time t (seconds, 0..D0). Canvas is 1920x1080.
# Content area: x 120..1800, y 250..980 (the header uses y 60..210).

def s_title(c, t, D):
    shown = typed("Main title of the video", t, 0.4, 30)
    c.text((960, 330), shown, 80, "bold", WHITE, 1, anchor="mm")
    a, dy = rise(t, 1.4, 20)
    c.text((960, 430 + dy), "A short subtitle", 40, "semibold", ACCENT, a, anchor="mm")
    pill(c, 960, 560, "Key message in one line", 26, GREEN, appear(t, 2.4), center=True, h=56, pad=28)


CARDS = [(0.5, GREEN, "check", "First point", "One or two short lines that explain the first point."),
         (2.0, ACCENT, "gear", "Second point", "Keep each card to about twelve words of body text."),
         (3.5, AMBER, "clock", "Third point", "Cards appear on the cue of the sentence that names them.")]


def s_cards(c, t, D):
    header(c, t, "1 · Section", "Three cards that appear with the narration")
    for k, (st, col, ic, title, desc) in enumerate(CARDS):
        a, dy = rise(t, st, 40)
        x, y = 120 + k * 573, 280 + dy
        c.box([x, y, x + 533, y + 440], a, outline=col)
        glow(c.img, x + 266, y + 120, 100, dark(col, 0.45), a * 0.8)
        icon(ic, c, x + 266, y + 120, 90, col, a, **({"ang": t} if ic == "gear" else {}))
        c.text((x + 266, y + 230), title, 32, "bold", WHITE, a, anchor="mm")
        c.para_c(x + 266, y + 280, desc, 22, "regular", MUTED, a, 450)


# ================================================================ timeline
# (scene id in the script, scene function, animation length D0, bars, [cue second per sentence])
# The sentences come from that id's **Voice:** line. Cues must increase and stay below D0 - 0.9;
# the scene grows to fit the voice automatically. Ids not in the script (CH1) are silent.
SCENE_DEFS = [
    ("E00", E.cold_open([(0.8, 3.4, "A short hook line.", WHITE),
                         (4.0, 99, "The problem, in one sentence.", AMBER)],
                        icons=("doc", "gear", "check")), 7.0, E.CINE, [0.8, 4.0]),   # icons: pick 2-4 for the topic
    ("E01", s_title, 6.0, E.NORMAL, [0.4, 2.4]),
    ("CH1", E.chapter("I", "First section", "What this part covers"), 4.0, E.CINE, []),
    ("E02", s_cards, 6.0, E.NORMAL, [0.5, 2.0, 3.5]),
    ("E99", E.closing("Line one of the takeaway.", "Line two of the takeaway."), 8.5, E.CINE, [0.3, 2.9]),
]

if __name__ == "__main__":
    # chapters come from the script's "## Chapter" headings
    E.run(SCENE_DEFS, out=OUT, title=TITLE, lang=LANG, script=SCRIPT)