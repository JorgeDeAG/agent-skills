"""
presentation.py - HTML presentations driven by the engine's narration.

An HTML presentation is the alternative to an MP4 when the screens carry exact data (tables, amounts,
side-by-side comparisons) or must stay small and editable: the engine only synthesises the narration
and fits the scene lengths to it; the scenes are HTML (<name>.scenes.html) drawn on a 1920x1080 stage
that follows the audio. One self-contained page (fonts, images, timeline inline) plus one MP3.
See references/html-presentations.md.

Use it from the video code, in place of E.run():

    import engine as E
    import presentation as P
    ...
    if __name__ == "__main__":
        P.main(E, SCENE_DEFS, here=HERE, name="sales_2026", title=TITLE, lang="bg", script=SCRIPT,
               subs={"en": "script_en.md"}, default_subs="en")

Commands (python <name>.py <command>):
    (none)          narrate + page
    narrate         narration only (engine --audio-only): <name>_narration_audio.wav, .srt, _scenes.json
    page            the page from the last narration: <name>.html, <name>.mp3, <name>_timeline.json,
                    <name>.<lang>.srt/.vtt for the narration and every subtitle language
    lint            engine lint + the scenes file against the script (scene ids, cues per sentence), old
                    markup, i18n placeholders, fixed-height panels and, with labels=[...], every
                    application label against the application's resource files
    shots DIR       one PNG per scene with everything revealed, and DIR/_sheet.png (headless Edge/Chrome)
    record          <name>.mp4 recorded from the page (1920x1080, transitions included, no player UI)

The scenes file holds <section class="scene" data-id="E03"> elements (ids of SCENE_DEFS). Inside, an
element with class "a" appears when sentence data-cue (0, 1...) of that scene starts, plus data-d
seconds; data-off="N" hides it again at sentence N. class "now-able" highlights an element (a table row)
while its own sentence is spoken. {{LOGO}} is the brand logo on dark (data URI), {{brand:relative/path}}
any brand file as a data URI. The player (assets/presentation/player.html) supplies the stage, the CSS
components, subtitles in several languages, chapter buttons, full screen and the ?t= / ?shot / ?subs=
parameters.
"""
import base64
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE_ENGINE = os.path.dirname(os.path.abspath(__file__))
PLAYER = os.path.join(HERE_ENGINE, "..", "assets", "presentation", "player.html")

UI = {
    "bg": dict(play="Пусни", pause="Пауза", position="Позиция", subtitles="Субтитри", noSubs="Без субтитри",
               fullscreen="Цял екран", start="Начало",
               fsHint="Safari на iPhone не позволява истински цял екран. Завъртете телефона хоризонтално; за да скриете и лентата на Safari: Сподели → Добави към началния екран и отворете оттам."),
    "en": dict(play="Play", pause="Pause", position="Position", subtitles="Subtitles", noSubs="No subtitles",
               fullscreen="Full screen", start="Start",
               fsHint="Safari on iPhone does not allow real full screen. Turn the phone sideways for a bigger view; to hide Safari's bar too: Share → Add to Home Screen, and open it from that icon."),
    "es": dict(play="Reproducir", pause="Pausa", position="Posición", subtitles="Subtítulos", noSubs="Sin subtítulos",
               fullscreen="Pantalla completa", start="Inicio",
               fsHint="Safari en iPhone no permite pantalla completa real. Gira el móvil para verlo más grande; para ocultar también la barra de Safari: Compartir → Añadir a pantalla de inicio, y ábrelo desde ese icono."),
    "pl": dict(play="Odtwórz", pause="Pauza", position="Pozycja", subtitles="Napisy", noSubs="Bez napisów",
               fullscreen="Pełny ekran", start="Początek",
               fsHint="Safari na iPhonie nie pozwala na prawdziwy pełny ekran. Obróć telefon poziomo; aby ukryć też pasek Safari: Udostępnij → Do ekranu początkowego i otwórz z tej ikony."),
    "ro": dict(play="Redă", pause="Pauză", position="Poziție", subtitles="Subtitrări", noSubs="Fără subtitrări",
               fullscreen="Ecran complet", start="Început",
               fsHint="Safari pe iPhone nu permite ecran complet real. Întoarceți telefonul orizontal; pentru a ascunde și bara Safari: Partajare → Adăugare la ecranul principal și deschideți de acolo."),
}
SUB_NAMES = {"bg": "Субтитри BG", "en": "Subtitles EN", "es": "Subtítulos ES", "pl": "Napisy PL", "ro": "Subtitrări RO",
             "de": "Untertitel DE", "fr": "Sous-titres FR", "it": "Sottotitoli IT", "pt": "Legendas PT"}
