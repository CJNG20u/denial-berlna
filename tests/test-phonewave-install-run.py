"""Host-only parser, transport and timeout tests for the manual installer runner."""
from pathlib import Path
import os
import subprocess
import threading
import sys
from unittest.mock import patch

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo / 'scripts/host'))
import phonewave_install_run as run
from phase9_events import EXPECTED


class FakeReporter:
    def __init__(self):
        self.messages = []

    def __call__(self, message):
        self.messages.append(message)


def must_reject(call):
    try:
        call()
    except (ValueError, RuntimeError):
        return
    raise AssertionError('unsafe state accepted')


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


def full_capture(missing=None, binding='valid', write=True, readback=True,
                 finish_early=False, bad_progress=False, coarse='valid'):
    boot, seq = boot_lines()
    lines = list(boot)
    # Production order: installer-init waits for guard readiness, so sample
    # leases precede binding/progress; the direct completion trailer follows
    # the finish lease after the witness exits.
    lines.append(lease(b'0000000000000001', b'sample', valid_values()))
    lines.append(lease(b'0000000000000002', b'sample', valid_values()))
    if binding == 'valid':
        lines.append(kline(seq, b'6 LUNs 77 partitions installer-binding '
                                b'dual-GPT match userdata_offset=15989735424\\x0a' +
                                run.BINDING_TEXT))
        seq += 1
    elif binding == 'prefix':
        lines.append(kline(seq, b'JUNK' + run.BINDING_TEXT))
        seq += 1
    elif binding == 'suffix':
        lines.append(kline(seq, run.BINDING_TEXT + b' JUNK'))
        seq += 1
    elif binding == 'bare':
        lines.append(kline(seq, run.BINDING_TEXT))
        seq += 1
    if write and not finish_early:
        if bad_progress:
            lines.append(kline(seq, b'JUNK P10 INSTALL progress bytes=4194304 frames=1'))
            seq += 1
        else:
            lines.append(kline(seq, b'P10 INSTALL progress bytes=4194304 frames=1'))
            seq += 1
            if coarse == 'duplicate_write':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=4194304 frames=1'))
                seq += 1
            if coarse == 'valid':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=268435456 requests=256'))
                seq += 1
            elif coarse == 'overshoot':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=272629760 requests=65'))
                seq += 1
            elif coarse == 'duplicate':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=268435456 requests=256'))
                seq += 1
                lines.append(kline(seq, b'P10 INSTALL progress bytes=268435456 requests=256'))
                seq += 1
            elif coarse == 'delta':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=268435456 requests=256'))
                seq += 1
                lines.append(kline(seq, b'P10 INSTALL progress bytes=536870912 requests=257'))
                seq += 1
            elif coarse == 'already_reached_first':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=268439552 requests=65537'))
                seq += 1
            elif coarse == 'already_reached_second':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=268435456 requests=256'))
                seq += 1
                lines.append(kline(seq, b'P10 INSTALL progress bytes=536875008 requests=65793'))
                seq += 1
            elif coarse == 'neighbor_feasible':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=268435456 requests=256'))
                seq += 1
                lines.append(kline(seq, b'P10 INSTALL progress bytes=536875008 requests=65792'))
                seq += 1
            elif coarse == 'skipped_boundary':
                lines.append(kline(seq, b'P10 INSTALL progress bytes=268435456 requests=256'))
                seq += 1
                lines.append(kline(seq, b'P10 INSTALL progress bytes=805306368 requests=384'))
                seq += 1
            lines.append(kline(seq, b'P10 INSTALL progress bytes=%d frames=%d' %
                                    (run.SIZE, run.FRAMES)))
            seq += 1
    lines.append(lease(b'0000000000000003', b'sample', valid_values()))
    if finish_early:
        lines.append(lease(b'0000000000000004', b'finish', valid_values()))
    else:
        if readback:
            lines.append(kline(seq, b'P10 INSTALL readback bytes=4194304 frames=1'))
            seq += 1
            if coarse == 'duplicate_readback':
                lines.append(kline(seq, b'P10 INSTALL readback bytes=4194304 frames=1'))
                seq += 1
            lines.append(kline(seq, b'P10 INSTALL readback bytes=%d frames=%d' %
                                    (run.SIZE, run.FRAMES)))
            seq += 1
        lines.append(lease(b'0000000000000004', b'finish', valid_values()))
    if missing != 'trailer':
        lines.append(run.COMPLETE_TEXT + b'\r\n')
    return run.ReportingCapture(FakeReporter()), lines


