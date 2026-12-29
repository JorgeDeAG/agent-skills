"""
fetch_source.py - Read the source of a video (a .md / .txt file or a web page) into a Markdown file,
together with the images that illustrate it.

  <venv python> fetch_source.py https://example.com/procedure   source.md
  <venv python> fetch_source.py notes.md                        source.md

Web pages are converted to plain Markdown (headings, paragraphs, lists, simple tables, code),
without menus, scripts or styles, so the whole text can be read and quoted exactly. The first line
records where it came from. Images in the content (screenshots of the process, diagrams) are saved
as source_images/NN.png next to the output, referenced in place as ![alt](source_images/NN.png),
and shown together in source_images/_images_sheet.png. Icons smaller than 120 px are dropped.
Images referenced by a local .md file are collected the same way.

Pages behind a login (SharePoint, Confluence, intranet) cannot be read this way: the script
says so, and the person should save the page as .md/.txt (with its images) or paste the text.
"""
import datetime
import html
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

TEXT_EXT = (".md", ".markdown", ".txt", ".text")
SKIP = {"head", "script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "button",
        "iframe", "template"}
BLOCK = {"p", "div", "section", "article", "main", "br", "tr", "table", "ul", "ol", "blockquote", "figure",
         "dl", "dd", "dt"}
NOISE = re.compile(r"\b(nav|navbar|navigation|sidebar|sphinxsidebar|breadcrumbs?|menu|footer|header|related|toc|"
                   r"cookie|banner)\b")
UA = "explainer-video/1.0 (document reader)"
MIN_SIDE = 120          # smaller images are icons, bullets, avatars
MAX_IMAGES = 60


class ToMarkdown(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.pre, self.cells, self.row = [], 0, 0, None, None
        self.title, self._in_title = "", False
        self.only_main = False      # set when the page has <main>/<article>: keep only that
        self.main_depth = 0
        self.attr_skip, self.attr_depth = None, 0
        self.images = []            # (src, alt) in reading order; placeholders IMG#n in the text

    def nl(self, n=1):
        tail = "".join(self.out[-3:])
        need = n - (len(tail) - len(tail.rstrip("\n")))
        if need > 0:
            self.out.append("\n" * need)

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
            return
        if self.attr_skip:
            if tag == self.attr_skip:
                self.attr_depth += 1
            return
        if tag in SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        a = dict(attrs)
        if tag in ("main", "article") or a.get("role") == "main":
            self.main_depth += 1
        marks = " ".join([a.get("class") or "", a.get("id") or "", a.get("role") or ""]).lower()
        if tag not in ("html", "body", "main", "article") and NOISE.search(marks):
            self.attr_skip, self.attr_depth = tag, 1
            return
        if self.only_main and not self.main_depth:
            return
        if tag == "img":
            src = a.get("data-src") or a.get("src") or ""
            if not src and a.get("srcset"):
                src = a["srcset"].split(",")[-1].strip().split(" ")[0]
            if src and not src.startswith("data:"):
                self.images.append((src, (a.get("alt") or "").strip()))
                self.nl(2)
                self.out.append(f"IMG#{len(self.images) - 1}")
                self.nl(2)
            return
        if re.fullmatch(r"h[1-6]", tag):
            self.nl(2)
            self.out.append("#" * int(tag[1]) + " ")
        elif tag == "li":
            self.nl()
            self.out.append("- ")
        elif tag == "pre":
            self.pre += 1
            self.nl(2)
            self.out.append("```\n")
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cells = []
        elif tag in BLOCK:
            self.nl(2 if tag in ("p", "table", "blockquote") else 1)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
            return
        if self.attr_skip:
            if tag == self.attr_skip:
                self.attr_depth -= 1
                if self.attr_depth == 0:
                    self.attr_skip = None
            return
        if tag in ("main", "article") and self.main_depth:
            self.main_depth -= 1
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if re.fullmatch(r"h[1-6]", tag) or tag in ("p", "li"):
            self.nl(2 if tag != "li" else 1)
        elif tag == "pre":
            self.pre = max(0, self.pre - 1)
            self.out.append("\n```")
            self.nl(2)
        elif tag in ("td", "th") and self.cells is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cells).split()))
            self.cells = None
        elif tag == "tr" and self.row is not None:
            if any(self.row):
                self.nl()
                self.out.append("| " + " | ".join(self.row) + " |")
                self.nl()
            self.row = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self.skip or self.attr_skip or (self.only_main and not self.main_depth):
            return
        data = data.replace("¶", "")
        if self.cells is not None:
            self.cells.append(data)
        elif self.pre:
            self.out.append(data)
        else:
            text = re.sub(r"\s+", " ", data)
            if text.strip():
                self.out.append(text)

    def markdown(self):
        txt = "".join(self.out)
        txt = re.sub(r"[ \t]+\n", "\n", txt)
        txt = re.sub(r"\n{3,}", "\n\n", txt)
        return txt.strip() + "\n"


