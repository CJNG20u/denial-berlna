#!/usr/bin/env python3
"""Manual host-side installer supervisor for Motorola Edge (2021) berlna.

This script is host-only. It validates the release manifest and pinned store,
starts the authenticated Phonewave stream server on the fixed isolated
endpoint, configures the phone's new USB NCM interface, opens the raw USB ACM
port, acknowledges thermal leases, prints write/readback progress and thermal
telemetry, verifies the complete ordered evidence, and preserves private
logs. It never invokes adb/fastboot, writes the phone, retries, or changes
the device-side write window.
"""
from __future__ import annotations

import argparse
import fcntl
import glob
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import termios
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phonewave_install_monitor as monitor
import standalone_install
from standalone_stream import CHUNK, SIZE

BIND = '172.16.42.2'
PORT = 8080
DEVICE_PEER = '172.16.42.1'

INSTALLER_SHA256 = 'f453cb2cdcc6ad769773c424d38474c556659bb56840b5774936c97a9f806128'
BOOT_A_SHA256 = 'f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882'
USERDATA_SHA256 = 'fe8caf88f7357e25ce88a4688ca7cd5da0dd22b8c9cba0ef67f2d4d102286166'
TABLE_PIN = '2d04dc799facc81d304d9624321768c2991b78384746c3baeb9b0280bfd64064'
WIRE_PIN = '51fba3485c6e64f8e81b0fa1c0a521b9fb99e64d2a4a8b411892d10669100efe'
WIRE_BYTES = 4838579242
FRAMES = (SIZE + CHUNK - 1) // CHUNK
USB_IDS = ('1d6b', '0104')
USB_NET_DRIVERS = {'cdc_ncm', 'cdc_ether', 'rndis_host', 'usbnet'}
BINDING_TEXT = b'P10 BINDING six LUNs GPT and userdata handle verified under lock'
COMPLETE_TEXT = b'P10 INSTALL COMPLETE readback=verified'


def check(ok, message):
    if not ok:
        raise ValueError(message)


def expected_bytes(frames: int) -> int:
    return min(frames * CHUNK, SIZE)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def verify_manifest(package: Path):
    """Recheck the release manifest for all non-userdata files and expected pins."""
    manifest = package / 'SHA256SUMS'
    info = manifest.lstat() if manifest.exists() else None
    check(info is not None and manifest.is_file() and not manifest.is_symlink(),
          'missing or invalid package file: SHA256SUMS')
    entries = {}
    for raw in manifest.read_text().splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  ([^/]+)', raw)
        check(match is not None, f'invalid SHA256SUMS line: {raw!r}')
        name, digest = match.group(2), match.group(1)
        check(name not in entries, f'duplicate SHA256SUMS entry: {name}')
        entries[name] = digest
    for name, expected in (('installer.img', INSTALLER_SHA256),
                           ('boot_a.img', BOOT_A_SHA256),
                           ('userdata.ext4', USERDATA_SHA256)):
        check(name in entries, f'SHA256SUMS missing {name}')
        check(entries[name] == expected,
              f'{name} manifest pin mismatch: got {entries[name]}, expected {expected}')
    for name, digest in entries.items():
        if name == 'userdata.ext4':
            continue
        path = package / name
        info = path.lstat() if path.exists() else None
        check(info is not None and path.is_file() and not path.is_symlink(),
              f'missing or invalid package file: {name}')
        got = sha256_file(path)
        check(got == digest, f'{name} SHA-256 mismatch: got {got}, expected {digest}')


def verify_package(package: Path) -> Path:
    check(package.is_dir() and not package.is_symlink(),
          f'package directory missing: {package}')
    verify_manifest(package)
    store = package / 'userdata.ext4'
    info = store.lstat() if store.exists() else None
    check(info is not None and store.is_file() and not store.is_symlink() and
          info.st_size == SIZE,
          'missing or invalid package file: userdata.ext4' if info is None else
          f'userdata.ext4 size mismatch: got {info.st_size}, expected {SIZE}')
    return store


