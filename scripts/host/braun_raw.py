#!/usr/bin/env python3
"""Take one braun photo and keep the raw frame and its notes, for tuning.
Usage: braun_raw.py CAMERA_ID OUT_PREFIX   (writes PREFIX.jpg, .raw, .txt)"""
import os, socket, struct, sys, time
import gi
gi.require_version('Gio', '2.0')
from gi.repository import Gio, GLib

cam, prefix = sys.argv[1], sys.argv[2]
bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
ret, fds = bus.call_with_unix_fd_list_sync('org.braun', '/org/braun', 'org.braun.Camera1',
    'Connect', None, GLib.VariantType('(h)'), Gio.DBusCallFlags.NONE, -1, None, None)
s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET, fileno=fds.get(ret.unpack()[0]))
s.send(b'\x01' + cam.encode())

def handle(msg, extra):
    for fd in extra: os.close(fd)
    tag = msg[0]
    if tag == 2:  # Frame(slot, ...): release it
        s.send(b'\x06' + msg[1:5])
    elif tag == 5:
        sys.exit('failed: %s' % msg[5:].decode(errors='replace'))
    return tag

frames, deadline = 0, time.time() + 30
while frames < 60 and time.time() < deadline:
    msg, extra, _, _ = socket.recv_fds(s, 256, 8)
    if handle(msg, extra) == 2: frames += 1
outs = [open(prefix + ext, 'wb+') for ext in ('.jpg', '.raw', '.txt')]
socket.send_fds(s, [b'\x05' + struct.pack('<I', 1)], [f.fileno() for f in outs])
deadline = time.time() + 60
while time.time() < deadline:
    msg, extra, _, _ = socket.recv_fds(s, 256, 8)
    if handle(msg, extra) == 4:  # Saved
        print('saved', prefix); break
