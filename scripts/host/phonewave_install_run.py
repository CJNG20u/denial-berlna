#!/usr/bin/env python3
"""Manual host-side installer supervisor for Motorola Edge (2021) berlna.

This script is host-only.  It validates the release package, starts the pinned
Phonewave stream server, configures the phone's USB NCM interface, opens the
raw USB ACM port, acknowledges thermal leases, prints write/readback progress
and thermal telemetry, and preserves the private raw capture.  It never invokes
adb/fastboot, writes the phone, retries, or changes the write window.
"""
from __future__ import annotations

import argparse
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

INSTALLER_SHA256 = 'f453cb2cdcc6ad769773c424d38474c556659bb56840b5774936c97a9f806128'
BOOT_A_SHA256 = 'f64135050b21bb5eae8311195be1320e79d4554a02b08f2bf6fd328968574882'
TABLE_PIN = '2d04dc799facc81d304d9624321768c2991b78384746c3baeb9b0280bfd64064'
WIRE_PIN = '51fba3485c6e64f8e81b0fa1c0a521b9fb99e64d2a4a8b411892d10669100efe'
WIRE_BYTES = 4838579242
FRAMES = (SIZE + CHUNK - 1) // CHUNK
USB_IDS = ('1d6b', '0104')
USB_NET_DRIVERS = {'cdc_ncm', 'cdc_ether', 'rndis_host', 'usbnet'}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def verify_package(package: Path) -> Path:
    check(package.is_dir() and not package.is_symlink(), f'package directory missing: {package}')
    for name, expected in (('installer.img', INSTALLER_SHA256),
                           ('boot_a.img', BOOT_A_SHA256)):
        path = package / name
        info = path.lstat() if path.exists() else None
        check(info is not None and path.is_file() and not path.is_symlink(),
              f'missing or invalid package file: {name}')
        got = sha256_file(path)
        check(got == expected,
              f'{name} SHA-256 mismatch: got {got}, expected {expected}')
    store = package / 'userdata.ext4'
    info = store.lstat() if store.exists() else None
    check(info is not None and store.is_file() and not store.is_symlink(),
          'missing or invalid package file: userdata.ext4')
    check(info.st_size == SIZE,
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
    """Capture subclass that reports validated progress and thermal samples."""

    def __init__(self, reporter: Reporter):
        super().__init__()
        self.reporter = reporter
        self.phase = None
        self.last_progress = 0.0
        self.last_thermal = 0.0
        self.seen_binding = False
        self.seen_verified = False
        self.seen_complete = False
        self.write_frames = 0
        self.readback_frames = 0

    def accept(self, line):
        ack = super().accept(line)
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
        if text.startswith(b'K '):
            match = re.match(rb'K \d+,\d+,\d+,[^;]+;(.*)', text)
            payload = match.group(1) if match else b''
            if b'P10 BINDING' in payload:
                self.seen_binding = True
                self.reporter('KERNEL: binding verified under lock')
            elif b'BERLNA-DIAG: INSTALL INIT' in payload:
                self.reporter('KERNEL: installer init started')
            elif b'P10 INSTALL progress bytes=' in payload:
                m = re.search(rb'P10 INSTALL progress bytes=(\d+)\s+frames=(\d+)', payload)
                if m:
                    frames = int(m.group(2))
                    self.write_frames = max(self.write_frames, frames)
                    self._progress('WRITE', int(m.group(1)), frames, now)
            elif b'P10 INSTALL readback bytes=' in payload:
                m = re.search(rb'P10 INSTALL readback bytes=(\d+)\s+frames=(\d+)', payload)
                if m:
                    frames = int(m.group(2))
                    self.readback_frames = max(self.readback_frames, frames)
                    self._progress('READBACK', int(m.group(1)), frames, now)
            elif b'P10 INSTALL verified' in payload:
                self.seen_verified = True
                self.reporter('KERNEL: P10 INSTALL verified')
            elif b'P10 INSTALL COMPLETE readback=verified' in payload:
                self.seen_complete = True
                self.reporter('KERNEL: P10 INSTALL COMPLETE readback=verified')
            return
        if text.startswith(b'LEASE '):
            match = re.fullmatch(rb'LEASE [0-9a-f]{16} (sample|finish)((?: [0-9]{1,5}){8})', text)
            if match:
                final = match.group(1) == b'finish'
                if final or now - self.last_thermal >= 5.0:
                    values = list(map(int, match.group(2).split()))
                    self.reporter(thermal_summary(values) + (' [final]' if final else ''))
                    self.last_thermal = now


def usb_identity(device: str) -> str:
    path = Path('/sys/class/tty') / Path(device).name / 'device'
    try:
        path = path.resolve()
    except OSError:
        return 'unknown'
    for _ in range(8):
        vid, pid = path / 'idVendor', path / 'idProduct'
        if vid.is_file() and pid.is_file():
            return f'{vid.read_text().strip()}:{pid.read_text().strip()}'
        path = path.parent
    return 'unknown'


def open_port(device: str) -> int:
    fd = os.open(device, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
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


def acm_candidates():
    found = []
    for device in sorted(glob.glob('/dev/ttyACM*')):
        ident = usb_identity(device)
        if ident in ('unknown', ':'.join(USB_IDS)):
            found.append((device, ident))
    return found


def sysfs_usb_ids(device_path: Path):
    try:
        path = device_path.resolve()
    except OSError:
        return None
    for _ in range(8):
        vid, pid = path / 'idVendor', path / 'idProduct'
        if vid.is_file() and pid.is_file():
            return vid.read_text().strip(), pid.read_text().strip()
        path = path.parent
    return None


def ncm_candidates(baseline):
    current = {p.name for p in Path('/sys/class/net').iterdir()}
    found = []
    for name in sorted(current - baseline):
        device = Path('/sys/class/net') / name / 'device'
        ids = sysfs_usb_ids(device)
        try:
            driver = (device / 'driver').resolve().name
        except OSError:
            driver = ''
        if ids == USB_IDS or (ids is None and driver in USB_NET_DRIVERS):
            found.append((name, driver))
    return found


def address_present(iface: str, bind: str) -> bool:
    ip = shutil.which('ip')
    if not ip:
        return False
    p = subprocess.run([ip, '-4', '-o', 'addr', 'show', 'dev', iface],
                       capture_output=True, text=True)
    return p.returncode == 0 and f' {bind}/' in p.stdout


def configure_ncm(iface: str, bind: str, reporter: Reporter) -> bool:
    ip = shutil.which('ip')
    check(ip is not None, 'host tool `ip` (iproute2) is not installed')
    commands = [
        [ip, 'link', 'set', 'dev', iface, 'up'],
        [ip, '-4', 'addr', 'replace', f'{bind}/24', 'dev', iface],
    ]
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0:
            continue
        error = (result.stderr or result.stdout).strip()
        if ('Operation not permitted' in error or 'Permission denied' in error or
                'not permitted' in error.lower()):
            reporter(f'HOST NETWORK permission denied for: {" ".join(command)}')
            reporter(f'Run in another terminal: sudo {shutil.which("ip")} '
                     f'{" ".join(command[1:])}')
            return False
        raise RuntimeError(f'host network setup failed: {" ".join(command)}: {error}')
    return True


def wait_for_devices(baseline, bind: str, reporter: Reporter, wait_seconds: int):
    fd = None
    acm = None
    iface = None
    configured = False
    manual_hint = False
    seen_errors = set()
    deadline = time.monotonic() + wait_seconds if wait_seconds > 0 else None
    while deadline is None or time.monotonic() < deadline:
        if fd is None:
            candidates = acm_candidates()
            if len(candidates) > 1:
                raise RuntimeError(
                    'multiple candidate USB ACM devices found: '
                    + ', '.join(device for device, _ in candidates)
                    + '; unplug unrelated serial devices and stop')
            if candidates:
                device, ident = candidates[0]
                try:
                    fd = open_port(device)
                    acm = device
                    reporter(f'USB ACM ready: {acm} usb={ident}')
                except OSError as exc:
                    key = (device, exc.errno)
                    if key not in seen_errors:
                        seen_errors.add(key)
                        if exc.errno == 13:
                            reporter(
                                f'PERMISSION denied opening {device}; check serial '
                                'permissions (for example dialout group) and retry')
                        else:
                            reporter(f'waiting for {device}: {exc}')
        if not configured:
            candidates = ncm_candidates(baseline)
            if len(candidates) > 1:
                raise RuntimeError(
                    'multiple new USB network interfaces found: '
                    + ', '.join(name for name, _ in candidates)
                    + '; unplug unrelated USB network devices and stop')
            if candidates:
                name, driver = candidates[0]
                if iface != name:
                    iface = name
                    manual_hint = False
                    reporter(f'USB NCM ready: {iface} driver={driver or "unknown"}')
                if configure_ncm(iface, bind, reporter):
                    configured = True
                    reporter(f'HOST NETWORK ready: {bind}/24 on {iface}')
                elif address_present(iface, bind):
                    configured = True
                    reporter(f'HOST NETWORK ready: {bind}/24 on {iface}')
                elif not manual_hint:
                    manual_hint = True
        if fd is not None and configured:
            return fd, acm, iface
        time.sleep(0.05)
    raise RuntimeError(
        f'timed out after {wait_seconds}s waiting for installer USB NCM/ACM; '
        'verify manual fastboot boot and USB cable, then restart cleanly')


def main(argv=None) -> int:
    os.umask(0o077)
    parser = argparse.ArgumentParser(
        description='Host-side Phonewave installer proxy/monitor for berlna')
    parser.add_argument('package', nargs='?', type=Path,
                        help='release directory containing installer.img, '
                             'boot_a.img, userdata.ext4 and host modules')
    parser.add_argument('--capture-dir', type=Path,
                        help='optional parent directory for private capture')
    parser.add_argument('--bind', default='172.16.42.2',
                        help='host NCM address (default 172.16.42.2)')
    parser.add_argument('--port', type=int, default=8080,
                        help='stream port (default 8080)')
    parser.add_argument('--wait-seconds', type=int, default=900,
                        help='seconds to wait for the phone (0 means no timeout)')
    parser.add_argument('--check-only', action='store_true',
                        help='validate package and store pins, then exit')
    args = parser.parse_args(argv)
    package = args.package or Path(__file__).resolve().parent
    package = package.resolve()
    capture_base = args.capture_dir
    if capture_base is None:
        capture_base = package.parent / 'install-runs'
    capture_base.mkdir(parents=True, exist_ok=True, mode=0o700)
    run_dir = Path(tempfile.mkdtemp(
        prefix='stage1-' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-',
        dir=capture_base))
    os.chmod(run_dir, 0o700)
    reporter = Reporter(run_dir)
    reporter(f'Package: {package}')
    reporter(f'Private capture: {run_dir}')
    fd = None
    log_fd = None
    store = None
    started = False
    try:
        store_path = verify_package(package)
        reporter('Package installer.img and boot_a.img SHA-256 verified')
        standalone_install.TABLE_PIN = TABLE_PIN
        standalone_install.WIRE_PIN = WIRE_PIN
        standalone_install.WIRE_BYTES = WIRE_BYTES
        reporter('Validating userdata.ext4 table and authenticated wire pins ...')
        store = standalone_install.Store(store_path)
        reporter(f'PASS userdata stream pins: bytes={store.wire_bytes}')
        if args.check_only:
            reporter('CHECK OK; no network or device operation performed')
            return 0
        ready = threading.Event()
        server_errors = []

        def serve():
            try:
                standalone_install.server(
                    package, args.bind, args.port, False,
                    freebind=True, ready=ready, store=store)
            except BaseException as exc:
                server_errors.append(exc)
                ready.set()

        threading.Thread(target=serve, daemon=True).start()
        if not ready.wait(30):
            raise RuntimeError('stream server did not become ready within 30 seconds')
        if server_errors:
            raise RuntimeError(f'stream server failed: {server_errors[0]}')
        reporter(f'STREAM SERVER READY on {args.bind}:{args.port}')
        reporter('HOST READY - now enter bootloader manually and run in another terminal:')
        reporter(f'  fastboot devices')
        reporter(f'  fastboot boot "{package / "installer.img"}"')
        reporter('Waiting for installer USB NCM and ACM (do not run fastboot boot twice) ...')
        baseline = {p.name for p in Path('/sys/class/net').iterdir()}
        fd, acm, iface = wait_for_devices(
            baseline, args.bind, reporter, args.wait_seconds)
        reporter(f'Installer connected: ACM={acm} NCM={iface} address={args.bind}/24')
        reporter('Thermal limits: board<=45000 raw (43.945C), battery<40C, '
                 'PM7325==37000, GPU<55C; critical trip=60000 remains active')
        reporter('Starting continuous supervised stream acknowledgement ...')
        started = True
        log_path = run_dir / 'acm.log'
        log_fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        state = ReportingCapture(reporter)
        monitor.supervise(fd, log_fd, state)
        check(state.done, 'monitor ended without verified completion')
        check(state.seen_complete or state.final,
              'monitor completed without final completion evidence')
        reporter(f'INSTALLATION VERIFIED: write accepted and full readback verified; '
                 f'write_frames={state.write_frames}/{FRAMES} '
                 f'readback_frames={state.readback_frames}/{FRAMES}')
        reporter(f'Raw ACM log: {log_path}')
        reporter('The phone should power off now. Do not retry stage 1.')
        return 0
    except KeyboardInterrupt:
        reporter('STOPPED BY OPERATOR: do not retry; keep this capture directory.')
        return 130
    except BaseException as exc:
        reporter(f'FAILED: {exc}')
        if started:
            reporter('STOP: do not retry. The lease will expire and the phone should '
                     'power off; if it does not, hold Power until it restarts.')
        else:
            reporter('STOP: do not retry. No write window was started by this host '
                     'script; check the error above and the phone state.')
        reporter(f'Preserve this capture directory: {run_dir}')
        return 1
    finally:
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