# CSS variable of the player -> brand.json colour key, and the neutral value without a brand
# Neutral look (brand "none", redesigned 2026-12-29 at the user's request: the old navy/mint/peach
# with chamfered cards was a company design). Ink-slate background, sky accent, violet second
# accent, rounded cards. Variable names mint/peach stay for scene compatibility; a brand's
# colors in brand.json override every value here.
COLOR_VARS = [("navy", "bg_top", "#0B101D"), ("navy2", "bg_bot", "#111A2C"), ("card", "card", "#151F33"),
              ("card-hi", "card_hi", "#1C2942"), ("line", "line", "#2C3D5E"), ("text", "text", "#F3F6FC"),
              ("muted", "muted", "#A9B7CC"), ("dim", "dim", "#7F8FA9"), ("mint", "accent", "#38BDF8"),
              ("peach", "accent2", "#A78BFA"), ("primary", "primary", "#2F6FED"), ("ok", "success", "#34D399"),
              ("warn", "warning", "#FBBF24"), ("bad", "danger", "#F87171"), ("paper", "paper", "#F3F6FC"),
              ("ink", "ink", "#0B101D")]
BLANK_PNG = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")


# ---------------------------------------------------------------- helpers
def _ts(x, sep=","):
    ms = int(round(x * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def _nbsp(text):
    """Thousands groups and amounts never split across caption lines: '861 272' and '12,50 €'."""
    text = re.sub(r"(\d) (?=\d{3}\b)", "\\1\u00a0", text)
    return re.sub(r"(\d) (€|EUR|лв\.?|zł|lei|%)", "\\1\u00a0\\2", text)


def _data_uri(path):
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    if path.lower().endswith(".ttf"):
        mime = "font/ttf"
    return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()


def write_subs(base, cues):
    """base.srt and base.vtt from [{start, end, text}]."""
    srt, vtt = [], ["WEBVTT", ""]
    for k, c in enumerate(cues):
        srt += [str(k + 1), f"{_ts(c['start'])} --> {_ts(c['end'])}", c["text"], ""]
        vtt += [f"{_ts(c['start'], '.')} --> {_ts(c['end'], '.')}", c["text"], ""]
    for ext, lines in ((".srt", srt), (".vtt", vtt)):
        with open(base + ext, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines))


def _brand(E):
    d = getattr(E, "PAGE_BRAND_DIR", None) or getattr(E, "BRAND_DIR", None)
    data = {}
    if d and os.path.isfile(os.path.join(d, "brand.json")):
        data = json.load(open(os.path.join(d, "brand.json"), encoding="utf-8"))
    elif getattr(E, "BRAND", None):
        data = E.BRAND  # the control panel's design (brand "none", customised)
    return d, data


def _chapter_sentence(word, num, title):
    word = word[:1].upper() + word[1:].lower()
    return f"{word} {num}. {title.strip()}" + ("" if title.strip()[-1:] in ".!?…" else ".")


def stand_in(E, sid):
    """Scene function for SCENE_DEFS when the page draws the scene: the engine only times the narration
    (an engine preview shows the id). Pair it with cues=None: one cue per sentence, spread evenly."""
    def scene(c, t, D):
        E.header(c, t, "HTML", sid, E.ACCENT)
    scene.__name__ = "html_" + sid
    return scene


# ---------------------------------------------------------------- page
def build_page(E, here, name, title, lang, script, subs=None, default_subs=None, description="",
               chapter_labels=None, sub_names=None, storage_key=None, extra_head=""):
    """Everything from <name>_narration_scenes.json (written by the engine's narration run)."""
    timing_path = os.path.join(here, f"{name}_narration_scenes.json")
    if not os.path.exists(timing_path):
        raise SystemExit(f"{timing_path} not found: run the narration first ('narrate')")
    timing = json.load(open(timing_path, encoding="utf-8"))
    scenes_in = timing["scenes"]
    subs = dict(subs or {})

    # Subtitles: the narration, and one translation per language with the same sentences per scene.
    # A chapter card speaks its heading ("Глава 1. ..."); the translation takes the matching heading of
    # its own script (the k-th "## Chapter" heading for the k-th chapter card).
    tracks = {lang: [dict(start=s["start"], end=s["end"], text=s["text"]) for sc in scenes_in for s in sc["sentences"]]}
    problems = []
    for code, path in subs.items():
        tscript = E.load_script(path if os.path.isabs(path) else os.path.join(here, path))
        heads = list(tscript.chapters)
        cues, k_ch = [], 0
        for sc in scenes_in:
            if sc["chapter_card"]:
                if k_ch < len(heads):
                    num, ttl, _, word = heads[k_ch]
                    texts = [_chapter_sentence(word, E._spoken_num(num), ttl)]
                else:
                    texts = []
                k_ch += 1
            else:
                texts = tscript.sentences(sc["id"])
            if len(texts) != len(sc["sentences"]):
                problems.append(f"{code} {sc['id']}: {len(texts)} sentences, the narration has {len(sc['sentences'])}")
                continue
            cues += [dict(start=s["start"], end=s["end"], text=t) for s, t in zip(sc["sentences"], texts)]
        tracks[code] = cues
    if problems:
        raise SystemExit("Subtitles do not follow the narration:\n  " + "\n  ".join(problems))
    for code in tracks:
        for c in tracks[code]:
            c["text"] = _nbsp(c["text"])
        write_subs(os.path.join(here, f"{name}.{code}"), tracks[code])

    # Chapters: the start, then each chapter card; labels from every script's headings unless given
    order = [lang] + [c for c in subs]
    head_titles = {lang: [c[1] for c in script.chapters]}
    for code, path in subs.items():
        head_titles[code] = [c[1] for c in E.load_script(path if os.path.isabs(path) else os.path.join(here, path)).chapters]
    chapters = [{"t": 0, "labels": {c: UI.get(c, UI["en"])["start"] for c in order}}]
    cards = [sc for sc in scenes_in if sc["chapter_card"]]
    for k, sc in enumerate(cards):
        labels = {c: (head_titles.get(c) or [""] * len(cards))[k] if k < len(head_titles.get(c, [])) else sc["id"]
                  for c in order}
        if chapter_labels and sc["id"] in chapter_labels:
            labels.update(chapter_labels[sc["id"]])
        # Seek to just before the chapter card's spoken line, not after its crossfade:
        # start+transition lands inside "Capítulo" and the button hears "pítulo" (the user, 2026-12-29).
        t = sc["sentences"][0]["start"] - 0.45 if sc["sentences"] else sc["start"]
        chapters.append({"t": round(max(sc["start"], t), 3), "labels": labels})

    names = dict(SUB_NAMES, **(sub_names or {}))
    timeline = {
        "duration": timing["duration"], "audio": f"{name}.mp3", "lang": lang,
        "scenes": [{"id": sc["id"], "start": sc["start"], "end": sc["end"],
                    "cues": [s["start"] for s in sc["sentences"]]} for sc in scenes_in],
        "chapters": chapters, "subs": tracks, "subOrder": order,
        "subNames": {c: names.get(c, c.upper()) for c in order},
        "defaultSubs": default_subs if default_subs is not None else lang,
        "storageKey": storage_key or f"{name}-subs",
    }
    with open(os.path.join(here, f"{name}_timeline.json"), "w", encoding="utf-8") as fh:
        json.dump(timeline, fh, ensure_ascii=False, indent=1)

    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i",
                    os.path.join(here, f"{name}_narration_audio.wav"), "-ac", "1", "-codec:a", "libmp3lame",
                    "-b:a", "96k", os.path.join(here, f"{name}.mp3")], check=True)

    # Brand: colours, web font, backgrounds and logo, all inline
    bdir, b = _brand(E)
    colors = b.get("colors", {})
    css_vars = [f"--{v}: {colors.get(k, d)};" for v, k, d in COLOR_VARS]
    css_vars.append(f"--page: {colors.get('page', '#070B14')};")
    # Card shape: rounded by default; only a brand that asks for chamfer gets cut corners.
    if (b.get("shape") or {}).get("cards") == "chamfer":
        c = int((b.get("shape") or {}).get("chamfer", 24))
        css_vars.append(f"--card-radius: 0px; --card-clip: polygon({c}px 0, 100% 0, 100% calc(100% - {c}px), "
                        f"calc(100% - {c}px) 100%, 0 100%, 0 {c}px);")
    else:
        r = int((b.get("shape") or {}).get("radius", 20))
        css_vars.append(f"--card-radius: {r}px; --card-clip: none;")
    fam = b.get("web_font_family")
    font_file = ((b.get("fonts") or {}).get("regular") or {}).get("file")
    font_face = ""
    if fam and font_file and bdir and os.path.exists(os.path.join(bdir, font_file)):
        font_face = (f'@font-face {{ font-family: "{fam}"; src: url("{_data_uri(os.path.join(bdir, font_file))}") '
                     f'format("truetype"); font-weight: 100 900; font-display: swap; }}')
    family = (f'"{fam}", ' if fam else "") + b.get("web_font_fallback", '"Segoe UI", system-ui, sans-serif')

    def bg(key, fallback):
        rel = (b.get("background") or {}).get(key)
        if rel and bdir and os.path.exists(os.path.join(bdir, rel)):
            return f'background: url("{_data_uri(os.path.join(bdir, rel))}") center / cover;'
        return fallback
    logo_rel = (b.get("logo") or {}).get("on_dark")
    logo = (_data_uri(os.path.join(bdir, logo_rel)) if logo_rel and bdir and os.path.exists(os.path.join(bdir, logo_rel))
            else "data:image/png;base64," + BLANK_PNG)

    scenes_html = open(os.path.join(here, f"{name}.scenes.html"), encoding="utf-8").read()
    scenes_html = scenes_html.replace("{{LOGO}}", logo)
    scenes_html = re.sub(r"\{\{brand:([^}]+)\}\}", lambda m: _data_uri(os.path.join(bdir, m.group(1))), scenes_html)

    ui = UI.get(lang, UI["en"])
    page = open(PLAYER, encoding="utf-8").read()
    for key, val in {"{{LANG}}": lang, "{{TITLE}}": title, "{{DESCRIPTION}}": description or title,
                     "{{FONT_FACE}}": font_face, "{{STYLE_VARS}}": "\n    ".join(css_vars), "{{FONT_FAMILY}}": family,
                     "{{BG_DARK}}": bg("image", "background: radial-gradient(1100px 650px at 88% -12%, "
                                       "color-mix(in srgb, var(--mint) 13%, transparent), transparent 62%), "
                                       "radial-gradient(900px 620px at -12% 112%, "
                                       "color-mix(in srgb, var(--peach) 11%, transparent), transparent 60%), "
                                       "linear-gradient(160deg, var(--navy), var(--navy2));"),
                     "{{BG_CHEV}}": bg("chapter", "background: radial-gradient(1200px 700px at 50% -18%, "
                                       "color-mix(in srgb, var(--mint) 18%, transparent), transparent 65%), "
                                       "radial-gradient(900px 600px at 108% 112%, "
                                       "color-mix(in srgb, var(--peach) 14%, transparent), transparent 60%), "
                                       "linear-gradient(150deg, var(--navy2), var(--navy));"),
                     "{{EXTRA_HEAD}}": extra_head, "{{AUDIO}}": f"{name}.mp3"}.items():
        page = page.replace(key, val)
    page = page.replace("{{SCENES}}", scenes_html)       # after the others: scene text is never rescanned
    page = page.replace("/*{{TIMELINE}}*/null", json.dumps(timeline, ensure_ascii=False))
    page = page.replace("/*{{UI}}*/null", json.dumps(ui, ensure_ascii=False))
    left = sorted(set(re.findall(r"\{\{[A-Za-z_:./-]+\}\}", page)))
    if left:
        raise SystemExit("placeholders not replaced: " + ", ".join(left))
    out = os.path.join(here, f"{name}.html")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(page)

    print(f"{out}: {timeline['duration']:.1f} s, {len(scenes_in)} scenes, "
          f"subtitles {', '.join(f'{c} {len(tracks[c])}' for c in order)}, {os.path.getsize(out) / 1024:.0f} KB")
    for sc in timeline["scenes"]:
        print(f"  {sc['id']:5} {sc['start']:7.2f} {sc['end']:7.2f}  {len(sc['cues'])} cues")
    return out