def thermal_summary(values):
    xo, quiet, sdm, chg, _pm, batt, gpu0, gpu1 = values
    return (
        f'THERMAL board: xo={xo / 1024:.2f}C quiet={quiet / 1024:.2f}C '
        f'sdm-skin={sdm / 1024:.2f}C chg-skin={chg / 1024:.2f}C | '
        f'battery={batt / 1000:.1f}C | GPU={gpu0 / 1000:.1f}/{gpu1 / 1000:.1f}C | '
        f'limits board<=43.95C battery<40C GPU<55C')


class Reporter:
    def __init__(self, run_dir: Path):
        self.path = run_dir / 'run.log'
        self.file = self.path.open('a', encoding='utf-8', buffering=1)

    def __call__(self, message: str):
        line = f"{time.strftime('%H:%M:%S', time.gmtime())} {message}"
        print(line, flush=True)
        self.file.write(line + '\n')
        self.file.flush()

    def close(self):
        self.file.close()


class ReportingCapture(monitor.Capture):
    """Capture subclass enforcing and reporting the production evidence order."""

    def __init__(self, reporter: Reporter):
        super().__init__()
        self.reporter = reporter
        self.phase = None
        self.last_progress = 0.0
        self.last_thermal = 0.0
        self.seen_binding = False
        self.seen_verified = False
        self.seen_complete = False
        self.readback_started = False
        self.write_frames = 0
        self.write_bytes = 0
        self.readback_frames = 0
        self.readback_bytes = 0

    def accept(self, line):
        ack = super().accept(line)
        if ack is not None and b' finish ' in line:
            check(self.seen_binding and
                  self.write_frames == FRAMES and self.write_bytes == SIZE and
                  self.readback_frames == FRAMES and self.readback_bytes == SIZE,
                  'finish lease received before complete binding/write/readback evidence')
        self._observe(line)
        return ack

    def _progress(self, phase, nbytes, frames, now):
        if phase != self.phase or now - self.last_progress >= 2.0 or nbytes >= SIZE:
            pct = nbytes * 100.0 / SIZE
            self.reporter(
                f'{phase}: {pct:5.1f}%  {nbytes / 1e9:6.1f}/{SIZE / 1e9:.1f} GB  '
                f'frames={frames}/{FRAMES}')
            self.phase, self.last_progress = phase, now

    def _observe(self, line):
        now = time.monotonic()
        text = line.rstrip(b'\r\n')
        if text == COMPLETE_TEXT:
            check(self.seen_binding, 'completion before binding record')
            check(self.write_frames == FRAMES and self.write_bytes == SIZE,
                  'completion before complete write progress')
            check(self.readback_frames == FRAMES and self.readback_bytes == SIZE,
                  'completion before complete readback progress')
            self.seen_complete = True
            self.reporter('KERNEL: P10 INSTALL COMPLETE readback=verified')
            return
        if text.startswith(b'K '):
            match = re.match(rb'K \d+,\d+,\d+,[^;]+;(.*)', text)
            payload = match.group(1) if match else b''
            if b'P10 BINDING' in payload:
                check(payload.endswith(BINDING_TEXT),
                      f'unexpected binding record: {payload!r}')
                check(not self.seen_binding, 'duplicate binding record')
                self.seen_binding = True
                self.reporter('KERNEL: binding verified under lock')
            elif b'BERLNA-DIAG: INSTALL INIT' in payload:
                self.reporter('KERNEL: installer init started')
            elif b'P10 INSTALL progress bytes=' in payload:
                match = re.search(
                    rb'P10 INSTALL progress bytes=(\d+)\s+frames=(\d+)', payload)
                if match:
                    nbytes, frames = int(match.group(1)), int(match.group(2))
                    check(self.seen_binding,
                          'write progress before binding record')
                    check(not self.readback_started,
                          'write progress after readback started')
                    check(1 <= frames <= FRAMES,
                          f'invalid write frame count: {frames}')
                    check(nbytes == expected_bytes(frames),
                          f'invalid write byte count for frame {frames}: {nbytes}')
                    check(frames >= self.write_frames and nbytes >= self.write_bytes,
                          'non-monotonic write progress')
                    self.write_frames, self.write_bytes = frames, nbytes
                    self._progress('WRITE', nbytes, frames, now)
            elif b'P10 INSTALL readback bytes=' in payload:
                match = re.search(
                    rb'P10 INSTALL readback bytes=(\d+)\s+frames=(\d+)', payload)
                if match:
                    nbytes, frames = int(match.group(1)), int(match.group(2))
                    check(self.seen_binding,
                          'readback progress before binding record')
                    check(self.write_frames == FRAMES and self.write_bytes == SIZE,
                          'readback progress before write completed')
                    self.readback_started = True
                    check(1 <= frames <= FRAMES,
                          f'invalid readback frame count: {frames}')
                    check(nbytes == expected_bytes(frames),
                          f'invalid readback byte count for frame {frames}: {nbytes}')
                    check(frames >= self.readback_frames and
                          nbytes >= self.readback_bytes,
                          'non-monotonic readback progress')
                    self.readback_frames, self.readback_bytes = frames, nbytes
                    self._progress('READBACK', nbytes, frames, now)
            elif b'P10 INSTALL verified' in payload:
                self.seen_verified = True
                self.reporter('KERNEL: P10 INSTALL verified (informational)')
            return
        if text.startswith(b'LEASE '):
            match = re.fullmatch(
                rb'LEASE [0-9a-f]{16} (sample|finish)((?: [0-9]{1,5}){8})', text)
            if match:
                final = match.group(1) == b'finish'
                if final or now - self.last_thermal >= 5.0:
                    values = list(map(int, match.group(2).split()))
                    self.reporter(thermal_summary(values) + (' [final]' if final else ''))
                    self.last_thermal = now


