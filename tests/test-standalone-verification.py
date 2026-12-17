"""Reject broken recovery captures without touching phone or backup contents."""
import hashlib
import os
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

host = Path(__file__).resolve().parents[1]/'scripts/host'
api = runpy.run_path(str(host/'verify-standalone-backup.py'))
verify = api['inventory']
r1 = api['r1']
node = '/dev/block/sda1'
body = b'fixture'
digest = hashlib.sha256(body).hexdigest()
os.umask(0o077)


def reject(directory):
    try:
        verify(directory, None)
    except (ValueError, OSError):
        return
    raise AssertionError('invalid capture accepted')


with tempfile.TemporaryDirectory() as tmp, patch.object(r1,'NAMES',['hw']), \
        patch.object(r1,'plan',return_value=[('hw',node,len(body))]):
    directory = Path(tmp)
    image = directory/'hw.img'
    check = directory/'hw.check'
    manifest = directory/'SHA256SUMS'
    image.write_bytes(body)
    check.write_text(f'{digest}  {node}\n')
    manifest.write_text(f'{digest}  hw.img\n')
    verify(directory,None)
    for path in (image,check,manifest):
        data = path.read_bytes()
        path.write_bytes(b'x'+data[1:])
        reject(directory)
        path.write_bytes(data)
        path.chmod(0o644)
        reject(directory)
        path.chmod(0o600)
    extra = directory/'INCOMPLETE'
    extra.touch()
    reject(directory)
    extra.unlink()
    image.unlink()
    image.symlink_to(check)
    reject(directory)
print('PASS altered images, checksum records, unsafe permissions, incomplete and symlink captures rejected')