# ---------------------------------------------------------------- lint of the scenes file
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# i18n placeholders left in visible text: ":count" (Laravel), "{count}" / "{{count}}" (i18next, ICU),
# "%s" / "%d" (printf). A realistic value goes on screen instead.
_PLACEHOLDER = re.compile(r"(?<![\w/:])(:[A-Za-z_]\w*)|(\{\{\s*[\w.]+\s*\}\}|\{[A-Za-z_]\w*\})|(?<!\w)(%[sd])\b")
# elements whose text is an application label (inside an .app panel), checked against labels=[...]
_LABEL_CLASSES = {"btn", "toast", "spill"}


class _Node:
    __slots__ = ("tag", "classes", "attrs", "parent", "text", "line", "scene")

    def __init__(self, tag, attrs, parent, line):
        self.tag, self.attrs, self.parent, self.line = tag, dict(attrs), parent, line
        self.classes = set((self.attrs.get("class") or "").split())
        self.text = []
        self.scene = (self.attrs.get("data-id") if tag == "section" else None) or (parent.scene if parent else None)

    def has_ancestor(self, cls):
        p = self.parent
        while p is not None:
            if cls in p.classes:
                return True
            p = p.parent
        return False


def _parse_scenes(html):
    """(elements with their text, visible text nodes): a small tree over html.parser, standard library."""
    from html.parser import HTMLParser
    elements, texts = [], []

    class Parser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack, self.skip = [], 0

        def handle_starttag(self, tag, attrs):
            if tag in ("style", "script"):
                self.skip += 1
                return
            node = _Node(tag, attrs, self.stack[-1] if self.stack else None, self.getpos()[0])
            elements.append(node)
            if tag not in _VOID:
                self.stack.append(node)

        def handle_startendtag(self, tag, attrs):
            elements.append(_Node(tag, attrs, self.stack[-1] if self.stack else None, self.getpos()[0]))

        def handle_endtag(self, tag):
            if tag in ("style", "script"):
                self.skip = max(0, self.skip - 1)
                return
            for k in range(len(self.stack) - 1, -1, -1):
                if self.stack[k].tag == tag:
                    del self.stack[k:]
                    break

        def handle_data(self, data):
            if self.skip or not data.strip():
                return
            for node in self.stack:
                node.text.append(data)
            texts.append((self.stack[-1] if self.stack else None, data, self.getpos()[0]))

    p = Parser()
    p.feed(html)
    p.close()
    return elements, texts


