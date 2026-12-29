"""Check a video's HTML page at many window sizes, in a headless Edge or Chrome already on the PC.

    <venv python> check_page.py <name>.html [--shots DIR] [--sizes desk_1920x1080 phone_390x844 ...]

For each size (big screens, laptops, browser windows with toolbars, low windows, tablets, phones
upright and sideways) it measures: page scroll, parts outside the window, the video bigger than its
area, cut text (title, note, buttons), the note on more than one line, a chapter list that scrolls
inside, and how much of the window the video takes. It prints only what is wrong; `--shots` also saves
a screenshot per size, to look at only the sizes that failed.

Nothing is downloaded or installed: it talks to the browser over its local debugging port with the
standard library, using a throwaway browser profile that is deleted at the end. Without Edge or
Chrome it says so and exits with code 0 (the check is skipped, nothing is blocked). Exit code 1 when
some size has a problem.
"""
import argparse, base64, json, os, shutil, socket, struct, subprocess, sys, tempfile, time
import urllib.request
from pathlib import Path

# name, width, height, mobile (touch, phone-style viewport)
SIZES = [
    ("desk_2560x1440", 2560, 1440, False), ("desk_1920x1080", 1920, 1080, False),
    ("desk_1920x950_browser", 1920, 950, False), ("desk_1680x1050", 1680, 1050, False),
    ("desk_1536x730_browser", 1536, 730, False), ("desk_1440x900", 1440, 900, False),
    ("desk_1366x650_browser", 1366, 650, False), ("desk_1280x1024", 1280, 1024, False),
    ("desk_1280x720", 1280, 720, False), ("desk_1024x768", 1024, 768, False),
    ("ultrawide_3440x1300", 3440, 1300, False), ("half_960x1000", 960, 1000, False),
    ("half_880x1000", 880, 1000, False), ("narrow_800x600", 800, 600, False),
    ("low_1280x560", 1280, 560, False), ("low_1280x480", 1280, 480, False),
    ("tablet_1024x1366", 1024, 1366, True), ("tablet_820x1180", 820, 1180, True),
    ("tablet_1180x820_sideways", 1180, 820, True), ("phone_390x844", 390, 844, True),
    ("phone_360x740", 360, 740, True), ("phone_430x932", 430, 932, True),
    ("phone_320x568", 320, 568, True), ("phone_844x390_sideways", 844, 390, True),
    ("phone_740x360_sideways", 740, 360, True),
]

# Runs in the page. A chapter column that scrolls inside is fine in a very low window (phone held
# sideways), so it is only reported above 520 px.
MEASURE = r"""(() => {
  const W = innerWidth, H = innerHeight, de = document.documentElement, issues = [];
  if (de.scrollWidth > W + 1) issues.push("page wider than the window by " + (de.scrollWidth - W) + " px");
  if (de.scrollHeight > H + 1) issues.push("page taller than the window by " + (de.scrollHeight - H) + " px");
  const box = s => { const e = document.querySelector(s); if (!e) return null;
    if (getComputedStyle(e).display === "none") return null; return {e, r: e.getBoundingClientRect()}; };
  for (const s of ["header", ".stage", "video", "aside", "p.note"]) {
    const b = box(s); if (!b) continue; const r = b.r;
    if (r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1)
      issues.push(s + " outside the window [" + [r.left, r.top, r.right, r.bottom].map(Math.round) + "]");
  }
  const st = box(".stage"), vd = box("video");
  if (st && vd && (vd.r.bottom > st.r.bottom + 1 || vd.r.right > st.r.right + 1))
    issues.push("video larger than its area");
  const h1 = document.querySelector("h1");
  if (h1 && h1.scrollWidth > h1.clientWidth + 1) issues.push("title cut");
  const n = box("p.note");
  if (n) { const lh = parseFloat(getComputedStyle(n.e).lineHeight) || 16;
    const lines = Math.round(n.r.height / lh); if (lines > 1) issues.push("note on " + lines + " lines");
    if (n.e.scrollWidth > n.e.clientWidth + 1) issues.push("note cut"); }
  const a = box("aside");
  if (a && H > 520 && a.e.scrollHeight > a.e.clientHeight + 1 && getComputedStyle(a.e).overflowY !== "visible")
    issues.push("chapter list scrolls inside (" + (a.e.scrollHeight - a.e.clientHeight) + " px hidden)");
  for (const el of document.querySelectorAll(".links a, .links small, .chapters button"))
    if (getComputedStyle(el).display !== "none" && el.scrollWidth > el.clientWidth + 1) {
      issues.push("text cut in a button: " + el.textContent.slice(0, 40)); break; }
  const v = vd ? vd.r : null;
  const share = v ? Math.round(100 * v.width * v.height / (W * H)) : 0;
  if (v && share < 20) issues.push("video takes only " + share + "% of the window");
  return {issues, video: v ? [Math.round(v.width), Math.round(v.height)] : null, share};
})()"""


