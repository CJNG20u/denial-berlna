"""Derive a compact frame index from extents for comparison to the dense rehearsal."""
import errno
import hashlib
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from standalone_stream import CHUNK, SIZE, HEADER, ZERO, PIN, check

TABLE_PIN = '0bd5f437474beb06fc528b700212a04d499e7722609e24e8a1825cdc0181bd1b'
WIRE_PIN = 'd125768701aab24a8786bc22b14cc64d96e02b1d20afd2f590eb3c9d0a017590'


def index(fd, size):
    check(size > 0 and size % 4096 == 0 and os.fstat(fd).st_size == size)
    digest = hashlib.sha256(ZERO).digest()
    wire = hashlib.sha256()
    table = bytearray()
    count = 0
    for pos in range(0, size, CHUNK):
        length = min(CHUNK, size-pos)
        try:
            start = os.lseek(fd, pos, os.SEEK_DATA)
        except OSError as exc:
            if exc.errno != errno.ENXIO:
                raise
            start = size
        check(pos <= start <= size)
        payload = b''
        if start < pos+length:
            data = os.pread(fd, length, pos)
            check(len(data) == length)
            if data != ZERO[:length]:
                payload = data
        if payload or length != CHUNK:
            value = hashlib.sha256(payload or ZERO[:length]).digest()
        else:
            value = digest
        header = HEADER.pack(pos, length, int(bool(payload)), value)
        table.extend(header)
        wire.update(header)
        wire.update(payload)
        count += len(header)+len(payload)
    return bytes(table), count, wire.hexdigest()


def _checked_frame(table, position, header, payload):
    # The table must have been authenticated against its independent pin.
    check(position >= 0 and position % CHUNK == 0)
    start = (position // CHUNK)*HEADER.size
    check(len(header) == HEADER.size and header == table[start:start+HEADER.size])
    offset,length,kind,digest = HEADER.unpack(header)
    check(offset == position and 0 < length <= CHUNK and length % 4096 == 0)
    check(kind in (0,1) and len(payload) == kind*length)
    data = payload if kind else ZERO[:length]
    check(hashlib.sha256(data).digest() == digest)
    return data


class Receiver:
    """Offline decoder. A bad frame or premature finish invalidates this session."""
    def __init__(self, table, size, table_pin, image_pin):
        self.table = bytes(table)
        check(hashlib.sha256(self.table).hexdigest() == table_pin)
        check(size > 0 and size % 4096 == 0)
        check(len(self.table) == ((size+CHUNK-1)//CHUNK)*HEADER.size)
        self.size, self.pin = size, image_pin
        self.image = hashlib.sha256()
        self.cursor = 0

    def consume(self, header, payload):
        position, self.cursor = self.cursor, -1
        check(0 <= position < self.size)
        data = _checked_frame(self.table, position, bytes(header), bytes(payload))
        check(len(data) == min(CHUNK, self.size-position))
        self.image.update(data)
        self.cursor = position+len(data)
        return data

    def finish(self):
        position, self.cursor = self.cursor, -1
        check(position == self.size and self.image.hexdigest() == self.pin)


if __name__ == '__main__':
    out = Path(__file__).resolve().parents[3]/'denial-berlna-out'
    store, = out.glob('standalone-store.*/userdata.ext4')
    check(not store.parent.is_symlink() and stat.S_ISREG(store.lstat().st_mode))
    with os.fdopen(os.open(store,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as source:
        before = os.fstat(source.fileno())
        check(stat.S_ISREG(before.st_mode))
        table,count,wire = index(source.fileno(), SIZE)
        check(before.st_ctime_ns == os.fstat(source.fileno()).st_ctime_ns)
    check(count == 2284248106 and wire == WIRE_PIN)
    Receiver(table,SIZE,TABLE_PIN,PIN)
    print('Index bytes and SHA256',len(table),hashlib.sha256(table).hexdigest())
    print('Encoded bytes and stream SHA256',count,wire)