def _norm_label(text):
    """'＋ Добави ред' / 'Важи от *:' -> 'Добави ред' / 'Важи от': icons, marks and spacing off."""
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^[^\w„“\"«(:{%]+", "", text)      # keeps a leading ':count' / '{n}' / '%s'
    return re.sub(r"[\s:*✓✗×→›]+$", "", text)


class Labels:
    """The labels an application really shows: every string of its resource files (JSON, nested, as in
    src/lang/ui/bg.json) and of plain .txt files (one label per line, e.g. names read from the database).
    Placeholders in a resource (':count', '{n}', '{{n}}', '%s') match any value."""

    def __init__(self, files=(), extra=()):
        self.exact, self.patterns, self.files = set(), [], []
        for f in files:
            self.files.append(os.path.basename(f))
            for s in self._strings(f):
                self.add(s)
        for s in extra:
            self.add(s)

    @staticmethod
    def _strings(path):
        if path.lower().endswith(".json"):
            out = []

            def walk(v):
                if isinstance(v, dict):
                    for x in v.values():
                        walk(x)
                elif isinstance(v, list):
                    for x in v:
                        walk(x)
                elif isinstance(v, str):
                    out.append(v)
            walk(json.loads(Path(path).read_text(encoding="utf-8-sig")))
            return out
        if path.lower().endswith(".txt"):
            return [ln for ln in Path(path).read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
        raise SystemExit(f"labels: {path}: use .json resource files or .txt files with one label per line")

    def add(self, s):
        s = _norm_label(s)
        if not s:
            return
        if _PLACEHOLDER.search(s):
            rx, pos = "", 0
            for m in _PLACEHOLDER.finditer(s):          # the text verbatim, any value for each placeholder
                rx += re.escape(s[pos:m.start()]) + ".+?"
                pos = m.end()
            self.patterns.append(re.compile("^" + rx + re.escape(s[pos:]) + "$", re.I))
        self.exact.add(s.casefold())

    def __contains__(self, label):
        s = _norm_label(label)
        return not s or s.casefold() in self.exact or any(p.match(s) for p in self.patterns)


def _sentence_quotes(sentence):
    """A sentence with an unclosed quote: a quoted label with a period inside ('„Запази.“') was split
    in two, which changes the number of cues."""
    return (sentence.count('"') % 2 or sentence.count("«") != sentence.count("»")
            or (sentence.count("„") + sentence.count("“") + sentence.count("”")) % 2)


def lint_scenes(here, name, script, ids, chapter_ids, labels=None):
    """Checks of the scenes file against the script and the player. Returns the problems:
    - every scene of SCENE_DEFS has a <section data-id>, and no data-cue / data-off / data-until points
      past the scene's last sentence; every section belongs to SCENE_DEFS;
    - markup of the first generation of presentations (__LOGO__, data-hl, .num as chapter number);
    - i18n placeholders (':count', '{n}', '{{n}}', '%s') left in visible text;
    - .app panels with a fixed height (they leave empty bottoms; they grow with their content);
    - a Voice sentence with an unclosed quote (a label's period split the sentence);
    - with labels (a Labels), application labels inside .app panels that the application does not have."""
    path = os.path.join(here, f"{name}.scenes.html")
    if not os.path.exists(path):
        return [f"{path} not found"]
    html = Path(path).read_text(encoding="utf-8")
    parts = re.split(r'(<section\b[^>]*\bdata-id="([^"]+)")', html)
    found, problems = {}, []
    for k in range(1, len(parts), 3):
        found[parts[k + 1]] = parts[k + 2]
    for sid in ids:
        if sid not in found:
            problems.append(f"{sid}: no <section data-id=\"{sid}\"> in {os.path.basename(path)}")
            continue
        n = 1 if sid in chapter_ids else len(script.sentences(sid))
        for attr in ("data-cue", "data-off", "data-until"):
            for v in re.findall(attr + r'="(\d+)"', found[sid]):
                limit = n if attr == "data-until" else n - 1
                if int(v) > limit:
                    problems.append(f"{sid}: {attr}=\"{v}\" but the scene has {n} sentence(s)")
    for sid in found:
        if sid not in ids:
            problems.append(f"{sid}: section in the scenes file but not in SCENE_DEFS")
    for sid in ids:
        if sid in chapter_ids:
            continue
        for k, s in enumerate(script.sentences(sid)):
            if _sentence_quotes(s):
                problems.append(f"{sid}: sentence {k + 1} of the Voice line has an unclosed quote ({s[:60]!r}): "
                                "a period inside a quoted label splits the sentence; write the label without it")

    def at(node, line=None):
        return f"{node.scene or 'line ' + str(line or node.line)}"

    if "__LOGO__" in html:
        problems.append("__LOGO__ is the placeholder of the old build scripts: write src=\"{{LOGO}}\"")
    elements, texts = _parse_scenes(html)
    for el in elements:
        if any(a in el.attrs for a in ("data-hl", "data-hl-d")):
            problems.append(f"{at(el)}: data-hl is old markup: use class=\"now-able\" data-cue=\"N\" (data-until=\"M\")")
        if "num" in el.classes and el.has_ancestor("chap"):
            problems.append(f"{at(el)}: .num inside a chapter card is now the numbered circle: "
                            "the chapter number is <div class=\"no\">")
        if "app" in el.classes and re.search(r"(?<![-\w])height\s*:", el.attrs.get("style") or ""):
            problems.append(f"{at(el)}: .app with a fixed height leaves an empty bottom: "
                            "leave the height out, the panel grows with its content")
    for node, data, line in texts:
        for m in _PLACEHOLDER.finditer(data):
            problems.append(f"{at(node, line) if node else 'line ' + str(line)}: placeholder "
                            f"{m.group(0)!r} in visible text ({data.strip()[:50]!r}): put a realistic value")
    if labels is not None:
        src = ", ".join(labels.files) or "the labels given"
        for el in elements:
            if el.attrs.get("data-label") == "no":
                continue
            in_app = "app" in el.classes or el.has_ancestor("app")
            is_label = "data-label" in el.attrs or (in_app and (
                el.tag == "label" or el.classes & _LABEL_CLASSES
                or (el.tag == "th" and el.has_ancestor("ui"))
                or (el.tag == "span" and el.parent is not None and "tabs" in el.parent.classes)))
            text = "".join(el.text)
            if is_label and _norm_label(text) and text not in labels:
                problems.append(f"{at(el)}: label {_norm_label(text)!r} is not in {src}: copy it verbatim from "
                                "the application's resource file (database names: extra_labels, or data-label=\"no\")")
    return problems


# ---------------------------------------------------------------- browser (shots and recording)
class _Browser:
    """Headless Edge/Chrome over the debugging protocol, standard library only (check_page.py's client,
    plus events: screencast frames arrive between replies)."""

    def __init__(self, width=1920, height=1080):
        import check_page as C
        import shutil
        import urllib.request
        self.C, self.shutil = C, shutil
        exe = C.find_browser()
        if not exe:
            raise SystemExit("No Edge or Chrome found (set EXPLAINER_VIDEO_BROWSER to its path).")
        self.profile, port = tempfile.mkdtemp(prefix="ev_present_"), C.free_port()
        extra = ["--no-sandbox", "--disable-dev-shm-usage"] if os.name != "nt" and os.geteuid() == 0 else []
        self.proc = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check"] + extra + [
                                      "--disable-extensions", "--mute-audio", "--autoplay-policy=no-user-gesture-required",
                                      f"--window-size={width},{height}", f"--user-data-dir={self.profile}",
                                      f"--remote-debugging-port={port}", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}"
        for _ in range(80):
            try:
                urllib.request.urlopen(base + "/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        tab = json.load(urllib.request.urlopen(urllib.request.Request(base + "/json/new?about:blank", method="PUT")))
        self.ws = C.WS(tab["webSocketDebuggerUrl"])
        self.ws.call("Page.enable")
        self.ws.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)

    def open(self, page, query="shot&subs=none"):
        self.ws.call("Page.navigate", url=Path(page).resolve().as_uri() + "?" + query)
        time.sleep(2.0)
        self.js("(() => { const s = document.createElement('style');"
                " s.textContent = '#bar,#caption,#start,#fsHint{display:none!important} #view{inset:0!important}';"
                " document.head.appendChild(s); window.manualClock(); dispatchEvent(new Event('resize')); return 1; })()")

    def js(self, expr):
        r = self.ws.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"page error: {r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    def png(self, path):
        Path(path).write_bytes(base64.b64decode(self.ws.call("Page.captureScreenshot", format="png")["data"]))

    # --- raw messages, for the screencast
    def send(self, method, **params):
        ws = self.ws
        ws.n += 1
        data = json.dumps({"id": ws.n, "method": method, "params": params}).encode()
        import struct
        L = len(data)
        hdr = bytes([0x81]) + (bytes([0x80 | L]) if L < 126 else bytes([0x80 | 126]) + struct.pack(">H", L)
                               if L < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", L))
        mask = os.urandom(4)
        ws.s.sendall(hdr + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(data)))
        return ws.n

    def recv(self, timeout=0.5):
        """Next message, or None after `timeout` seconds without a complete one (the browser sends no
        screencast frame while nothing on the page changes). Partial data stays buffered."""
        import socket
        import struct
        ws = self.ws
        end = time.time() + timeout
        while True:
            buf, pos, msg, done = ws.rest, 0, b"", False
            while True:                      # parse whole frames already in the buffer
                if len(buf) - pos < 2:
                    break
                b0, b1 = buf[pos], buf[pos + 1]
                n, hl = b1 & 0x7F, 2
                if n == 126:
                    if len(buf) - pos < 4:
                        break
                    n, hl = struct.unpack(">H", buf[pos + 2:pos + 4])[0], 4
                elif n == 127:
                    if len(buf) - pos < 10:
                        break
                    n, hl = struct.unpack(">Q", buf[pos + 2:pos + 10])[0], 10
                if len(buf) - pos < hl + n:
                    break
                msg += buf[pos + hl:pos + hl + n]
                pos += hl + n
                if b0 & 0x80:
                    done = True
                    break
            if done:
                ws.rest = buf[pos:]
                return json.loads(msg)
            left = end - time.time()
            if left <= 0:
                return None
            ws.s.settimeout(left)
            try:
                chunk = ws.s.recv(1 << 20)
            except socket.timeout:
                return None
            finally:
                ws.s.settimeout(60)
            if not chunk:
                raise ConnectionError("the browser closed the connection")
            ws.rest += chunk

    def close(self):
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        time.sleep(0.5)
        self.shutil.rmtree(self.profile, ignore_errors=True)


