#!/usr/bin/env python3
"""panel.py - Control panel for the explainer-video skill.

    python panel.py            serve the panel and open it in the browser
    python panel.py --port 9000 --no-open

The panel (assets/panel.html) edits HOME_DIR/config.json: format, voice, music
(style and volume) and the neutral design (colours, card shape). The engine reads
that file as its defaults; a video's own code always wins. Opened as a plain file,
the panel still works and offers the config as a download instead of saving it.
"""
import argparse
import json
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME_DIR = os.environ.get("EXPLAINER_VIDEO_HOME") or os.path.join(
    os.path.expanduser("~"), ".cache", "explainer-video")
CONFIG = os.path.join(HOME_DIR, "config.json")
PANEL = os.path.join(SKILL_DIR, "assets", "panel.html")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/panel.html"):
            self._send(200, open(PANEL, encoding="utf-8").read(), "text/html; charset=utf-8")
        elif self.path == "/config":
            try:
                cfg = json.load(open(CONFIG, encoding="utf-8"))
            except (OSError, ValueError):
                cfg = {}
            self._send(200, json.dumps(cfg), "application/json")
        else:
            self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path != "/config":
            return self._send(404, "not found", "text/plain")
        try:
            cfg = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if not isinstance(cfg, dict):
                raise ValueError
        except ValueError:
            return self._send(400, '{"error":"bad json"}', "application/json")
        try:
            old = json.load(open(CONFIG, encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        old.update(cfg)  # keep keys the panel does not manage (brand, segments...)
        os.makedirs(HOME_DIR, exist_ok=True)
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False, indent=2)
        self._send(200, '{"ok":true}', "application/json")


def main():
    ap = argparse.ArgumentParser(description="Panel de control de la skill explainer_video")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Panel de control: {url}  (config: {CONFIG})  Ctrl+C para salir")
    if not args.no_open:
        webbrowser.open(url)
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
