"""A stand-in for the database on this computer, with the same rules. python3 fake_place.py PORT [FILE]   (touch /tmp/noplace: it doesn't answer)"""
import http.server, json, os, re, sys, threading, time
KEY, PHONE = re.compile(r"[A-Za-z0-9_-]{22}"), re.compile(r"[A-Za-z0-9_-]{12}"); DB, LOCK = {}, threading.Lock(); FILE = sys.argv[2] if len(sys.argv) > 2 else ""
if FILE and os.path.exists(FILE): DB.update(json.load(open(FILE)))
def get(db, path):
    for p in path:
        if not isinstance(db, dict) or p not in db: return None
        db = db[p]
    return db
def put(db, path, value):
    for p in path[:-1]: db = db.setdefault(p, {})
    if value is None: db.pop(path[-1], None)
    else: db[path[-1]] = value
def stamp(v): return int(time.time() * 1000) if v == {".sv": "timestamp"} else {k: stamp(x) for k, x in v.items()} if isinstance(v, dict) else v
def words(x, most): return isinstance(x, str) and 30 < len(x) <= most
def allowed(changes):
    new = json.loads(json.dumps(DB)); stamps = {"/".join(p): v for p, v in changes}
    for p, v in changes: put(new, p, stamp(v))
    for p, v in changes:
        if len(p) < 2 or not KEY.fullmatch(p[1]): return None
        g = p[1]; o, n = get(DB, ["p", g]), get(new, ["p", g]); used = bool(n) and n.get("n", 0) > (o or {}).get("n", 0)
        if p[0] == "p" and len(p) == 2:
            if v is None or set(v) != {"k", "n"} or not KEY.fullmatch(str(v["k"])) or not 1 <= v["n"] < 1e9 or o and (o["k"] != v["k"] or v["n"] <= o["n"]): return None
        elif p[0] == "a" and len(p) == 2:
            if not used or v is not None and (set(v) != {"v", "t", "d"} or v["v"] != n["n"] or v["t"] != {".sv": "timestamp"} or not words(v["d"], 60000)): return None
        elif p[0] in "mr" and len(p) == 2:
            if v is not None or not used: return None
        elif p[0] in "mr" and len(p) == 3:
            if not PHONE.fullmatch(p[2]) or v is not None and (not get(DB, ["a", g]) or set(v) != {"t", "d"} or v["t"] != {".sv": "timestamp"} or not words(v["d"], 1500 if p[0] == "m" else 145000)): return None
        else: return None
    return new
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def reply(self, code, value=None):
        data = b"" if code == 204 else json.dumps(value).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(data))); self.send_header("Content-Type", "application/json"); self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers(); self.wfile.write(data)
    def do(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if os.path.exists("/tmp/noplace"): self.close_connection = True; self.connection.close(); return
        path = [p for p in self.path.split("?")[0].removesuffix(".json").split("/") if p]; m = self.command
        with LOCK:
            if m == "GET":
                ok = len(path) >= 2 and path[0] in "amr" and KEY.fullmatch(path[1]); return self.reply(200, get(DB, path)) if ok else self.reply(401, {"error": "Permission denied"})
            value = json.loads(body) if body else None
            changes = [(path + [p for p in k.split("/") if p], v) for k, v in value.items()] if m == "PATCH" else [(path, None if m == "DELETE" else value)]
            try: new = allowed(changes)
            except Exception: new = None
            if new is None: return self.reply(401, {"error": "Permission denied"})
            DB.clear(); DB.update(new)
            if FILE: json.dump(DB, open(FILE, "w"))
        self.reply(204) if "print=silent" in self.path else self.reply(200, value)
    def do_OPTIONS(self):
        self.send_response(200)
        for k, v in (("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Methods", "GET, PUT, POST, DELETE, PATCH"), ("Access-Control-Max-Age", "3600"), ("Content-Length", "0")): self.send_header(k, v)
        self.end_headers()
    do_GET = do_PUT = do_PATCH = do_DELETE = do
if __name__ == "__main__": http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
