#!/usr/bin/env python3
"""serve.py DIR ADDRESS PORT [--cut-after BYTES] [--corrupt-at OFFSET]

Serves exactly DIR/rootfs.manifest and the image it names, read-only, with
HTTP Range support so fetch-rootfs can resume. Nothing else is reachable.
Bind it to the USB link's host address only. --cut-after and --corrupt-at
inject faults for the emulation tests (first image request only / every
request) and are never for real use.
"""
import http.server
import os
import sys
from pathlib import Path

d = Path(sys.argv[1])
cut = int(sys.argv[sys.argv.index("--cut-after") + 1]) if "--cut-after" in sys.argv else None
corrupt = int(sys.argv[sys.argv.index("--corrupt-at") + 1]) if "--corrupt-at" in sys.argv else None
manifest = dict(l.split("=", 1) for l in (d / "rootfs.manifest").read_text().split())
allowed = {"/rootfs.manifest": d / "rootfs.manifest", "/" + manifest["image"]: d / manifest["image"]}
state = {"image_requests": 0}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        sys.stderr.write("serve: " + fmt % a + "\n")

    def do_GET(self):
        path = allowed.get(self.path)
        if path is None:
            return self.send_error(404)
        size = path.stat().st_size
        start = 0
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes=") and rng[6:].split("-")[0].isdigit():
            start = int(rng[6:].split("-")[0])
        if start >= size and size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            return self.end_headers()
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(size - start))
        if start:
            self.send_header("Content-Range", f"bytes {start}-{size - 1}/{size}")
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        is_image = path.name == manifest["image"]
        first = is_image and state["image_requests"] == 0
        if is_image:
            state["image_requests"] += 1
        sent = 0
        with open(path, "rb") as f:
            f.seek(start)
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                pos = start + sent
                if is_image and corrupt is not None and pos <= corrupt < pos + len(chunk):
                    i = corrupt - pos
                    chunk = chunk[:i] + bytes([chunk[i] ^ 0xFF]) + chunk[i + 1:]
                if first and cut is not None and sent + len(chunk) > cut:
                    self.wfile.write(chunk[: cut - sent])
                    self.wfile.flush()
                    self.connection.shutdown(2)
                    return
                self.wfile.write(chunk)
                sent += len(chunk)


http.server.ThreadingHTTPServer((sys.argv[2], int(sys.argv[3])), H).serve_forever()