def feed(state, lines):
    for line in lines:
        state.accept(line)


sample = valid_values()
summary = run.thermal_summary(sample)
assert 'xo=36.97C' in summary and 'quiet=30.88C' in summary
assert 'sdm-skin=39.08C' in summary and 'chg-skin=40.02C' in summary
assert 'battery=31.0C' in summary and 'GPU=39.9/39.5C' in summary
assert 'board<=43.95C' in summary and 'battery<40C' in summary and 'GPU<55C' in summary

state, lines = full_capture()
feed(state, lines)
text = '\n'.join(state.reporter.messages)
assert state.done and state.seen_binding and state.seen_complete
assert state.seen_verified is False
assert state.write_frames == run.FRAMES and state.write_bytes == run.SIZE
assert state.readback_frames == run.FRAMES and state.readback_bytes == run.SIZE
assert run.completion_error(state) is None
assert 'WRITE:' in text and 'READBACK:' in text
assert 'KERNEL: P10 INSTALL COMPLETE readback=verified' in text

# Malformed/missing evidence cases must never verify.
for kwargs in (dict(binding='prefix'), dict(binding='suffix'),
               dict(binding='bare'),
               dict(write=False), dict(readback=False), dict(bad_progress=True),
               dict(finish_early=True)):
    state, lines = full_capture(**kwargs)
    must_reject(lambda: feed(state, lines))
state, lines = full_capture(missing='trailer')
feed(state, lines)
assert run.completion_error(state) is not None
for variant in ('overshoot', 'duplicate', 'delta',
                'already_reached_first', 'already_reached_second',
                'skipped_boundary', 'duplicate_write', 'duplicate_readback'):
    state, lines = full_capture(coarse=variant)
    must_reject(lambda: feed(state, lines))
state, lines = full_capture(coarse='neighbor_feasible')
feed(state, lines)
assert run.completion_error(state) is None

# Exact progress grammar, coarse kernel records and non-monotonic rejection.
state = run.ReportingCapture(FakeReporter())
state.samples = [valid_values()]
state.seen_binding = True
state._observe(kline(0, b'P10 INSTALL progress bytes=4194304 frames=1'))
for bad in (b'P10 INSTALL progress bytes=4194304 frames=1 JUNK',
            b'P10 INSTALL progress bytes=1 frames=x',
            b'P10 INSTALL progress bytes=4194304 requests=1 extra',
            b'P10 INSTALL progress bytes=4096 requests=999999999',
            b'BERLNA-DIAG: INSTALL INIT P10 INSTALL progress bytes=4194304 frames=1'):
    must_reject(lambda bad=bad: state._observe(kline(1, bad)))
state._observe(kline(1, b'P10 INSTALL progress bytes=268435456 requests=256'))
must_reject(lambda: state._observe(
    kline(2, b'P10 INSTALL progress bytes=2097152 frames=1')))

# Binding must be exact, include the real offset and follow an initial sample.
for bad_binding in (
        b'6 LUNs 77 partitions installer-binding dual-GPT match '
        b'userdata_offset=0\\x0a' + run.BINDING_TEXT,
        run.BINDING_TEXT + b' JUNK'):
    st = run.ReportingCapture(FakeReporter())
    st.samples = [valid_values()]
    must_reject(lambda bad_binding=bad_binding: st._observe(
        kline(0, bad_binding)))
st = run.ReportingCapture(FakeReporter())
must_reject(lambda: st._observe(kline(0, run.BINDING_TEXT)))

# USB parent binding and ambiguity refusal (simulated sysfs lookups only).
usb_parent = Path('/usb/1')
def lookup_for(mapping):
    return lambda path: mapping.get(str(path), (None, None))

must_reject(lambda: run.check_baselines(
    {'ttyACM0'}, set(), lookup_for({
        '/sys/class/tty/ttyACM0/device': (usb_parent, ('1d6b', '0104'))})))