def http_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def fetch(url):
    """Return (markdown with IMG#n placeholders, page title, [(absolute image url, alt)])."""
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "text/html,text/plain,text/markdown;q=0.9,*/*;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            final, ctype = r.geturl(), r.headers.get("Content-Type", "")
            body = r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            sys.exit(f"The page needs a login ({e.code}). Save it as .md/.txt or paste its text instead.")
        sys.exit(f"Could not read the page: HTTP {e.code}")
    except urllib.error.URLError as e:
        sys.exit(f"Could not reach the page: {e.reason}")
    charset = re.search(r"charset=([\w-]+)", ctype)
    text = body.decode(charset.group(1) if charset else "utf-8", errors="replace")
    if final != url and re.search(r"login|signin|sign-in|oauth|adfs", final, re.I):
        sys.exit("The page redirected to a login. Save it as .md/.txt or paste its text instead.")
    if "html" not in ctype and not text.lstrip().startswith("<"):
        return text, "", []
    p = ToMarkdown()
    p.only_main = bool(re.search(r"<(main|article)[\s>]|role=.main.", text, re.I))
    p.feed(text)
    images = [(urllib.parse.urljoin(final, s), alt) for s, alt in p.images]
    return p.markdown(), html.unescape(p.title.strip()), images


# ---------------------------------------------------------------- images
def save_images(images, out_md, opener):
    """Save images as source_images/NN.png next to out_md. Returns {placeholder index: (path, alt, w, h)}."""
    from io import BytesIO
    from PIL import Image
    folder = os.path.join(os.path.dirname(os.path.abspath(out_md)), "source_images")
    kept = {}
    for i, (src, alt) in enumerate(images[:MAX_IMAGES]):
        try:
            im = Image.open(BytesIO(opener(src)))
            im.load()
        except Exception as e:  # noqa: BLE001
            print(f"  image skipped ({e.__class__.__name__}): {src[:90]}")
            continue
        if min(im.size) < MIN_SIDE:
            continue
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{len(kept) + 1:02d}.png")
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA")
        im.save(path)
        kept[i] = (path, alt, im.width, im.height)
    if kept:
        sheet(kept, os.path.join(folder, "_images_sheet.png"))
    return kept


def sheet(kept, out, cols=4, cell=440):
    """All kept images as labelled thumbnails (aspect ratio kept), to review them in one look."""
    from PIL import Image, ImageDraw
    items = list(kept.values())
    rows = (len(items) + cols - 1) // cols
    lab = 30
    im = Image.new("RGB", (cols * (cell + 10) + 10, rows * (cell + lab + 10) + 10), (40, 44, 52))
    d = ImageDraw.Draw(im)
    for k, (path, alt, w, h) in enumerate(items):
        x, y = 10 + (k % cols) * (cell + 10), 10 + (k // cols) * (cell + lab + 10)
        th = Image.open(path).convert("RGB")
        th.thumbnail((cell, cell))
        im.paste(th, (x + (cell - th.width) // 2, y + (cell - th.height) // 2))
        d.text((x + 4, y + cell + 6), f"{os.path.basename(path)}  {w}x{h}  {alt[:40]}", fill=(230, 235, 240))
    im.save(out)


def put_images(text, kept, out_md):
    base = os.path.dirname(os.path.abspath(out_md))

    def rep(m):
        i = int(m.group(1))
        if i not in kept:
            return ""
        path, alt, w, h = kept[i]
        rel = os.path.relpath(path, base).replace(os.sep, "/")
        return "![%s](%s)  <!-- %dx%d -->" % (alt or "image", rel, w, h)
    text = re.sub(r"IMG#(\d+)", rep, text)
    return re.sub(r"\n{3,}", "\n\n", text)


# ---------------------------------------------------------------- main
def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "source.md"
    if re.match(r"https?://", src):
        text, title, images = fetch(src)
        head = f"<!-- Source: {src} | read {datetime.date.today().isoformat()} -->\n"
        if title and not text.lstrip().startswith("#"):
            head += f"# {title}\n\n"
        text = head + text
        kept = save_images(images, out, http_bytes)
    else:
        if not src.lower().endswith(TEXT_EXT):
            sys.exit("Sources must be .md, .txt or a URL. Export other formats (Word, PDF) to text first.")
        with open(src, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
        here = os.path.dirname(os.path.abspath(src))
        images = []

        def mark(m):
            images.append((m.group(2), m.group(1)))
            return f"IMG#{len(images) - 1}"
        text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)[^)]*\)", mark, text)

        def opener(p):
            if re.match(r"https?://", p):
                return http_bytes(p)
            with open(os.path.join(here, urllib.parse.unquote(p)), "rb") as f:
                return f.read()
        kept = save_images(images, out, opener)
    text = put_images(text, kept, out)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    words = len(text.split())
    print(f"saved {out}: {words} words, {len(kept)} images"
          + (" (overview: source_images/_images_sheet.png)" if kept else ""))
    if words < 150:
        print("WARNING: very little text. The page may be built by JavaScript or need a login; "
              "check the file, or ask for the text as .md/.txt.")


if __name__ == "__main__":
    main()
