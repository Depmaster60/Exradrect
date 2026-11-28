"""Read-only loopback test origin; never exposes manager APIs or files."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from pathlib import Path


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        routes = {'/': ('diagnostic.html', 'text/html; charset=utf-8'),
                  '/worker.js': ('worker.js', 'text/javascript'),
                  '/sw.js': ('sw.js', 'text/javascript')}
        path = self.path.split('?')[0]
        if path not in routes:
            self.send_error(404); return
        name, mime = routes[path]
        data = (Path(__file__).parent/'web'/name).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; frame-src 'self'")
        self.send_header('Content-Length', str(len(data)))
        self.end_headers(); self.wfile.write(data)


def serve(port=18743):
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
