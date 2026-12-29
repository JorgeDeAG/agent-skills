"""
__NAME__.py - "__TITLE__": HTML presentation (references/html-presentations.md).

The engine times the narration of script___LANG__.md; the page draws the scenes of __NAME__.scenes.html.

  <venv python> __NAME__.py lint            script, cues and scenes file
  <venv python> __NAME__.py                 narration + page
  <venv python> __NAME__.py page            page only (after editing the scenes or a subtitle script)
  <venv python> __NAME__.py shots shots     one PNG per scene + shots/_sheet.png
  <venv python> __NAME__.py record          MP4 recorded from the page (optional)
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
os.environ.setdefault("EXPLAINER_VIDEO_BRAND", "__BRAND__")

import engine as E  # noqa: E402
import presentation as P  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "__NAME__"
LANG = "__LANG__"
SCRIPT = E.load_script(os.path.join(HERE, f"script_{LANG}.md"))
TITLE = "__TITLE__"

# Local Piper voice: the narration may name companies, people and amounts.
# Cloud voice (edge): keep the Voice lines generic and the real data on screen only, e.g.
#   E.configure_voice("edge", "bg-BG-KalinaNeural", pron=[])
# The brand's pron_<lang>.json rules (product names, acronyms) are added automatically.
E.configure_voice_from_config(pron=[])  # panel voice (Álvaro +10 % by default); override per video with configure_voice

# The page draws every scene; the engine only needs the ids, the chapter cards and one cue per sentence.
html = lambda *ids: [(sid, P.stand_in(E, sid), 3.0, E.NORMAL, None) for sid in ids]
SCENE_DEFS = (
    html("E00", "E01", "E02")
    + [("CH1", E.chapter("1", "__CHAPTER_1__", "", word="CHAPTER"), 3.0, E.CINE, [])]
    + html("E03", "E04", "E05", "E06")
    + html("E99")
)

if __name__ == "__main__":
    sys.exit(P.main(E, SCENE_DEFS, here=HERE, name=NAME, title=TITLE, lang=LANG, script=SCRIPT,
                    subs={},                 # e.g. {"en": "script_en.md"}: same sentences per scene
                    default_subs=None,       # subtitles shown first (None = the narration's language)
                    labels=[],               # video about an application: its resource files, e.g. [r"…\src\lang\ui\bg.json"]
                    extra_labels=[],         # labels that come from its database (concept names, catalog items)
                    description=TITLE))