def find_browser():
    env = os.environ.get("EXPLAINER_VIDEO_BROWSER")
    cands = [env] if env else []
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            cands += [os.path.join(base, r"Microsoft\Edge\Application\msedge.exe"),
                      os.path.join(base, r"Google\Chrome\Application\chrome.exe")]
    cands += ["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    for name in ("microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable",
                 "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            cands.append(p)
    return next((c for c in cands if c and os.path.isfile(c)), None)


class WS:
    """Just enough of a websocket client for the browser's debugging protocol."""

    def __init__(self, url):
        host, path = url[len("ws://"):].split("/", 1)
        h, p = host.rsplit(":", 1)
        self.s = socket.create_connection((h, int(p)), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        self.rest, self.n = buf.split(b"\r\n\r\n", 1)[1], 0

    def _read(self, k):
        while len(self.rest) < k:
            chunk = self.s.recv(1 << 20)
            if not chunk:
                raise ConnectionError("the browser closed the connection")
            self.rest += chunk
        d, self.rest = self.rest[:k], self.rest[k:]
        return d

    def call(self, method, **params):
        self.n += 1
        data = json.dumps({"id": self.n, "method": method, "params": params}).encode()
        L = len(data)
        hdr = bytes([0x81]) + (bytes([0x80 | L]) if L < 126 else
                               bytes([0x80 | 126]) + struct.pack(">H", L) if L < 65536 else
                               bytes([0x80 | 127]) + struct.pack(">Q", L))
        mask = os.urandom(4)
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
        while True:
            msg = b""
            while True:
                b0, b1 = self._read(2)
                n = b1 & 0x7F
                if n == 126: n = struct.unpack(">H", self._read(2))[0]
                elif n == 127: n = struct.unpack(">Q", self._read(8))[0]
                msg += self._read(n)
                if b0 & 0x80:
                    break
            m = json.loads(msg)
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error']}")
                return m.get("result", {})


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("page", help="the video's .html page")
    ap.add_argument("--shots", help="also save one screenshot per size in this folder")
    ap.add_argument("--sizes", nargs="+", help="only these sizes (names as printed)")
    ap.add_argument("--wait", type=float, default=1.2, help="seconds to let the page settle per size")
    a = ap.parse_args()

    page = Path(a.page).resolve()
    if not page.is_file():
        sys.exit(f"Page not found: {page}")
    sizes = [s for s in SIZES if not a.sizes or s[0] in a.sizes]
    browser = find_browser()
    if not browser:
        print("Page check skipped: no Edge or Chrome found (set EXPLAINER_VIDEO_BROWSER to its path).")
        return 0
    if a.shots:
        os.makedirs(a.shots, exist_ok=True)

    profile, port = tempfile.mkdtemp(prefix="ev_pagecheck_"), free_port()
    extra = ["--no-sandbox", "--disable-dev-shm-usage"] if os.name != "nt" and os.geteuid() == 0 else []
    proc = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--no-first-run"] + extra + [
                             "--no-default-browser-check", "--disable-extensions", "--mute-audio",
                             f"--user-data-dir={profile}", f"--remote-debugging-port={port}", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failed = 0
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            print("Page check skipped: the headless browser did not start.")
            return 0
        tab = json.load(urllib.request.urlopen(urllib.request.Request(base + "/json/new?about:blank", method="PUT")))
        ws = WS(tab["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        print(f"Page check: {page.name}, {len(sizes)} window sizes")
        for name, w, h, mobile in sizes:
            ws.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile,
                    screenOrientation={"type": "portraitPrimary" if h >= w else "landscapePrimary", "angle": 0})
            ws.call("Emulation.setTouchEmulationEnabled", enabled=mobile)
            ws.call("Page.navigate", url=page.as_uri())
            time.sleep(a.wait)
            r = ws.call("Runtime.evaluate", expression=MEASURE, returnByValue=True)["result"]["value"]
            if a.shots:
                png = ws.call("Page.captureScreenshot", format="png")["data"]
                Path(a.shots, name + ".png").write_bytes(base64.b64decode(png))
            if r["issues"]:
                failed += 1
                print(f"  {name:26} " + "; ".join(r["issues"]))
        ok = len(sizes) - failed
        print(f"Page check: {ok} of {len(sizes)} sizes OK" + ("" if not failed else ", see above"))
    finally:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(0.5)
        shutil.rmtree(profile, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