must_reject(lambda: run.check_baselines(
    {'ttyACM0'}, set(), lookup_for({
        '/sys/class/tty/ttyACM0/device': (usb_parent, ('18d1', '4ee0'))})))
must_reject(lambda: run.acm_candidates(
    set(), ['/dev/ttyACM1'], lookup_for({
        '/sys/class/tty/ttyACM1/device': (Path('/usb/2'), ('0000', '0001'))})))
assert run.acm_candidates(
    set(), ['/dev/ttyACM0'], lookup_for({
        '/sys/class/tty/ttyACM0/device': (usb_parent, ('1d6b', '0104'))})
) == [('/dev/ttyACM0', usb_parent)]
uboot_parent = Path('/usb/uboot')
assert run.acm_candidates(
    set(), ['/dev/ttyACM0'], lookup_for({
        '/sys/class/tty/ttyACM0/device': (uboot_parent, ('18d1', '4ee0'))})
) == []
must_reject(lambda: run.ncm_candidates(
    {'lo'}, {'lo', 'eth9'}, lookup_for({
        '/sys/class/net/eth9/device': (Path('/usb/2'), ('1234', '5678'))}),
    lambda _name: 'cdc_ncm'))
must_reject(lambda: run.ncm_candidates(
    {'lo'}, {'lo', 'eth9'}, lookup_for({
        '/sys/class/net/eth9/device': (Path('/usb/2'), (None, None))}),
    lambda _name: 'unknown'))
must_reject(lambda: run.ncm_candidates(
    {'lo'}, {'lo', 'usb0'}, lookup_for({
        '/sys/class/net/usb0/device': (usb_parent, ('1d6b', '0104'))}),
    lambda _name: 'cdc_ether'))
assert run.ncm_candidates(
    {'lo'}, {'lo', 'enp196s0f3u2i2'}, lookup_for({
        '/sys/class/net/enp196s0f3u2i2/device': (usb_parent, ('1d6b', '0104'))}),
    lambda _name: 'cdc_ncm') == [('enp196s0f3u2i2', usb_parent)]

# Lifecycle selection revalidation rejects late ambiguity, missing interfaces,
# changed parent and wrong driver.
acm_map = {
    '/sys/class/tty/ttyACM0/device': (usb_parent, ('1d6b', '0104')),
}
net_map = {
    '/sys/class/net/usb0/device': (usb_parent, ('1d6b', '0104')),
}
assert run.validate_selected_candidates(
    '/dev/ttyACM0', usb_parent, 'usb0', usb_parent, set(), {'lo'},
    ['/dev/ttyACM0'], {'lo', 'usb0'}, lookup_for({**acm_map, **net_map}),
    lambda _n: 'cdc_ncm') is None
late_acm = dict(acm_map)
late_acm['/sys/class/tty/ttyACM1/device'] = (usb_parent, ('1d6b', '0104'))
must_reject(lambda: run.validate_selected_candidates(
    '/dev/ttyACM0', usb_parent, 'usb0', usb_parent, set(), {'lo'},
    ['/dev/ttyACM0', '/dev/ttyACM1'], {'lo', 'usb0'},
    lookup_for({**late_acm, **net_map}), lambda _n: 'cdc_ncm'))
late_net = dict(net_map)
late_net['/sys/class/net/usb1/device'] = (usb_parent, ('1d6b', '0104'))
must_reject(lambda: run.validate_selected_candidates(
    '/dev/ttyACM0', usb_parent, 'usb0', usb_parent, set(), {'lo'},
    ['/dev/ttyACM0'], {'lo', 'usb0', 'usb1'},
    lookup_for({**acm_map, **late_net}), lambda _n: 'cdc_ncm'))
must_reject(lambda: run.validate_selected_candidates(
    '/dev/ttyACM0', usb_parent, 'usb0', Path('/usb/2'), set(), {'lo'},
    ['/dev/ttyACM0'], {'lo', 'usb0'}, lookup_for({**acm_map, **net_map}),
    lambda _n: 'cdc_ncm'))
must_reject(lambda: run.validate_selected_candidates(
    '/dev/ttyACM0', usb_parent, 'usb0', usb_parent, set(), {'lo'},
    [], {'lo', 'usb0'}, lookup_for({**acm_map, **net_map}),
    lambda _n: 'cdc_ncm'))

