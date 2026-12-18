"""Host-only duplex monitor fixtures, no serial devices."""
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo/'scripts/host'))
import phonewave_install_monitor as monitor
import phonewave_install_monitor as monitor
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
# Host and kernel installer guards use the same ADC7 board ceiling, matching
# the kernel passive trip and staying well below the 60000 critical trip.
abi = (repo/'tools/standalone/physical-abi.h').read_text()
assert '#define BERLNA_PHYSICAL_BOARD_MIN 10240' in abi
assert '#define BERLNA_PHYSICAL_BOARD_MAX 45000' in abi
window = (repo/'kernel/phase9/physical-window.h').read_text()
assert 'BERLNA_PHYSICAL_BOARD_MAX' in window and '40960' not in window
thermal = (repo/'kernel/phase8/berlna-thermal.dtsi').read_text()
assert thermal.count('temperature = <45000>;') == 4
assert thermal.count('temperature = <60000>;') == 4
assert monitor.BOARD_MIN == 10240 and monitor.BOARD_MAX == (45000,) * 4
def rtc(seq, text):
    return b'K 3,' + str(seq).encode() + b',11241985,-;' + text + b'\r\n'
rtc1 = rtc(36, b'ufshcd-qcom 1d84000.ufshc: ufshcd_query_attr: opcode 0x04 for idn 15 failed, index 0, err = -1')
rtc1b = b' SUBSYSTEM=platform\r\n'
rtc2 = rtc(37, b'ufshcd-qcom 1d84000.ufshc: ufshcd_update_rtc: Failed to update rtc -1')
wrong1 = rtc(36, b'ufshcd-qcom 1d84000.ufshc: ufshcd_query_attr: opcode 0x04 for idn 14 failed, index 0, err = -1')
wrong2 = rtc(37, b'ufshcd-qcom 1d84000.ufshc: ufshcd_update_rtc: Failed to update rtc -2')
second = first.replace(b'0000000000000001', b'0000000000000002')
def wb(seq, group):
    return [rtc(seq + i, row) for i, row in enumerate(group)]
wb_lines = wb(36, monitor.WB_GROUPS[0])
rtc_after_wb = rtc(36 + len(wb_lines), monitor.RTC_PAIR[0])
rtc2_after_wb = rtc(37 + len(wb_lines), monitor.RTC_PAIR[1])
for rows in ([first], boot[:-1]+[first], [boot[0].replace(b'failed', b'skipped')],
             boot+[final], boot+[first, first], boot+[first, end],
             boot+[first.replace(b'25000', b'40000')], [start, b'K 6,2,21000,-;gap\n'],
             [start, b'K 3,1,21000,-;UFS failure\n'], boot+[first, final, first],
             boot+[first, final, end, end],
             boot+[first, rtc2, rtc1, rtc1b], boot+[first, rtc1, rtc1b, rtc(37, rtc1[8:-2])],
             boot+[first, rtc1, rtc1b, rtc2, rtc(38, rtc1[8:-2])],
             boot+[first, wrong1, rtc1b, rtc2], boot+[first, rtc1, rtc1b, wrong2],
             boot+[first.replace(b'29500', b'45001')],
             boot+[first.replace(b'28000', b'45001')],
             boot+[first.replace(b'26000', b'45001')],
             boot+[first.replace(b'29000', b'45001')],
             boot+[first.replace(b'29500', b'10239')],
             boot+[rtc1, first],
             boot+[rtc1, rtc1b, first],
             boot+[first, rtc1, second],
             boot+[rtc1, rtc1, rtc1b, rtc2, first],
             boot+[rtc1, rtc2, rtc1, rtc1b, first],
             boot+[first, rtc1] + wb(37, monitor.WB_GROUPS[0]) +
                  [rtc(37 + len(monitor.WB_GROUPS[0]), monitor.RTC_PAIR[1])]):
    state = Capture()
    try:
        for line in rows:
            state.accept(line)
    except ValueError:
        continue
    raise AssertionError('accepted invalid supervision')
for chg in (40978, 41984, 45000):
    state = Capture()
    for line in boot:
        state.accept(line)
    sample = first.replace(b'29500', str(chg).encode())
    assert state.accept(sample) == b'ACK 0000000000000001\n'
state = Capture()
for line in boot+[first]+[rtc1, rtc1b, rtc2]+[final]:
    state.accept(line)
assert state.rtc == 2 and state.final and state.denials == len(boot)-1
state = Capture()
for line in boot+[first]+wb(36, monitor.WB_GROUPS[0])+[
        rtc_after_wb, rtc2_after_wb, final]:
    state.accept(line)
assert state.rtc == 2 and state.final and state.denials == len(boot)-1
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
