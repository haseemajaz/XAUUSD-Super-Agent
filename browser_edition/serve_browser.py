"""Serve only the browser application's public assets on loopback."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import argparse
import webbrowser

ROOT = Path(__file__).resolve().parent
# Fixed public assets only: no directory listing, tests, backups, or other files.
ASSETS = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/index.html': ('index.html', 'text/html; charset=utf-8'),
    '/style.css': ('style.css', 'text/css; charset=utf-8'),
    '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
    '/research_core.js': ('research_core.js', 'text/javascript; charset=utf-8'),
    '/chart.umd.js': ('chart.umd.js', 'text/javascript; charset=utf-8'),
}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src https://xaus.com; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"

class AssetHandler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self._asset(False)

    def do_GET(self):
        self._asset(True)

    def _asset(self, body):
        # Exact Host check reduces DNS rebinding exposure; it is not authentication.
        if self.headers.get_all('Host', []) != [f'127.0.0.1:{self.server.server_port}']:
            self.send_error(403, 'Invalid Host')
            return
        path = urlsplit(self.path).path
        asset = ASSETS.get(path)
        if not asset:
            self.send_error(404)
            return
        filename, content_type = asset
        try:
            file = ROOT / filename
            if filename == 'chart.umd.js' and not file.exists():
                # v2.5.136 dedup: the single canonical Chart.js copy lives in
                # the desktop project's static/vendor/ (see VENDOR.md); the
                # release builder injects it into packaged browser editions.
                candidates = sorted(ROOT.parent.glob(
                    'xauusd_super_agent_research_*/static/vendor/chart.umd.js'))
                if candidates:
                    file = candidates[0]
                    content = file.read_bytes()
                    self._send(content, content_type, body)
                    return
            # Reject symlinks as well as paths escaping the installation directory.
            if file.is_symlink() or file.resolve().parent != ROOT:
                self.send_error(404)
                return
            content = file.read_bytes()
        except OSError:
            self.send_error(404)
            return
        self._send(content, content_type, body)

    def _send(self, content, content_type, body):
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', CSP)
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        if body:
            self.wfile.write(content)


def main():
    parser = argparse.ArgumentParser(description='Run the local browser research dashboard')
    parser.add_argument('--no-browser', action='store_true', help='Do not open a browser automatically')
    parser.add_argument('--port', type=int, default=0,
                        help='Port to bind (default 0 = ephemeral; the Playwright suites expect 8766)')
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), AssetHandler) as server:
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'Research dashboard: {url}', flush=True)
        print('Local only. Keep this window open; press Ctrl+C to stop.', flush=True)
        if not args.no_browser:
            try:
                webbrowser.open(url)
            except (webbrowser.Error, OSError):
                print('Open the address above manually in your browser.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print('\nStopped.', flush=True)

if __name__ == '__main__':
    main()
