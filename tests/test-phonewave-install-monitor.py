"""Host-only duplex monitor fixtures, no serial devices."""
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/host'))
from phonewave_install_monitor import Capture, supervise

import phase9_target as t

out = Path(__file__).resolve().parents[2]/'denial-berlna-out'
raw = t.pinned(out/'milestone-boot27/acm.log', '698c4e9e009772cf31a1c0fe41e4b91f6a3d9d528b0aaaeb411e99145cd8ae54')
boot = []
for msg in re.findall(rb'K\[ *[0-9.]+\] <[0-7]> ([^\r\n]+)', raw):
    if msg.startswith(b'ufshcd-qcom 1d84000.ufshc: ufshcd_') and b'failed' in msg.lower():
        level = 3
    elif msg.startswith(b'phone-init: started'):
        level, msg = 12, b'BERLNA-DIAG: INSTALL INIT'
    else:
        continue
    boot.append(f'K {level},{len(boot)},20000,-;'.encode() + msg + b'\r\n')
assert len(boot) == 36 and b'INSTALL INIT' not in boot[-1]
start = boot[0]
first = b'LEASE 0000000000000001 sample 28000 26000 29000 29500 37000 25000 29800 29000\n'
final = first.replace(b'1 sample', b'2 finish')
end = b'P10 INSTALL COMPLETE readback=verified\n'
for rows in ([first], boot[:-1]+[first], [boot[0].replace(b'failed', b'skipped')],
             boot+[final], boot+[first, first], boot+[first, end],
             boot+[first.replace(b'25000', b'40000')], [start, b'K 6,2,21000,-;gap\n'],
             [start, b'K 3,1,21000,-;UFS failure\n'], boot+[first, final, first],
             boot+[first, final, end, end]):
    state = Capture()
    try:
        for line in rows:
            state.accept(line)
    except ValueError:
        continue
    raise AssertionError('accepted invalid supervision')
with tempfile.TemporaryFile() as log:
    a, b = socket.socketpair()
    with a, b, ThreadPoolExecutor(1) as pool:
        b.settimeout(3)
        worker = pool.submit(supervise, a.fileno(), log.fileno())
        data = b''.join(boot) + b'K 6,36,21000,-;ready\n SUBSYSTEM=scsi\n' + first
        b.sendall(data[:17])
        b.sendall(data[17:])
        assert b.recv(128) == b'ACK 0000000000000001\n'
        assert os.pread(log.fileno(), len(data), 0) == data
        b.sendall(final)
        assert b.recv(128) == b'ACK 0000000000000002\n'
        b.sendall(end)
        worker.result(timeout=4)
        assert os.pread(log.fileno(), len(data + final + end), 0) == data + final + end
print('PASS private monitor capture, acknowledgements, sequence, faults and thermal stops')
