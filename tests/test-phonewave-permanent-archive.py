#!/usr/bin/env python3
"""The initramfs unpacker drops a file whose directory is not yet created."""
import runpy
import sys
from pathlib import Path

ok = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/host/phonewave-permanent.py'),
                    run_name='not-main')['cpio_order_ok']
assert ok(['bin', 'bin/sh', 'usr', 'usr/lib', 'usr/lib/berlna', 'usr/lib/berlna/phone.conf', 'TRAILER!!!'])
# Exact defect of boot_a f6413505...: renamed bin/key-held kept its early slot.
assert not ok(['bin', 'usr/lib/berlna/phone.conf', 'usr', 'usr/lib', 'usr/lib/berlna', 'TRAILER!!!'])
assert not ok(['a/b'])
print('PASS cpio entries follow their parent directories')