# Regression: the expected U-Boot intermediate ACM (18d1:4ee0) is never
# opened or acknowledged. Wait for its disconnection, then discover the Linux
# installer ACM even when it reuses the same ttyACM node name.
transition = {'name': None}
transition_steps = [
    ('uboot', ['/dev/ttyACM0']),
    ('uboot', ['/dev/ttyACM0']),
    ('vanished', ['/dev/ttyACM0']),
    ('gone', []),
    ('linux', ['/dev/ttyACM0']),
]
def transition_devices():
    if transition_steps:
        transition['name'], devices = transition_steps.pop(0)
    else:
        transition['name'], devices = 'linux', ['/dev/ttyACM0']
    return devices
def transition_lookup(path):
    if str(path) != '/sys/class/tty/ttyACM0/device':
        return None, None
    if transition['name'] == 'uboot':
        return uboot_parent, ('18d1', '4ee0')
    if transition['name'] == 'linux':
        return usb_parent, ('1d6b', '0104')
    return None, None  # sysfs vanished before the /dev node during teardown
transition_opened = []
def transition_opener(device, parent):
    transition_opened.append((device, parent))
    assert (device, parent) == ('/dev/ttyACM0', usb_parent)
    return 100
transition_reporter = FakeReporter()
fd, device, parent = run.wait_for_acm(
    set(), transition_reporter, 1, lookup=transition_lookup,
    devices_fn=transition_devices, opener=transition_opener)
assert (fd, device, parent) == (100, '/dev/ttyACM0', usb_parent)
assert transition_opened == [('/dev/ttyACM0', usb_parent)]
transition_text = '\n'.join(transition_reporter.messages)
assert '18d1:4ee0' in transition_text and 'disconnected' in transition_text

# A still-present intermediate blocks even an otherwise valid Linux candidate
# and times out boundedly without opening or acknowledging the U-Boot device.
blocked_opened = []
def reject_intermediate_open(device, parent):
    blocked_opened.append((device, parent))
    raise AssertionError('opened an ACM while U-Boot intermediate remained')
blocked_lookup = lookup_for({
    '/sys/class/tty/ttyACM0/device': (uboot_parent, ('18d1', '4ee0')),
    '/sys/class/tty/ttyACM1/device': (usb_parent, ('1d6b', '0104')),
})
must_reject(lambda: run.wait_for_acm(
    set(), FakeReporter(), 1, lookup=blocked_lookup,
    devices_fn=lambda: ['/dev/ttyACM0', '/dev/ttyACM1'],
    opener=reject_intermediate_open))
assert blocked_opened == []

# Unexpected new ACM identities remain fatal during discovery.
must_reject(lambda: run.wait_for_acm(
    set(), FakeReporter(), 1, lookup=lookup_for({
        '/sys/class/tty/ttyACM1/device': (Path('/usb/2'), ('0000', '0001'))}),
    devices_fn=lambda: ['/dev/ttyACM1'], opener=transition_opener))

# Delayed ACM enumeration still returns without requiring the witness to wait
# for network work; timeout and permission paths fail clearly.
calls = {'n': 0}
def delayed_devices():
    calls['n'] += 1
    return [] if calls['n'] < 3 else ['/dev/ttyACM0']
fd, device, parent = run.wait_for_acm(
    set(), FakeReporter(), 1,
    lookup=lookup_for(acm_map), devices_fn=delayed_devices,
    opener=lambda _d, _p: 99)
assert (fd, device, parent) == (99, '/dev/ttyACM0', usb_parent) and calls['n'] == 3
must_reject(lambda: run.wait_for_acm(
    set(), FakeReporter(), 1, lookup=lookup_for(acm_map),
    devices_fn=lambda: [], opener=lambda _d, _p: 99))

# The udev permission race (node briefly root-only) is transient; a
# persistent denial still stops.
perm = {'n': 0}
def racing_opener(_d, _p):
    perm['n'] += 1
    if perm['n'] < 3:
        raise PermissionError(13, 'Permission denied')
    return 77
fd, _dev, _par = run.wait_for_acm(
    set(), FakeReporter(), 5, lookup=lookup_for(acm_map),
    devices_fn=lambda: ['/dev/ttyACM0'], opener=racing_opener)
