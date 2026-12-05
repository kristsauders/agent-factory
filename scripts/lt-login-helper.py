#!/usr/bin/env python3
"""Permanent LoopTroop sign-in address.

Caddy serves https://192.168.202.132:8443/login behind basic auth (the OpenCode user/password) and proxies it here.
Each GET mints a fresh single-use LoopTroop sign-in link with scripts/lt-link and redirects the browser to it, so a
bookmark keeps working across LoopTroop restarts (which rotate its session key) and its 12-hour cookie expiry.

Listens on 127.0.0.1 only; LoopTroop's own key never leaves this machine.
"""
import http.server, os, re, subprocess, sys

PORT = 8099
LT_LINK = os.path.expanduser("~/factory/scripts/lt-link")
PUBLIC = "https://192.168.202.132:8443/"  # this machine's LAN address; change with configs/Caddyfile when reusing
URL_RE = re.compile(re.escape(PUBLIC) + r"#bootstrap=[A-Za-z0-9_-]+")


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] not in ("/login", "/login/"):
            self.send_error(404)
            return
        try:
            out = subprocess.run([LT_LINK], capture_output=True, text=True, timeout=60).stdout
        except subprocess.TimeoutExpired:
            out = ""
        m = URL_RE.search(out)
        if not m:
            self.send_response(503)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"LoopTroop is not ready yet (it may be restarting). Reload this page in a minute.\n")
            return
        self.send_response(302)
        self.send_header("Location", m.group(0))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()

    def log_message(self, fmt, *args):  # never log the link
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
