"""Host-only inventory of preserved rollback and exact-stock boot evidence."""
import hashlib
from pathlib import Path
import re
import stat
import sys

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here), str(here.parent/'firmware')]
from phase9_target import pinned, require, REFERENCE
from check_backup import check_backup
import avb_verify as avb

MANIFEST = 'e45283154252b8f78c3aaeb04b82f76ab10114168d81b9161056993051ab4f64'


def audit(backup, candidates):
    pinned(backup/'SHA256SUMS.images', MANIFEST)
    reference = pinned(backup/'partitions.txt', REFERENCE)
    check_backup(backup)
    images = backup/'images'
    metadata = []
    for name in ('vbmeta_a', 'vbmeta_system_a'):
        blob = (images/(name+'.img')).read_bytes()
        v = avb.parse_vbmeta(blob)
        require(avb.check_signature(v)[:2] == (True, True), 'AVB signature')
        metadata.append(blob[:v['size']])
    props = (backup/'getprop.txt').read_text()
    digest = hashlib.sha256(b''.join(metadata)).hexdigest()
    require(f'[ro.boot.vbmeta.digest]: [{digest}]' in props, 'AVB digest')
    print('PASS 38 partition images, live FDT, signed active metadata and recorded digest')
    boot, = [d for d in avb.descriptors(avb.parse_vbmeta(metadata[0])['desc'])
             if d[:2] == ('hash', 'boot')]
    _, _, extent, salt, expected = boot
    require(0 < extent <= 100663296, 'boot extent')
    original = images/'boot_a.img'
    require(avb.salted_digest(original, salt, extent) != expected, 'patched baseline changed')
    print('Verified installed boot backup differs from signed stock boot descriptor')
    seen = set()
    matches = 0
    for candidate in candidates:
        info = candidate.lstat()
        key = info.st_dev, info.st_ino
        if key in seen or not stat.S_ISREG(info.st_mode) or not extent <= info.st_size <= 100663296:
            continue
        with candidate.open('rb') as f:
            if f.read(8) != b'ANDROID!':
                continue
        seen.add(key)
        if avb.salted_digest(candidate, salt, extent) == expected:
            matches += 1
            print("Matching signed boot payload, entire file SHA256", hashlib.sha256(candidate.read_bytes()).hexdigest())
    print(f'{matches} matching stock payloads in {len(seen)} eligible Android images')
    missing = [n for n, node, _ in (r.split() for r in reference.decode().splitlines())
               if re.fullmatch('/dev/block/sd[a-f][0-9]+', node) and n != 'userdata'
               and not (images/(n+'.img')).is_file()]
    print('Outside the verified archive:', ' '.join(missing))
    return 2 if missing or not matches else 0


if __name__ == '__main__':
    sys.exit(audit(Path(sys.argv[1]), map(Path, sys.argv[2:])))
