"""serve.py PORT FOLDER: the site under /hub/, like GitHub Pages does it."""
import http.server, sys, os
class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript", ".wasm": "application/wasm"}
    def translate_path(self, path):
        path = path.split("?")[0].split("#")[0]
        return os.path.join(sys.argv[2], path[len("/hub/"):] or "index.html") if path.startswith("/hub/") else "/nonexistent"
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