def completion_error(state):
    if not state.done:
        return 'monitor did not observe the completion trailer'
    if not state.seen_binding:
        return 'missing P10 BINDING record'
    if state.write_frames != FRAMES or state.write_bytes != SIZE:
        return (f'incomplete write progress: bytes={state.write_bytes} '
                f'frames={state.write_frames}')
    if state.readback_frames != FRAMES or state.readback_bytes != SIZE:
        return (f'incomplete readback progress: bytes={state.readback_bytes} '
                f'frames={state.readback_frames}')
    if not state.seen_complete:
        return f'missing {COMPLETE_TEXT.decode()} trailer'
    return None


def usb_parent(path: Path):
    try:
        current = Path(path).resolve()
    except OSError:
        return None, None
    for _ in range(10):
        vid, pid = current / 'idVendor', current / 'idProduct'
        if vid.is_file() and pid.is_file():
            try:
                return current, (vid.read_text().strip(), pid.read_text().strip())
            except OSError:
                return current, None
        if current.parent == current:
            break
        current = current.parent
    return None, None


def open_port(device: str, expected_parent: Path) -> int:
    fd = os.open(device, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        parent, ids = usb_parent(Path('/sys/class/tty') / Path(device).name / 'device')
        check(ids == USB_IDS and parent == expected_parent,
              f'{device} USB identity changed before open')
        fcntl.ioctl(fd, termios.TIOCEXCL, 0)
        attrs = termios.tcgetattr(fd)
        attrs[0] = 0
        attrs[1] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0
        attrs[4] = attrs[5] = termios.B115200
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        return fd
    except BaseException:
        os.close(fd)
        raise


def acm_candidates(baseline, devices=None, lookup=usb_parent):
    if devices is None:
        devices = sorted(glob.glob('/dev/ttyACM*'))
    found = []
    for device in devices:
        name = Path(device).name
        if name in baseline:
            continue
        parent, ids = lookup(Path('/sys/class/tty') / name / 'device')
        check(ids == USB_IDS,
              f'unexpected new ACM device {device}: usb={ids or "unknown"}')
        found.append((device, parent))
    check(len(found) <= 1,
          'multiple new installer ACM devices found: '
          + ', '.join(device for device, _ in found))
    return found


def check_baselines(baseline_acm, baseline_net, lookup=usb_parent):
    for name in sorted(baseline_acm):
        _, ids = lookup(Path('/sys/class/tty') / name / 'device')
        check(ids != USB_IDS,
              f'pre-existing installer ACM device {name}; disconnect/replug and stop')
    for name in sorted(baseline_net):
        _, ids = lookup(Path('/sys/class/net') / name / 'device')
        check(ids != USB_IDS,
              f'pre-existing installer NCM interface {name}; disconnect/replug and stop')


def ncm_candidates(baseline, current=None, lookup=usb_parent, driver_lookup=None):
    if current is None:
        current = {p.name for p in Path('/sys/class/net').iterdir()}
    found = []
    for name in sorted(current - baseline):
        device = Path('/sys/class/net') / name / 'device'
        parent, ids = lookup(device)
        if driver_lookup is not None:
            driver = driver_lookup(name)
        else:
            try:
                driver = (device / 'driver').resolve().name
            except OSError:
                driver = ''
        if ids == USB_IDS:
            found.append((name, parent))
        elif driver in USB_NET_DRIVERS:
            raise RuntimeError(
                f'unexpected new USB network interface {name}: '
                f'usb={ids or "unknown"} driver={driver}; unplug it and stop')
    check(len(found) <= 1,
          'multiple new installer NCM interfaces found: '
          + ', '.join(name for name, _ in found))
    return found


class HostNetwork:
    """Preauthorized host-only ip commands for the isolated NCM interface."""

    def __init__(self, reporter: Reporter):
        self.reporter = reporter
        self.ip = shutil.which('ip')
        check(self.ip is not None, 'host tool `ip` (iproute2) is not installed')
        self.prefix = []
        self.sudo = None
        self.stop_event = threading.Event()

    def prepare(self):
        if os.geteuid() != 0:
            self.sudo = shutil.which('sudo')
            check(self.sudo is not None,
                  'root or sudo is required to configure the host NCM interface')
            self.reporter('Requesting sudo authorization now, before phone boot, '
                          'for host-only NCM address configuration ...')
            result = subprocess.run([self.sudo, '-v'])
            check(result.returncode == 0,
                  'sudo authorization failed; run this script as root or with working sudo')
            self.prefix = [self.sudo, '-n']
            check(self.run([self.ip, '-4', 'addr', 'show', 'dev', 'lo']).returncode == 0,
                  'sudo -n ip preflight failed before phone boot')
            threading.Thread(target=self._keepalive, daemon=True).start()
        check(self.run([self.ip, '-4', 'addr', 'show', 'dev', 'lo']).returncode == 0,
              'host `ip` preflight failed')
        addresses = self.run([self.ip, '-4', '-o', 'addr', 'show'])
        check(addresses.returncode == 0,
              f'cannot inspect host IPv4 addresses: {addresses.stderr.strip()}')
        check(f' {BIND}/' not in addresses.stdout,
              f'{BIND} is already assigned on the host; remove the conflicting '
              'address and use a fresh attempt')

    def _keepalive(self):
        if self.sudo is None:
            return
        while not self.stop_event.wait(60):
            subprocess.run([self.sudo, '-n', '-v'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def run(self, args):
        return subprocess.run(self.prefix + args, capture_output=True, text=True)

    def close(self):
        self.stop_event.set()


def configure_ncm(iface: str, net: HostNetwork, reporter: Reporter):
    net.reporter('Configuring host NCM interface before supervision starts ...')
    for args in (
        [net.ip, 'link', 'set', 'dev', iface, 'up'],
        [net.ip, '-4', 'addr', 'replace', f'{BIND}/24', 'dev', iface],
    ):
        result = net.run(args)
        if result.returncode != 0:
            error = (result.stderr or result.stdout).strip()
            raise RuntimeError(f'host network setup failed: {" ".join(args)}: {error}')
    result = net.run([net.ip, '-4', '-o', 'addr', 'show', 'dev', iface])
    check(result.returncode == 0 and f' {BIND}/' in result.stdout,
          f'host network setup did not assign {BIND}/24 on {iface}')
    reporter(f'HOST NETWORK ready: {BIND}/24 on {iface}')


def wait_for_devices(baseline_acm, baseline_net, net: HostNetwork,
                     reporter: Reporter, wait_seconds: int, server_errors):
    fd = None
    acm = acm_parent = iface = ncm_parent = None
    seen_errors = set()
    deadline = time.monotonic() + wait_seconds if wait_seconds > 0 else None
    while deadline is None or time.monotonic() < deadline:
        if server_errors:
            raise RuntimeError(f'stream server failed: {server_errors[0]}')
        if acm is None:
            candidates = acm_candidates(baseline_acm)
            if candidates:
                device, parent = candidates[0]
                try:
                    fd = open_port(device, parent)
                    acm, acm_parent = device, parent
                    reporter(f'USB ACM ready: {acm} usb={":".join(USB_IDS)}')
                except OSError as exc:
                    if exc.errno in (13, 1):
                        raise RuntimeError(
                            f'STOP condition: permission denied opening {device}: '
                            f'{exc}. Preserve logs; do not retry this attempt.') from exc
                    key = (device, exc.errno)
                    if key not in seen_errors:
                        seen_errors.add(key)
                        reporter(f'waiting for {device}: {exc}')
        if iface is None:
            candidates = ncm_candidates(baseline_net)
            if candidates:
                iface, ncm_parent = candidates[0]
                reporter(f'USB NCM detected: {iface}')
        if acm is not None and iface is not None:
            check(acm_parent == ncm_parent,
                  'installer ACM and NCM do not share the same newly enumerated USB device')
            configure_ncm(iface, net, reporter)
            return fd, acm, acm_parent, iface
        time.sleep(0.02)
    raise RuntimeError(
        f'STOP: timed out after {wait_seconds}s waiting for installer USB '
        'NCM/ACM. Preserve this capture directory; do not retry this attempt.')


def make_revalidate(fd, acm, acm_parent, iface, server_errors, server_thread):
    def revalidate():
        if server_errors:
            raise ValueError(f'stream server failure: {server_errors[0]}')
        if not server_thread.is_alive():
            raise ValueError('stream server stopped unexpectedly')
        check(Path(acm).exists(),
              f'installer ACM disappeared before acknowledgement: {acm}')
        parent, ids = usb_parent(Path('/sys/class/tty') / Path(acm).name / 'device')
        check(ids == USB_IDS and parent == acm_parent,
              'installer ACM USB identity changed before acknowledgement')
        stat_node = os.stat(acm)
        stat_fd = os.fstat(fd)
        check(stat_node.st_rdev == stat_fd.st_rdev,
              'installer ACM descriptor no longer matches the expected device')
        check(Path('/sys/class/net', iface).exists(),
              f'installer NCM interface disappeared: {iface}')
        nparent, nids = usb_parent(Path('/sys/class/net') / iface / 'device')
        check(nids == USB_IDS and nparent == acm_parent,
              'installer NCM USB identity changed before acknowledgement')
    return revalidate


def main(argv=None) -> int:
    os.umask(0o077)
    parser = argparse.ArgumentParser(
        description='Host-side Phonewave installer proxy/monitor for berlna')
    parser.add_argument('package', nargs='?', type=Path,
                        help='release directory containing installer.img, '
                             'boot_a.img, userdata.ext4, host modules and SHA256SUMS')
    parser.add_argument('--capture-dir', type=Path,
                        help='optional parent directory for private capture')
    parser.add_argument('--wait-seconds', type=int, default=900,
                        help='seconds to wait for the phone (0 means no timeout)')
    parser.add_argument('--check-only', action='store_true',
                        help='recheck release manifest/pins, then exit')
    args = parser.parse_args(argv)
    package = (args.package or Path(__file__).resolve().parent).resolve()
    capture_base = args.capture_dir or (package.parent / 'install-runs')
    capture_base.mkdir(parents=True, exist_ok=True, mode=0o700)
    run_dir = Path(tempfile.mkdtemp(
        prefix='stage1-' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-',
        dir=capture_base))
    os.chmod(run_dir, 0o700)
    reporter = Reporter(run_dir)
    reporter(f'Package: {package}')
    reporter(f'Private capture: {run_dir}')
    fd = log_fd = None
    store = None
    net = None
    try:
        store_path = verify_package(package)
        reporter('Release manifest, installer.img, boot_a.img and userdata.ext4 '
                 'pins verified')
        standalone_install.TABLE_PIN = TABLE_PIN
        standalone_install.WIRE_PIN = WIRE_PIN
        standalone_install.WIRE_BYTES = WIRE_BYTES
        reporter('Validating userdata.ext4 table and authenticated wire pins ...')
        store = standalone_install.Store(store_path)
        reporter(f'PASS userdata stream pins: bytes={store.wire_bytes}')
        if args.check_only:
            reporter('CHECK OK: manifest, image pins and store pins verified; '
                     'no network or device operation performed')
            return 0
        net = HostNetwork(reporter)
        net.prepare()
        baseline_acm = {Path(p).name for p in glob.glob('/dev/ttyACM*')}
        baseline_net = {p.name for p in Path('/sys/class/net').iterdir()}
        check_baselines(baseline_acm, baseline_net)
        server_errors = []
        ready = threading.Event()

        def serve():
            try:
                standalone_install.server(
                    package, BIND, PORT, False,
                    freebind=True, ready=ready, store=store,
                    allowed_client=DEVICE_PEER, single_shot=True,
                    error=server_errors.append)
            except BaseException as exc:
                server_errors.append(exc)
                ready.set()

        server_thread = threading.Thread(target=serve, daemon=True)
        server_thread.start()
        if not ready.wait(30):
            raise RuntimeError('stream server did not become ready within 30 seconds')
        if server_errors:
            raise RuntimeError(f'stream server failed: {server_errors[0]}')
        reporter(f'STREAM SERVER READY on {BIND}:{PORT} '
                 f'(only peer {DEVICE_PEER}, single /table and /stream)')
        reporter('HOST READY - now enter bootloader manually and run in another terminal:')
        reporter('  fastboot devices')
        reporter(f'  fastboot boot "{package / "installer.img"}"')
        reporter('Waiting for the same new installer USB NCM and ACM device ...')
        fd, acm, acm_parent, iface = wait_for_devices(
            baseline_acm, baseline_net, net, reporter, args.wait_seconds,
            server_errors)
        reporter(f'Installer connected: ACM={acm} NCM={iface} address={BIND}/24')
        reporter('Thermal limits: board<=45000 raw (43.945C), battery<40C, '
                 'PM7325==37000, GPU<55C; critical trip=60000 remains active')
        reporter('Starting continuous supervised stream acknowledgement ...')
        log_path = run_dir / 'acm.log'
        log_fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        state = ReportingCapture(reporter)
        before_ack = make_revalidate(
            fd, acm, acm_parent, iface, server_errors, server_thread)
        monitor.supervise(fd, log_fd, state, before_ack=before_ack)
        if server_errors:
            raise RuntimeError(f'stream server failure: {server_errors[0]}')
        problem = completion_error(state)
        check(problem is None, problem)
        reporter(f'INSTALLATION VERIFIED: ordered binding, write and readback '
                 f'evidence complete; write_frames={state.write_frames}/{FRAMES} '
                 f'readback_frames={state.readback_frames}/{FRAMES}')
        reporter(f'Raw ACM log: {log_path}')
        reporter('The phone should power off now. Do not retry stage 1.')
        return 0
    except KeyboardInterrupt:
        reporter('STOPPED BY OPERATOR: do not retry; keep this capture directory.')
        return 130
    except BaseException as exc:
        reporter(f'FAILED: {exc}')
        reporter('STOP: do not retry. If the installer booted, the write lease '
                 'will expire and the phone should power off; if it does not, '
                 'hold Power until it restarts.')
        reporter('Preserve this capture directory and require a fresh reviewed '
                 'approval before another attempt.')
        reporter(f'Capture directory: {run_dir}')
        return 1
    finally:
        if net is not None:
            net.close()
        if log_fd is not None:
            try:
                os.fsync(log_fd)
            except OSError:
                pass
            os.close(log_fd)
        if fd is not None:
            os.close(fd)
        if store is not None:
            try:
                store.close()
            except OSError:
                pass
        reporter.close()


if __name__ == '__main__':
    sys.exit(main())
