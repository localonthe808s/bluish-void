"""KALSHI POPUP LAB SERVER (2026-12-18): serves the repo like `python3 -m http.server`, plus /_kxproxy/<path>, which relays
GETs to the cron worker (it only answers https://bluishvoid.com, so a localhost page can't read /sensors, /obs, ... itself).
Run:  python3 _labs/kx_lab_server.py   then open http://127.0.0.1:8794/_labs/kalshi_lab.html"""
import http.server, os, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKER = 'https://bluish-void-kalshi-cron.junkyjunkjunkjunkjunk.workers.dev/'
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=ROOT, **k)
    def do_GET(self):
        cdn = self.path.startswith('/_kxcdn/')   # (2026-12-22: the CDN, e.g. yesterday's trail, refuses a localhost page too)
        if not (self.path.startswith('/_kxproxy/') or cdn): return super().do_GET()
        try:
            up = ('https://cdn.bluishvoid.com/' + self.path[len('/_kxcdn/'):]) if cdn else (WORKER + self.path[len('/_kxproxy/'):])
            r = urllib.request.urlopen(urllib.request.Request(up, headers={'User-Agent': 'BluishVoid/1.0 (https://bluishvoid.com)'}), timeout=30)
            body, ct, code = r.read(), r.headers.get('content-type', 'application/json'), r.status
        except urllib.error.HTTPError as e: body, ct, code = e.read(), 'application/json', e.code
        except Exception as e: body, ct, code = str(e).encode(), 'text/plain', 502
        self.send_response(code); self.send_header('content-type', ct); self.send_header('cache-control', 'no-store'); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(('127.0.0.1', 8794), H).serve_forever()
