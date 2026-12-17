"""Private host-only fixtures derived in memory. No identifiers in output."""
from pathlib import Path
import re
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/host'))
import phase9_target as target

log, gpt, inventory = map(Path, sys.argv[1:])
capture = target.pinned(log, target.CAPTURE)
template = target.pinned(gpt, target.TEMPLATE)
reference = target.pinned(inventory, target.REFERENCE)
target.verify(capture, template, reference)


def refuse(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('unexpected acceptance')


mapping, = [line for line in capture.splitlines() if b'] P9MAP ' in line]
node = re.search(rb'/block/(sd[a-f])/', mapping)[1]
moved = mapping.replace(node, b'sda' if node != b'sda' else b'sdb')
target.compare_observation(capture, moved)
other = str(uuid.uuid4()).encode()
changed = re.sub(rb'PARTUUID=[^ ]+', b'PARTUUID='+other, mapping)
require_different = target.observation(changed) != target.observation(capture)
assert require_different
refuse(target.compare_observation, capture, changed)
refuse(target.compare_observation, capture, mapping+b'\n'+mapping)
for old, new in ((b':0:0:4/', b':0:0:3/'), (b'1d84000', b'1d85000'),
                 (b'PARTN=27', b'PARTN=26'), (b'userdata', b'persist'),
                 (b'31229952', b'31229960'), (b'463615960', b'463615952'),
                 (b'4096 1', b'4096 0'), (b'494845952', b'494845960')):
    assert old in mapping
    refuse(target.compare_observation, capture, mapping.replace(old, new))
for offset in (template.index(b'partition:4'), 149760+16, 149760+4096+26*128+32):
    damaged = bytearray(template)
    damaged[offset] ^= 1
    refuse(target.verify, capture, bytes(damaged), reference)
refuse(target.verify, capture, template, reference.replace(b'237371371520', b'237371367424'))
refuse(target.pinned, log, target.TEMPLATE)
print('PASS remapped node, wrong GUID, duplicate, transport, geometry, RO, recipe, CRC and evidence refusals')
