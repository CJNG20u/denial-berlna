"""Host-only duplex monitor fixtures, no serial devices."""
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/host'))
from phonewave_install_monitor import Capture, supervise

start = b'K 12,0,20000,-;BERLNA-DIAG: INSTALL INIT\n'
first = b'LEASE 0000000000000001 sample 28000 26000 29000 29500 37000 25000 29800 29000\n'
final = first.replace(b'1 sample', b'2 finish')
end = b'P10 INSTALL COMPLETE readback=verified\n'
for rows in ([first], [start, final], [start, first, first], [start, first, end],
             [start, first.replace(b'25000', b'40000')], [start, b'K 6,2,21000,-;gap\n'],
             [start, b'K 3,1,21000,-;UFS failure\n'], [start, first, final, first],
             [start, first, final, end, end]):
    state = Capture()
    try:
        for line in rows:
            state.accept(line)
    except ValueError:
        continue
    raise AssertionError('accepted invalid supervision')
with tempfile.TemporaryFile() as log:
    a, b = socket.socketpair()
    with a, b:
        b.settimeout(3)
        thread = threading.Thread(target=supervise, args=(a.fileno(), log.fileno()))
        thread.start()
        data = start + b'K 6,1,21000,-;ready\n SUBSYSTEM=scsi\n' + first
        b.sendall(data[:17])
        b.sendall(data[17:])
        assert b.recv(128) == b'ACK 0000000000000001\n'
        assert os.pread(log.fileno(), len(data), 0) == data
        b.sendall(final)
        assert b.recv(128) == b'ACK 0000000000000002\n'
        b.sendall(end)
        thread.join(timeout=4)
        assert not thread.is_alive()
        assert os.pread(log.fileno(), 4096, 0) == data + final + end
print('PASS private monitor capture, acknowledgements, sequence, faults and thermal stops')