assert fd == 77 and perm['n'] == 3
def always_denied(_d, _p):
    raise PermissionError(13, 'Permission denied')
with patch.object(run, 'PERMISSION_GRACE', 0.05):
    try:
        run.wait_for_acm(set(), FakeReporter(), 5, lookup=lookup_for(acm_map),
                         devices_fn=lambda: ['/dev/ttyACM0'], opener=always_denied)
        raise AssertionError('persistent denial accepted')
    except RuntimeError as exc:
        assert 'permission denied' in str(exc)

# Exclusive ACM ownership is rechecked after TIOCEXCL; a competing open
# between the pre-scan and open is rejected.
import termios as _termios
class FakeStat:
    st_rdev = 1
    st_ino = 2
with patch.object(run, 'usb_parent', return_value=(usb_parent, run.USB_IDS)), \
     patch.object(run.os, 'stat', return_value=FakeStat()), \
     patch.object(run.os, 'open', return_value=99), \
     patch.object(run.os, 'fstat', return_value=FakeStat()), \
     patch.object(run.os, 'close') as close_mock, \
     patch.object(run.fcntl, 'ioctl') as ioctl_mock, \
     patch.object(run.termios, 'tcgetattr', return_value=[0, 0, 0, 0, 0, 0, [0, 0]]), \
     patch.object(run.termios, 'tcsetattr'), \
     patch.object(run, 'other_fd_holders', side_effect=[[], [123]]) as holder_mock:
    must_reject(lambda: run.open_port('/dev/ttyACM0', usb_parent))
    assert holder_mock.call_count == 2 and ioctl_mock.call_count == 1
    assert close_mock.called

# Expired authorization during ACM wait fails immediately rather than
# leaving the readiness wait outstanding.
net_expired = run.HostNetwork(FakeReporter())
net_expired.failed = 'STOP: sudo authorization expired during wait'
must_reject(lambda: run.wait_for_acm(
    set(), FakeReporter(), 1, lookup=lookup_for(acm_map),
    devices_fn=lambda: [], opener=lambda _d, _p: 99, net=net_expired))

# Host network command timeouts and expired sudo authorization are bounded.
net = run.HostNetwork(FakeReporter())
net.failed = 'STOP: sudo authorization expired during wait'
must_reject(lambda: net.run([net.ip, '-4', 'addr', 'show']))
net2 = run.HostNetwork(FakeReporter())
with patch.object(run.subprocess, 'run',
                  side_effect=subprocess.TimeoutExpired('ip', 2.0)):
    must_reject(lambda: net2.run([net2.ip, '-4', 'addr', 'show']))
assert 'timed out' in net2.failed
net3 = run.HostNetwork(FakeReporter())
with patch.object(run.subprocess, 'run',
                  return_value=subprocess.CompletedProcess('sudo', 1)):
    net3.sudo = 'sudo'
    net3._keepalive()
assert 'expired' in net3.failed

# NetworkManager must release the NCM interface before it is addressed:
# its 45 s DHCP timeout flushed 172.16.42.2 mid-stream on 2026-12-18T22:23Z.
class NmNet:
    nmcli = nmcli_path = '/usr/bin/nmcli'
    env = '/usr/bin/env'
    def __init__(self, states, set_rc=0):
        self.calls, self.states, self.set_rc = [], list(states), set_rc
    def run(self, args, timeout=None):
        self.calls.append(args)
        assert args[:2] == ['/usr/bin/env', 'LC_ALL=C']
        if args[3:5] == ['device', 'set']:
            return subprocess.CompletedProcess(args, self.set_rc, '', 'denied')
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return subprocess.CompletedProcess(args, 0, state + '\n', '')
nm = NmNet(['70 (connecting (getting IP configuration))', '10 (unmanaged)'])
run.release_from_network_manager('enpX', nm, FakeReporter(), sleep=lambda _s: None)
assert nm.calls[0][2:] == ['/usr/bin/nmcli', 'device', 'set', 'enpX', 'managed', 'no']
# Only the numeric unmanaged state (10) is accepted, never a substring.
with patch.object(run, 'NM_TIMEOUT', 0.0):
    must_reject(lambda: run.release_from_network_manager(
        'enpX', NmNet(['30 (not-unmanaged)']), FakeReporter(),
        sleep=lambda _s: None))