def shots(E, here, name, out_dir, only=None):
    """One PNG per scene with all its parts revealed (1.6 s after its last sentence starts), and a
    contact sheet. The check to run after every change of the scenes file."""
    page = os.path.join(here, f"{name}.html")
    tl = json.load(open(os.path.join(here, f"{name}_timeline.json"), encoding="utf-8"))
    os.makedirs(out_dir, exist_ok=True)
    br = _Browser()
    made = []
    try:
        br.open(page)
        for sc in tl["scenes"]:
            if only and sc["id"] not in only:
                continue
            t = min((sc["cues"][-1] if sc["cues"] else sc["start"]) + 1.6, sc["end"] - 0.55)
            br.js(f"render({t:.3f})")
            time.sleep(0.25)
            p = os.path.join(out_dir, f"{sc['id']}_{t:07.2f}s.png")
            br.png(p)
            made.append((p, f"{sc['id']}  {t:.0f}s"))
            print("saved", p)
    finally:
        br.close()
    if made and hasattr(E, "contact_sheet"):
        print("CONTACT SHEET", E.contact_sheet(made, os.path.join(out_dir, "_sheet.png"), 3, 640))


def record(here, name, fps=30):
    """<name>.mp4: the page played on the wall clock in a headless browser (CSS transitions included),
    captured with the browser's screencast and encoded with the narration. For players that only take
    MP4. Takes about the length of the presentation."""
    import imageio_ffmpeg
    page = os.path.join(here, f"{name}.html")
    tl = json.load(open(os.path.join(here, f"{name}_timeline.json"), encoding="utf-8"))
    tmp = tempfile.mkdtemp(prefix="ev_rec_")
    import atexit
    import shutil
    atexit.register(shutil.rmtree, tmp, True)     # frames (hundreds of MB) go even if the run fails
    br = _Browser()
    frames = []
    try:
        br.open(page, "subs=none")
        br.js("(() => { const st = document.getElementById('start'); if (st) st.remove(); render(0); return 1; })()")
        time.sleep(1.0)
        br.send("Page.startScreencast", format="jpeg", quality=92, maxWidth=1920, maxHeight=1080)
        time.sleep(0.5)
        start_id = br.send("Runtime.evaluate", returnByValue=True, expression=(
            "(() => { const s = performance.now(); setInterval(() => render((performance.now() - s) / 1000), 16);"
            " return (performance.timeOrigin + s) / 1000; })()"))
        start_ts, deadline, t_wait = None, None, time.time() + 30
        while True:
            m = br.recv() or {}
            if m.get("id") == start_id:
                start_ts = m["result"]["result"]["value"]
                deadline = time.time() + tl["duration"] + 0.8
            elif m.get("method") == "Page.screencastFrame":
                p = m["params"]
                f = os.path.join(tmp, f"f{len(frames):06d}.jpg")
                Path(f).write_bytes(base64.b64decode(p["data"]))
                frames.append((f, p["metadata"]["timestamp"]))
                br.send("Page.screencastFrameAck", sessionId=p["sessionId"])
            if deadline and time.time() > deadline:
                break
            if not deadline and time.time() > t_wait:
                raise SystemExit("the page did not answer: is render() defined (built with presentation.py)?")
        br.send("Page.stopScreencast")
    finally:
        br.close()
    usable = [fr for k, fr in enumerate(frames) if k + 1 < len(frames) and frames[k + 1][1] > start_ts]
    if not usable:
        raise SystemExit("no frames captured")
    lines, prev = [], start_ts
    for k, (f, ts) in enumerate(usable):
        nxt = usable[k + 1][1] if k + 1 < len(usable) else start_ts + tl["duration"]
        lines += [f"file '{f.replace(os.sep, '/')}'", f"duration {max(0.001, nxt - max(prev, ts, start_ts)):.4f}"]
        prev = nxt
    lines.append(f"file '{usable[-1][0].replace(os.sep, '/')}'")
    Path(tmp, "frames.txt").write_text("\n".join(lines), encoding="utf-8")
    out = os.path.join(here, f"{name}.mp4")
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", os.path.join(tmp, "frames.txt"), "-i", os.path.join(here, f"{name}.mp3"),
                    "-t", str(tl["duration"]), "-map", "0:v", "-map", "1:a",
                    "-vf", f"fps={fps},scale=1920:1080:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "slow",
                    "-crf", "24", "-tune", "animation", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out],
                   check=True)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{out}: {len(usable)} frames, {os.path.getsize(out) / 1048576:.1f} MB")


