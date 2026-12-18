"""Host-only helper tests for the manual Phonewave installer runner."""
from pathlib import Path
import sys

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo / 'scripts/host'))
import phonewave_install_run as run


class FakeReporter:
    def __init__(self):
        self.messages = []

    def __call__(self, message):
        self.messages.append(message)


sample = [37855, 31625, 40022, 40978, 37000, 31000, 39900, 39500]
summary = run.thermal_summary(sample)
assert 'xo=36.97C' in summary
assert 'quiet=30.88C' in summary
assert 'sdm-skin=39.08C' in summary
assert 'chg-skin=40.02C' in summary
assert 'battery=31.0C' in summary
assert 'GPU=39.9/39.5C' in summary
assert 'board<=43.95C' in summary and 'battery<40C' in summary and 'GPU<55C' in summary

reporter = FakeReporter()
state = run.ReportingCapture(reporter)
state._observe(b'K 12,1,1000,-;P10 BINDING six LUNs GPT and userdata handle verified under lock\r\n')
state._observe(b'K 12,2,2000,-;P10 INSTALL progress bytes=118044491776 frames=28144\r\n')
state._observe(b'K 12,3,3000,-;P10 INSTALL readback bytes=118044491776 frames=28144\r\n')
state._observe(b'K 12,4,4000,-;P10 INSTALL verified bytes=237371371520 frames=56594\r\n')
state._observe(b'K 12,5,5000,-;P10 INSTALL COMPLETE readback=verified\r\n')
state._observe(b'K 12,6,6000,-;BERLNA-DIAG: INSTALL INIT\r\n')
state._observe(b'LEASE 0000000000000001 sample 37855 31625 40022 40978 37000 31000 39900 39500\n')
assert state.seen_binding and state.seen_verified and state.seen_complete
assert state.write_frames == 28144 and state.readback_frames == 28144
text = '\n'.join(reporter.messages)
assert 'KERNEL: binding verified under lock' in text
assert 'WRITE:  49.7%' in text
assert 'READBACK:  49.7%' in text
assert 'KERNEL: P10 INSTALL verified' in text
assert 'KERNEL: P10 INSTALL COMPLETE readback=verified' in text
assert 'THERMAL board:' in text and 'chg-skin=40.02C' in text
print('PASS installer runner thermal conversion, progress and verification reporting')
