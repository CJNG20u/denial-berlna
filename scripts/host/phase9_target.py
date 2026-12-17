"""Offline comparison of the accepted #24 capture and Software Fix 17-12 template.

Inputs are pinned regular files. Never open block nodes or print device identifiers.
A template is not a raw disk GPT or a source of per-device unique GUIDs.
"""
import argparse
import hashlib
from pathlib import Path
import re
import stat
import struct
import uuid
import zlib

CAPTURE = '8334c2efbe609dad01d3353afec6427cefb47d12ba35bdd142ee385f88dd1b15'
TEMPLATE = '3c7673f578c1f085a66df7c5bcd3a182ad12477e9e3ea5da8b4deecb319f6d2d'
REFERENCE = 'aab9b2abe3e31b021bcff1fb25419f758ac7f25bb38522d04e7e753e62258469'
SECTOR = 4096


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pinned(path, digest):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size <= 262144, 'expected small regular file')
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, 'unrecognized evidence')
    return data


def observation(capture):
    lines = capture.decode().splitlines()
    records = [line.split('] P9MAP ', 1)[1] for line in lines if '] P9MAP ' in line]
    require(len(records) == 1, 'mapping count')
    path, disk, block, disk_ro, start, size, ro, dev, *fields = records[0].split()
    match = re.fullmatch(r'/sys/devices/platform/soc@0/1d84000\.ufshc/host(\d+)/'
                         r'target\1:0:0/\1:0:0:4/block/(sd[a-f])/(?:\2)27', path)
    require(match and disk_ro == ro == '1' and int(block) == SECTOR, 'transport or RO')
    props = dict(pair.split('=', 1) for pair in fields)
    require(len(fields) == len(props) and props['DEVNAME'] == match[2]+'27'
            and props['DEVTYPE'] == 'partition' and props['PARTNAME'] == 'userdata'
            and props['PARTN'] == '27' and props['MAJOR']+':'+props['MINOR'] == dev,
            'partition identity')
    unique = uuid.UUID(props['PARTUUID'])
    require(unique.int and str(unique) == props['PARTUUID'].lower(), 'invalid PARTUUID')
    geometry = tuple(int(value)*512 for value in (disk, start, size))
    require(geometry == (253361127424, 15989735424, 237371371520), 'geometry')
    require(geometry[0]-sum(geometry[1:]) == 5*SECTOR, 'backup GPT margin')
    return unique.bytes_le


def compare_observation(baseline, other):
    # A future observation must be accepted independently before comparison.
    require(observation(baseline) == observation(other), 'different partition GUID')


def template_entries(data):
    # Fixed 17-12 SINGLE_N_LONELY layout. Header LBAs are template values.
    require(data.startswith(b'SINGLE_N_LONELY') and len(data) == 211712, 'container')
    for lun in range(6):
        name = f'gpt_main{lun}.bin'
        recipe = f'<flash partition="partition:{lun}" filename="{name}"/>'.encode()
        offset = 13312 + lun * (256 + 32768)
        require(data[:13312].count(recipe) == 1 and data[offset:offset+248].rstrip(b'\0') == name.encode()
                and struct.unpack_from('<Q', data, offset+248)[0] == 32768, 'recipe or payload')
        pos = offset+256+SECTOR
        header = bytearray(data[pos:pos+92])
        sig, rev, length, crc, reserved, current, other, first, last, _, at, count, width, table_crc = (
            struct.unpack('<8sIIIIQQQQ16sQIII', header))
        header[16:20] = bytes(4)
        require((sig, rev, length, reserved, current, other, first, last, at, width) ==
                (b'EFI PART', 65536, 92, 0, 1, 0, 6, 0, 2, 128)
                and 1 <= count <= 128 and zlib.crc32(header) == crc, 'template header')
        table = data[pos+SECTOR:pos+SECTOR+width*count]
        require(zlib.crc32(table) == table_crc, 'template entries CRC')
        previous = first-1
        for index in range(1, count+1):
            kind, guid, start, end, _, label = struct.unpack_from('<16s16sQQQ72s', table, (index-1)*width)
            if kind == bytes(16):
                continue
            require(start > previous, 'overlap')
            name = label.decode('utf-16-le').rstrip('\0')
            if name == 'userdata':
                require((lun, index, previous, start, end) == (4, 27, 3903743, 3903744, 3903743),
                        'unexpected open-ended userdata template')
            else:
                require(end >= start, 'invalid template range')
            yield lun, index, name, start, end, guid
            previous = end


def verify(capture, template, reference):
    observed = observation(capture)
    expected = {}
    for row in reference.decode('ascii').splitlines():
        label, path, size = row.split()
        disk, index = re.fullmatch(r'/dev/block/sd([a-f])([0-9]*)', path).groups()
        if index:
            # Only reference lettering is used here. The observed node may move.
            expected[ord(disk)-ord('a'), int(index)] = label, int(size)
    require(len(expected) == 77, 'reference count')
    seen = {}
    for lun, index, name, start, end, guid in template_entries(template):
        if name == 'userdata':
            require(start*SECTOR == 15989735424 and guid != observed, 'template identity assumption')
            size = 237371371520  # From accepted sysfs size, never inferred from template.
        else:
            size = (end-start+1)*SECTOR
        seen[lun, index] = name, size
    require(seen == expected and seen[4, 26][0] == 'super' and seen[4, 27][0] == 'userdata',
            'template/reference mismatch')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('capture', 'template', 'reference'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    try:
        verify(pinned(args.capture, CAPTURE), pinned(args.template, TEMPLATE),
               pinned(args.reference, REFERENCE))
    except (OSError, ValueError, KeyError, AttributeError, struct.error):
        parser.error('evidence rejected')
    print('PASS offline placement: LUN 4, entry 27, 76 fixed sizes and one open-ended userdata. No write authority.')