# ---------------------------------------------------------------- command line
def unbuffered():
    """Progress reaches a redirected log line by line (python x.py *> render.log)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except (AttributeError, ValueError):
            pass


def main(E, scene_defs, here, name, title, lang, script, subs=None, default_subs=None, description="",
         chapter_labels=None, sub_names=None, storage_key=None, labels=None, extra_labels=None, argv=None):
    """labels: resource files of the application the video shows (["…/src/lang/ui/bg.json"], .json or
    .txt), relative to here or absolute; lint and page then check every label inside the .app panels
    of the scenes against them. extra_labels: names that come from the database, not from the files."""
    unbuffered()
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv.pop(0) if argv and not argv[0].startswith("-") else "all"
    narration = os.path.join(here, f"{name}_narration.mp4")
    ids = [d[0] for d in scene_defs if isinstance(d[0], str)]
    chapter_ids = [d[0] for d in scene_defs if isinstance(d[0], str) and getattr(d[1], "chapter_card", None)]
    known = None
    if labels or extra_labels:
        known = Labels([p if os.path.isabs(p) else os.path.join(here, p) for p in (labels or [])], extra_labels or [])
    if cmd == "lint":
        E.run(scene_defs, out=narration, title=title, lang=lang, script=script, argv=["--lint"])
        probs = lint_scenes(here, name, script, ids, chapter_ids, labels=known)
        print(f"Scenes lint: {len(probs)} problem(s)")
        for p in probs:
            print("  SCENES", p)
        return 1 if probs else 0
    if cmd in ("all", "narrate"):
        E.run(scene_defs, out=narration, title=title, lang=lang, script=script, argv=["--audio-only"] + argv)
    if cmd in ("all", "page"):
        probs = lint_scenes(here, name, script, ids, chapter_ids, labels=known)
        for p in probs:
            print("  SCENES", p)
        build_page(E, here, name, title, lang, script, subs=subs, default_subs=default_subs, description=description,
                   chapter_labels=chapter_labels, sub_names=sub_names, storage_key=storage_key)
    elif cmd == "shots":
        shots(E, here, name, argv[0] if argv else os.path.join(here, "shots"), only=argv[1:] or None)
    elif cmd == "record":
        record(here, name)
    elif cmd not in ("narrate",):
        raise SystemExit(f"unknown command {cmd!r}: narrate, page, lint, shots DIR [IDS], record")
    return 0