# Indeterminate NetworkManager state fails closed when its process runs.
bad = NmNet(['']); bad.run = lambda args, timeout=None: subprocess.CompletedProcess(args, 8, '', 'err')
with patch.object(run.shutil, 'which', side_effect=lambda n: f'/usr/bin/{n}'):
    must_reject(lambda: run.network_manager_cli(bad, process_running=lambda: True))
    assert run.network_manager_cli(bad, process_running=lambda: False) is None
    ok = NmNet(['running'])
    assert run.network_manager_cli(ok, process_running=lambda: True) == '/usr/bin/nmcli'
must_reject(lambda: run.release_from_network_manager(
    'enpX', NmNet(['10 (unmanaged)'], set_rc=1), FakeReporter()))
with patch.object(run, 'NM_TIMEOUT', 0.0):
    must_reject(lambda: run.release_from_network_manager(
        'enpX', NmNet(['100 (connected)']), FakeReporter(),
        sleep=lambda _s: None))
no_nm = NmNet(['x']); no_nm.nmcli = None
run.release_from_network_manager('enpX', no_nm, FakeReporter())
assert no_nm.calls == []
assert run.iface_ipv4('lo') == '127.0.0.1'
assert run.iface_ipv4('definitely-not-an-iface') is None

# The per-ACK revalidation fails fast when the host address disappears.
with patch.object(run, 'validate_selected_candidates'), \
     patch.object(run, 'usb_parent', return_value=(Path('/p'), run.USB_IDS)), \
     patch.object(run, 'other_fd_holders', return_value=[]), \
     patch.object(run.os, 'stat', return_value=os.stat_result((0,) * 10)), \
     patch.object(run.os, 'fstat', return_value=os.stat_result((0,) * 10)), \
     patch.object(run, 'Path') as path_mock:
    path_mock.return_value.exists.return_value = True
    path_mock.return_value.name = 'ttyACM0'
    alive = threading.Thread(target=lambda: None)
    holder = {'thread': type('T', (), {'is_alive': lambda self: True})()}
    state_ok = {'ready': True, 'iface': 'enpX', 'parent': Path('/p'), 'error': None}
    reval = run.make_revalidate(3, '/dev/ttyACM0', Path('/p'), set(), set(),
                                state_ok, run.HostNetwork(FakeReporter()), [], holder)
    with patch.object(run, 'iface_ipv4', return_value=run.BIND):
        reval()
    with patch.object(run, 'iface_ipv4', return_value=None):
        try:
            reval()
            raise AssertionError('address loss accepted')
        except ValueError as exc:
            assert 'was removed from enpX' in str(exc)

# A phone-side stop is reported with its reason instead of a bare refusal.
cap = run.ReportingCapture(FakeReporter())
try:
    cap.accept(b'P10 STOP install\n')
    raise AssertionError('phone stop accepted')
except ValueError as exc:
    assert "'P10 STOP install'" in str(exc) and 'write_frames=0/' in str(exc)
print('PASS NetworkManager release, address watchdog and phone stop reporting')
print('PASS runner production order, exact grammar, U-Boot-to-Linux USB '
      'lifecycle, delayed enumeration and bounded network failure checks')

# Local-only HTTP server confinement and failure propagation tests.
import contextlib
import http.client
import io
import socket
import threading
import time
import standalone_install as si

class FakeStore:
    path = Path('fake-userdata.ext4')
    table = b'x' * 45
    wire_bytes = 1
    def __init__(self):
        self.frame_calls = 0
    def frames(self):
        self.frame_calls += 1
        yield b'h' * 45, b'd' * 4096
    def close(self):
        pass


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port

