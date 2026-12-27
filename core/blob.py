#!/usr/bin/env python3
"""Content-addressed blob store — the payload half of sealed messaging.

Pointers live on the PDS (social.ein.pipe.sealed); payloads live here, named by
their hash. Any peer that holds a blob can serve it; a recipient verifies by
recomputing the hash, so no peer is trusted.

  blob.py put <file> [dir]     -> writes <sha256>.blob (+ .json sidecar)
  blob.py get <hash> <out> [dir] -> verifies hash on read
  blob.py serve <dir>          -> minimal HTTP fetch endpoint (GET /<hash>)
  blob.py verify <file>        -> hash only, no I/O beyond the file

Deliberately NOT here: encryption. Sealing is ein-wrap/1's job (user key, EIN
wrapper); this module only moves and verifies bytes.
"""
import hashlib, http.server, json, os, socketserver, sys, time

CHUNK = 1 << 20


def _h(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def put(path, store=None):
    store = store or os.path.join(os.path.dirname(os.path.abspath(path)), "blobs")
    os.makedirs(store, exist_ok=True)
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
            size += len(b)
    digest = h.hexdigest()
    final = os.path.join(store, digest + ".blob")
    if not os.path.exists(final):
        tmp = final + ".tmp"
        with open(path, "rb") as src, open(tmp, "wb") as dst:
            while True:
                b = src.read(CHUNK)
                if not b:
                    break
                dst.write(b)
        os.replace(tmp, final)
        os.chmod(final, 0o600)
    meta = {"sha256": digest, "bytes": size, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    with open(final + ".json", "w") as f:
        json.dump(meta, f, indent=1, sort_keys=True)
    return meta


def get(digest, out, store=None):
    store = store or "blobs"
    src = os.path.join(store, digest + ".blob")
    if not os.path.exists(src):
        raise FileNotFoundError("blob not present: " + digest)
    h = hashlib.sha256()
    with open(src, "rb") as f, open(out, "wb") as dst:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
            dst.write(b)
    if h.hexdigest() != digest:
        os.unlink(out)
        raise RuntimeError("hash mismatch: expected %s got %s" % (digest, h.hexdigest()))
    return {"wrote": out, "sha256": digest}


def serve(store, port=8099):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            digest = self.path.strip("/").split("/")[0]
            p = os.path.join(store, digest + ".blob")
            if not os.path.exists(p):
                self.send_response(404); self.end_headers(); return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(os.path.getsize(p)))
            self.end_headers()
            with open(p, "rb") as f:
                while True:
                    b = f.read(CHUNK)
                    if not b:
                        break
                    self.wfile.write(b)
        def log_message(self, *a):
            pass
    with socketserver.TCPServer(("127.0.0.1", port), H) as httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "put":
        print(json.dumps(put(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None), indent=1))
    elif cmd == "get":
        print(json.dumps(get(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None), indent=1))
    elif cmd == "verify":
        print(json.dumps({"sha256": _h(open(sys.argv[2], "rb").read())}, indent=1))
    elif cmd == "serve":
        serve(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 8099)
    else:
        sys.exit("usage: blob.py put|get|verify|serve ...")
