"""Host-only store stream rehearsal. No output device, network or write API."""
import hashlib
import os
from pathlib import Path
import stat
import struct

SIZE = 237371371520
PIN = '30e04899ccd7fc32583eefebb3a8604a0e6472f9e9d322efe022b852721419d6'
CHUNK = 4 << 20
ZERO = bytes(CHUNK)
HEADER = struct.Struct('>QIB32s')  # relative offset, logical length, kind, logical SHA256


def check(ok):
    if not ok:
        raise ValueError('invalid store stream')


def frames(source, size):
    for offset in range(0, size, CHUNK):
        length = min(CHUNK, size-offset)
        data = source.read(length)
        check(len(data) == length)
        kind = int(data != ZERO[:length])
        yield HEADER.pack(offset, length, kind, hashlib.sha256(data).digest()), data if kind else b''
    check(not source.read(1))


def verify(records, size, pin):
    """Reconstruct all bytes, including explicit zero runs. Never skip a hole."""
    check(size > 0 and size % 4096 == 0)
    cursor = transmitted = 0
    image = hashlib.sha256()
    wire = hashlib.sha256()
    for header, payload in records:
        check(len(header) == HEADER.size)
        offset, length, kind, digest = HEADER.unpack(header)
        check(offset == cursor < size and length == min(CHUNK, size-cursor))
        check(kind in (0, 1) and len(payload) == kind*length)
        data = payload if kind else ZERO[:length]
        check(not kind or data != ZERO[:length])
        check(hashlib.sha256(data).digest() == digest)
        image.update(data)
        wire.update(header)
        wire.update(payload)
        cursor += length
        transmitted += len(header) + len(payload)
    check(cursor == size and image.hexdigest() == pin)
    return transmitted, wire.hexdigest()


if __name__ == '__main__':
    out = Path(__file__).resolve().parents[3]/'denial-berlna-out'
    store, = out.glob('standalone-store.*/userdata.ext4')
    check(not store.parent.is_symlink() and stat.S_ISREG(store.lstat().st_mode))
    with os.fdopen(os.open(store, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as source:
        before = os.fstat(source.fileno())
        check(stat.S_ISREG(before.st_mode) and before.st_size == SIZE)
        result = verify(frames(source, SIZE), SIZE, PIN)
        after = os.fstat(source.fileno())
        check(before.st_ctime_ns == after.st_ctime_ns and before.st_size == after.st_size)
    print('PASS logical SHA256, encoded bytes and stream SHA256', *result)
