"""Host-only helper and production-order tests for the manual installer runner."""
from pathlib import Path
import sys

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo / 'scripts/host'))
import phonewave_install_run as run
from phase9_events import EXPECTED


class FakeReporter:
    def __init__(self):
        self.messages = []

    def __call__(self, message):
        self.messages.append(message)


def boot_lines():
    lines = []
    seq = 0
    for row in EXPECTED:
        text = row.removeprefix('<3> ').encode()
        lines.append(b'K 3,%d,1000,-;' % seq + text + b'\r\n')
        seq += 1
    lines.append(b'K 12,%d,2000,-;BERLNA-DIAG: INSTALL INIT\r\n' % seq)
    return lines, seq + 1


def kline(seq, text):
    return b'K 12,%d,2000,-;' % seq + text + b'\r\n'


def lease(challenge, kind, values):
    return (b'LEASE ' + challenge + b' ' + kind + b''.join(
        b' %d' % value for value in values) + b'\n')


def valid_values():
    return [37855, 31625, 40022, 40978, 37000, 31000, 39900, 39500]


def full_capture(missing=None, binding=True, write=True, readback=True,
                 finish_early=False, bad_progress=False):
    lines, seq = boot_lines()
    state = run.ReportingCapture(FakeReporter())
    lines = list(lines)
    if binding:
        lines.append(kline(seq, b'6 LUNs 77 partitions installer-binding '
                                b'dual-GPT match userdata_offset=15989735424\\x0a' +
                                run.BINDING_TEXT))
        seq += 1
    if write and not finish_early:
        if bad_progress:
            lines.append(kline(seq, b'P10 INSTALL progress bytes=12345 frames=1'))
            seq += 1
        else:
            lines.append(kline(seq, b'P10 INSTALL progress bytes=4194304 frames=1'))
            seq += 1
            lines.append(kline(seq, b'P10 INSTALL progress bytes=%d frames=%d' %
                                    (run.SIZE, run.FRAMES)))
            seq += 1
    lines.append(lease(b'0000000000000001', b'sample', valid_values()))
    lines.append(lease(b'0000000000000002', b'sample', valid_values()))
    if finish_early:
        lines.append(lease(b'0000000000000003', b'finish', valid_values()))
    else:
        if readback:
            lines.append(kline(seq, b'P10 INSTALL readback bytes=4194304 frames=1'))
            seq += 1
            lines.append(kline(seq, b'P10 INSTALL readback bytes=%d frames=%d' %
                                    (run.SIZE, run.FRAMES)))
            seq += 1
        lines.append(lease(b'0000000000000003', b'finish', valid_values()))
    if missing != 'trailer':
        lines.append(run.COMPLETE_TEXT + b'\r\n')
    return state, lines


sample = [37855, 31625, 40022, 40978, 37000, 31000, 39900, 39500]
summary = run.thermal_summary(sample)
assert 'xo=36.97C' in summary
assert 'quiet=30.88C' in summary
assert 'sdm-skin=39.08C' in summary
assert 'chg-skin=40.02C' in summary
assert 'battery=31.0C' in summary
assert 'GPU=39.9/39.5C' in summary
assert 'board<=43.95C' in summary and 'battery<40C' in summary and 'GPU<55C' in summary

# Production witness order: binding, write progress, leases, readback progress,
# finish lease, then the direct completion trailer from init after the witness
# exits. The informational kernel "verified" line is not required.
state, lines = full_capture()
for line in lines:
    state.accept(line)
text = '\n'.join(state.reporter.messages)
assert state.done and state.seen_binding and state.seen_complete
assert state.seen_verified is False
assert state.write_frames == run.FRAMES and state.write_bytes == run.SIZE
assert state.readback_frames == run.FRAMES and state.readback_bytes == run.SIZE
assert run.completion_error(state) is None
assert 'WRITE:' in text and 'READBACK:' in text
assert 'KERNEL: P10 INSTALL COMPLETE readback=verified' in text


def rejected(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError('unsafe runner state accepted')


def feed(state, lines):
    for line in lines:
        state.accept(line)


# Missing binding must reject write progress before any ACK/lease.
state, lines = full_capture(binding=False)
rejected(lambda: feed(state, lines))
# Incomplete or malformed write/readback progress must never verify.
for kwargs in (dict(write=False), dict(readback=False), dict(bad_progress=True)):
    state, lines = full_capture(**kwargs)
    rejected(lambda: feed(state, lines))
state, lines = full_capture(missing='trailer')
feed(state, lines)
assert run.completion_error(state) is not None
state, lines = full_capture(finish_early=True)
rejected(lambda: feed(state, lines))

# Thermal conversion, progress formatting and non-monotonic rejection.
reporter = FakeReporter()
state = run.ReportingCapture(reporter)
state.seen_binding = True
state._observe(kline(0, b'P10 INSTALL progress bytes=4194304 frames=1'))
rejected(lambda: state._observe(
    kline(1, b'P10 INSTALL progress bytes=2097152 frames=1')))
print('PASS installer runner production order, thermal, progress and verification refusal')

# USB parent binding and ambiguity refusal (simulated sysfs lookups only).
usb_parent = Path('/usb/1')
def lookup_for(mapping):
    return lambda path: mapping.get(str(path), (None, None))

def must_reject(call):
    try:
        call()
    except (ValueError, RuntimeError):
        return
    raise AssertionError('unsafe USB discovery accepted')

must_reject(lambda: run.check_baselines(
    {'ttyACM0'}, set(), lookup_for({
        '/sys/class/tty/ttyACM0/device': (usb_parent, ('1d6b', '0104'))})))
must_reject(lambda: run.acm_candidates(
    set(), ['/dev/ttyACM1'], lookup_for({
        '/sys/class/tty/ttyACM1/device': (Path('/usb/2'), ('0000', '0001'))})))
assert run.acm_candidates(
    set(), ['/dev/ttyACM0'], lookup_for({
        '/sys/class/tty/ttyACM0/device': (usb_parent, ('1d6b', '0104'))})
) == [('/dev/ttyACM0', usb_parent)]
must_reject(lambda: run.ncm_candidates(
    {'lo'}, {'lo', 'eth9'}, lookup_for({
        '/sys/class/net/eth9/device': (Path('/usb/2'), ('1234', '5678'))}),
    lambda _name: 'cdc_ncm'))
# A renamed interface resolves by USB parent, not by a hard-coded name.
assert run.ncm_candidates(
    {'lo'}, {'lo', 'enp196s0f3u2i2'}, lookup_for({
        '/sys/class/net/enp196s0f3u2i2/device': (usb_parent, ('1d6b', '0104'))}),
    lambda _name: 'cdc_ncm') == [('enp196s0f3u2i2', usb_parent)]
must_reject(lambda: run.acm_candidates(
    set(), ['/dev/ttyACM0', '/dev/ttyACM1'], lookup_for({
        '/sys/class/tty/ttyACM0/device': (usb_parent, ('1d6b', '0104')),
        '/sys/class/tty/ttyACM1/device': (usb_parent, ('1d6b', '0104'))})))
must_reject(lambda: run.ncm_candidates(
    set(), {'usb0', 'usb1'}, lookup_for({
        '/sys/class/net/usb0/device': (usb_parent, ('1d6b', '0104')),
        '/sys/class/net/usb1/device': (usb_parent, ('1d6b', '0104'))}),
    lambda _name: 'cdc_ncm'))
print('PASS USB parent binding, stale/unrelated device refusal, ambiguity and rename handling')
