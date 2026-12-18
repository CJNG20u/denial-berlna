#!/usr/bin/env python3
"""Host-only authenticated sparse-store stream server for the RAM installer.

Serves only the pinned 45-byte-per-frame table at /table and the matching
dense frame stream at /stream. It never opens a device or writes storage.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import socket
import stat
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
import standalone_index as idx
from standalone_stream import CHUNK, SIZE, PIN, HEADER, ZERO, check

TABLE_PIN = idx.TABLE_PIN
WIRE_PIN = idx.WIRE_PIN
WIRE_BYTES = 2284248106


class Store:
    def __init__(self, path: Path):
        info = path.lstat()
        check(stat.S_ISREG(info.st_mode) and not path.is_symlink())
        self.fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        st = os.fstat(self.fd)
        check(stat.S_ISREG(st.st_mode) and st.st_size == SIZE)
        self.table, self.wire_bytes, self.wire_hex = idx.index(self.fd, SIZE)
        check(hashlib.sha256(self.table).hexdigest() == TABLE_PIN)
        check(self.wire_bytes == WIRE_BYTES and self.wire_hex == WIRE_PIN)
        self.path = path

    def close(self):
        os.close(self.fd)

    def frames(self):
        """Yield (header, payload or b'') authenticated against the pinned table."""
        cursor = 0
        sent = 0
        for frame in range(0, len(self.table), HEADER.size):
            header = self.table[frame:frame + HEADER.size]
            offset, length, kind, digest = HEADER.unpack(header)
            check(offset == cursor < SIZE and length == min(CHUNK, SIZE - cursor))
            check(kind in (0, 1))
            if kind:
                data = os.pread(self.fd, length, offset)
                check(len(data) == length and hashlib.sha256(data).digest() == digest)
            else:
                data = b''
            yield header, data
            cursor += length
            sent += len(header) + len(data)
        check(cursor == SIZE and sent == WIRE_BYTES)


def server(store_dir: Path, bind: str, port: int, check_only: bool,
           freebind: bool = False, ready=None, store=None,
           allowed_client=None, single_shot=False, error=None,
           status=None, interface=None):
    if store is None:
        store_file, = store_dir.glob('userdata.ext4')
        check(not store_dir.is_symlink())
        store = Store(store_file)
    print(f'PASS authenticated table and wire pins, bytes={store.wire_bytes}', flush=True)
    if check_only:
        store.close()
        return
    table = store.table
    lock = threading.Lock()
    served = {'/table': False, '/stream': False}
    if status is None:
        status = {}

    def report_error(message):
        if error is not None:
            error(ValueError(message))

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.0'

        def log_message(self, fmt, *args):
            sys.stderr.write('serve: ' + fmt % args + '\n')

        def send_error(self, code, message=None, explain=None):
            self._error_reported = True
            path = getattr(self, 'path', None)
            requestline = getattr(self, 'requestline', None)
            report_error(f'HTTP error {code} path={path!r} line={requestline!r}: '
                         f'{message or ""}')
            super().send_error(code, message, explain)

        def parse_request(self):
            self._error_reported = False
            result = super().parse_request()
            if not result and not getattr(self, '_error_reported', False):
                report_error(
                    'HTTP malformed/empty request line: '
                    f'{getattr(self, "raw_requestline", b"")!r}')
            return result

        def handle_one_request(self):
            try:
                return super().handle_one_request()
            except BaseException as exc:
                report_error(f'HTTP handler failed: {exc}')
                raise

        def reject(self, message, code=403):
            self.send_error(code, message)
            self.close_connection = True

        def do_GET(self):
            self._serve()

        def _serve(self):
            client = self.client_address[0] if self.client_address else ''
            if allowed_client is not None and client != allowed_client:
                self.reject(f'unexpected stream client {client}')
                return
            requestline = getattr(self, 'requestline', '')
            match = re.fullmatch(r'GET /(table|stream) HTTP/1\.[01]', requestline)
            if (match is None or requestline.split(' ')[1] != self.path or
                    self.path not in ('/table', '/stream')):
                self.send_error(400, 'unexpected request target')
                return
            with lock:
                if (single_shot and self.path == '/stream' and
                        not status.get('table_complete')):
                    self.reject('stream requested before table completion', 409)
                    return
                if single_shot and served[self.path]:
                    self.reject(f'duplicate stream request {self.path}', 409)
                    return
                served[self.path] = True
            if self.path == '/table':
                try:
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Length', str(len(table)))
                    self.end_headers()
                    self.wfile.write(table)
                    self.wfile.flush()
                    status['table_complete'] = True
                except (BrokenPipeError, ConnectionResetError) as exc:
                    report_error(f'table transfer interrupted: {exc}')
                    return
                except BaseException as exc:
                    report_error(f'table transfer failed: {exc}')
                    raise
                return
            sent = 0
            next_report = 0
            try:
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.end_headers()
                for header, data in store.frames():
                    self.wfile.write(header)
                    if data:
                        self.wfile.write(data)
                    sent += len(header) + len(data)
                    if sent >= next_report:
                        sys.stderr.write(f'serve: bytes={sent} wire_bytes={WIRE_BYTES}\n')
                        sys.stderr.flush()
                        next_report = sent + (64 << 20)
                self.wfile.flush()
                status['stream_complete'] = True
                sys.stderr.write(f'serve: complete bytes={sent} wire_bytes={WIRE_BYTES}\n')
            except (BrokenPipeError, ConnectionResetError) as exc:
                report_error(f'stream transfer interrupted after {sent} bytes: {exc}')
                sys.stderr.write(f'serve: client closed bytes={sent}\n')
            except BaseException as exc:
                report_error(f'stream transfer failed: {exc}')
                raise

    class Server(ThreadingHTTPServer):
        allow_reuse_address = True

        def server_bind(self):
            if freebind:
                self.socket.setsockopt(
                    socket.SOL_IP, getattr(socket, 'IP_FREEBIND', 15), 1)
            if interface is not None:
                self.socket.setsockopt(
                    socket.SOL_SOCKET, getattr(socket, 'SO_BINDTODEVICE', 25),
                    interface.encode() + b'\0')
            super().server_bind()

    httpd = Server((bind, port), Handler)
    print(f'SERVING table_bytes={len(table)} wire_bytes={WIRE_BYTES} bind={bind}:{port}', flush=True)
    if ready is not None:
        ready.set()
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
        store.close()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('store_dir', type=Path)
    ap.add_argument('--check-only', action='store_true')
    ap.add_argument('--phonewave', action='store_true')
    ap.add_argument('--freebind', action='store_true')
    args = ap.parse_args()
    if args.phonewave:
        TABLE_PIN = '2d04dc799facc81d304d9624321768c2991b78384746c3baeb9b0280bfd64064'
        WIRE_PIN = '51fba3485c6e64f8e81b0fa1c0a521b9fb99e64d2a4a8b411892d10669100efe'
        WIRE_BYTES = 4838579242
    try:
        server(args.store_dir, '172.16.42.2', 8080, args.check_only,
               freebind=args.freebind,
               allowed_client='172.16.42.1' if args.phonewave else None,
               single_shot=args.phonewave)
    except (ValueError, OSError) as exc:
        sys.exit(f'STOP installer stream refused: {exc}')