with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    status = {}
    errors = []
    ready = threading.Event()
    store = FakeStore()
    port = free_port()
    threading.Thread(target=si.server, args=(Path('.'), '127.0.0.1', port, False),
                     kwargs=dict(ready=ready, store=store, allowed_client='127.0.0.1',
                                 single_shot=True, error=errors.append,
                                 status=status), daemon=True).start()
    assert ready.wait(3)
    def request(method, path):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        try:
            c.request(method, path)
            r = c.getresponse()
            body = r.read()
            return r.status, body
        finally:
            c.close()
    def wait_flag(key):
        deadline = time.monotonic() + 1
        while not status.get(key) and time.monotonic() < deadline:
            time.sleep(0.005)
        return bool(status.get(key))
    code, _ = request('GET', '/stream')
    assert code == 409 and errors and 'before table' in str(errors[-1])
    assert request('GET', '/table')[0] == 200 and wait_flag('table_complete')
    assert request('GET', '/table')[0] == 409
    assert request('GET', '/stream')[0] == 200 and wait_flag('stream_complete')
    assert request('GET', '/stream')[0] == 409
    before = len(errors)
    assert request('GET', '/unexpected')[0] == 400 and len(errors) == before + 1
    before = len(errors)
    assert request('GET', '//table')[0] == 400 and len(errors) == before + 1
    before = len(errors)
    assert request('POST', '/table')[0] == 501 and len(errors) == before + 1
    for raw_line in (b'BAD\r\n\r\n', b'\r\n\r\n', b'   \r\n\r\n'):
        before = len(errors)
        raw = socket.create_connection(('127.0.0.1', port), timeout=3)
        try:
            raw.sendall(raw_line)
            raw.settimeout(0.5)
            try:
                raw.recv(4096)
            except OSError:
                pass
        finally:
            raw.close()
        assert len(errors) == before + 1

with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    wrong_errors = []
    ready = threading.Event()
    port2 = free_port()
    threading.Thread(target=si.server, args=(Path('.'), '127.0.0.1', port2, False),
                     kwargs=dict(ready=ready, store=FakeStore(),
                                 allowed_client='192.0.2.1', single_shot=True,
                                 error=wrong_errors.append), daemon=True).start()
    assert ready.wait(3)
    c = http.client.HTTPConnection('127.0.0.1', port2, timeout=3)
    try:
        c.request('GET', '/table')
        assert c.getresponse().status == 403
    finally:
        c.close()
    assert wrong_errors and 'unexpected stream client' in str(wrong_errors[0])
print('PASS server fixed-peer, table-before-stream, single-shot and HTTP failure propagation')

# Integrated supervision starts and acknowledges the first lease before
# delayed network setup finishes; complete production-order evidence still
# verifies after the delayed worker completes.
import select
import tempfile
_, lines = full_capture()
state = run.ReportingCapture(FakeReporter())
started = threading.Event()
config_done = threading.Event()
def delayed_worker():
    started.set()
    time.sleep(0.5)
    config_done.set()
def before_ack():
    if not started.is_set():
        threading.Thread(target=delayed_worker, daemon=True).start()
a, b = socket.socketpair()
try:
    with tempfile.TemporaryFile() as log:
        worker = threading.Thread(
            target=run.monitor.supervise,
            args=(a.fileno(), log.fileno(), state),
            kwargs={'before_ack': before_ack}, daemon=True)
        worker.start()
        b.sendall(b''.join(lines))
        b.settimeout(0.5)
        first = b.recv(128)
        elapsed = time.monotonic()
        assert first.startswith(b'ACK ') and started.is_set()
        assert not config_done.is_set()
        worker.join(timeout=3)
        assert not worker.is_alive()
        assert config_done.wait(1)
        ready_state = {'ready': True, 'error': None}
        server_status = {'table_complete': True, 'stream_complete': True}
        assert run.final_success_problem(
            state, ready_state, [], server_status) is None
        assert run.final_success_problem(
            state, {'ready': False, 'error': None}, [], server_status) is not None
        assert run.final_success_problem(
            state, ready_state, [], {'table_complete': True}) is not None
finally:
    a.close()
    b.close()
print('PASS supervision acknowledges before delayed network worker and verifies after')

# A failing reporter cannot suppress STOP guidance; stderr fallback is used.
for _ in ():
    pass
with tempfile.TemporaryDirectory() as td:
    reporter = run.Reporter(Path(td))
    original = reporter.file
    class BadFile:
        def write(self, *_args):
            raise OSError('injected log write failure')
        def flush(self):
            pass
    reporter.file = BadFile()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
        run.safe_report(reporter, 'STOP: injected reporter failure')
    assert reporter.failed and 'STOP: injected reporter failure' in stderr.getvalue()
    reporter.file = original
    reporter.close()
print('PASS reporter write failure falls back to stderr STOP guidance')
