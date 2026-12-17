"""In-memory corruption and coverage cases. No phone or disk fixture."""
import hashlib
import io
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/host'))
from standalone_stream import CHUNK, HEADER, ZERO, frames, verify

assert __debug__
raw = b'a'*CHUNK + ZERO + b'z'*4096
pin = hashlib.sha256(raw).hexdigest()
records = list(frames(io.BytesIO(raw), len(raw)))
assert [len(p) for h,p in records] == [CHUNK,0,4096]
assert verify(records,len(raw),pin)[0] == CHUNK+4096+3*HEADER.size


def reject(items, size=len(raw), expected=pin):
    try:
        verify(items,size,expected)
    except ValueError:
        return
    raise AssertionError('invalid stream accepted')


a,b,c = records
for items in ([a,c], [b,a,c], [a,a,b,c], [a,b], records+[c],
              [(a[0][1:],a[1]),b,c], [a,(b[0],b'x'),c],
              [a,b,(c[0],b'y'*4096)], [a,b,(c[0],b'')]):
    reject(items)
for i,value in enumerate((2**64-1,4095,2,bytes(32))):
    fields = list(HEADER.unpack(c[0]))
    fields[i] = value
    reject([a,b,(HEADER.pack(*fields),c[1])])
reject(records,len(raw)-1)
reject(records,expected='0'*64)
for bad in (raw[:-1],raw+b'x'):
    reject(frames(io.BytesIO(bad),len(raw)))
# Recomputed frame digest cannot replace the independently pinned image digest.
reject(frames(io.BytesIO(raw[:-1]+b'!'),len(raw)))
print('PASS offset, length, zero, digest, truncation, duplicate and final-block checks')

import tempfile
from standalone_index import index, Receiver

with tempfile.TemporaryFile() as source:
    source.write(raw[:CHUNK])
    source.seek(2*CHUNK)
    source.write(raw[-4096:])
    source.flush()
    table,count,wire = index(source.fileno(),len(raw))
assert (count,wire) == verify(records,len(raw),pin)
key = hashlib.sha256(table).hexdigest()


def refused(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('decoder did not stop')


refused(Receiver,table[:-1]+bytes([table[-1]^1]),len(raw),key,pin)
receiver = Receiver(table,len(raw),key,pin)
assert b''.join(receiver.consume(*item) for item in records) == raw
receiver.finish()
refused(receiver.finish)
for item in [b, (a[0],ZERO), (a[0],b''), (a[0][:-1],a[1])]:
    receiver = Receiver(table,len(raw),key,pin)
    refused(receiver.consume,*item)
    refused(receiver.consume,*a)
receiver = Receiver(table,len(raw),key,pin)
receiver.consume(*a)
refused(receiver.finish)
refused(receiver.consume,*b)
print('PASS sparse index, pre-delivery authentication and terminal failure')
