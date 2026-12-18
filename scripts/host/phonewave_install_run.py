#!/usr/bin/env python3
"""Manual host-side installer supervisor for Motorola Edge (2021) berlna.

This script is host-only. It validates the release manifest and pinned store,
preauthorizes host network configuration, opens the raw USB ACM port, starts
supervision immediately, configures the new USB NCM interface and starts the
authenticated stream server on that interface, reports progress/thermal
telemetry, requires complete ordered installation evidence, and preserves
private logs. It never invokes adb/fastboot, writes the phone, retries, or
changes the device-side write window.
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
import socket
import struct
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
COMMAND_TIMEOUT = 2.0
NCM_WAIT_SECONDS = 30
NM_TIMEOUT = 5.0
PERMISSION_GRACE = 5.0
SIOCGIFADDR = 0x8915

INSTALLER_SHA256 = 'f453cb2cdcc6ad769773c424d38474c556659bb56840b5774936c97a9f806128'
BOOT_A_SHA256 = 'ae09ebe1cfb5923ac7681004329c05f3462a11daf31200c42988d5974cecc32f'
USERDATA_SHA256 = 'fe8caf88f7357e25ce88a4688ca7cd5da0dd22b8c9cba0ef67f2d4d102286166'
TABLE_PIN = '2d04dc799facc81d304d9624321768c2991b78384746c3baeb9b0280bfd64064'
WIRE_PIN = '51fba3485c6e64f8e81b0fa1c0a521b9fb99e64d2a4a8b411892d10669100efe'
WIRE_BYTES = 4838579242
FRAMES = (SIZE + CHUNK - 1) // CHUNK
USB_IDS = ('1d6b', '0104')
UBOOT_USB_IDS = ('18d1', '4ee0')
USB_NET_DRIVERS = {'cdc_ncm', 'cdc_ether', 'rndis_host', 'usbnet'}
BINDING_TEXT = b'P10 BINDING six LUNs GPT and userdata handle verified under lock'
BINDING_RECORD = re.compile(
    rb'6 LUNs 77 partitions installer-binding dual-GPT match '
    rb'userdata_offset=15989735424\\x0a' + re.escape(BINDING_TEXT))
PROGRESS_FRAMES = re.compile(rb'P10 INSTALL progress bytes=([0-9]+) frames=([0-9]+)')
PROGRESS_REQUESTS = re.compile(rb'P10 INSTALL progress bytes=([0-9]+) requests=([0-9]+)')
READBACK_FRAMES = re.compile(rb'P10 INSTALL readback bytes=([0-9]+) frames=([0-9]+)')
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
        self.lock = threading.Lock()
        self.failed = False

    def __call__(self, message: str):
        line = f"{time.strftime('%H:%M:%S', time.gmtime())} {message}"
        with self.lock:
            try:
                print(line, flush=True)
                self.file.write(line + '\n')
                self.file.flush()
            except BaseException:
                self.failed = True
                raise

    def close(self):
        with self.lock:
            try:
                self.file.close()
            except BaseException:
                self.failed = True
                raise


def stderr_fallback(message: str):
    line = f"{time.strftime('%H:%M:%S', time.gmtime())} {message}"
    try:
        print(line, file=sys.stderr, flush=True)
    except BaseException:
        pass


def safe_report(reporter, message: str):
    if reporter is not None and not getattr(reporter, 'failed', False):
        try:
            reporter(message)
            return
        except BaseException:
            pass
    stderr_fallback(message)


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
        self.kernel_write_bytes = 0
        self.kernel_requests = 0
        self.readback_frames = 0
        self.readback_bytes = 0

    def accept(self, line):
        text = line.rstrip(b'\r\n')
        if text.startswith((b'P10 STOP', b'DENIAL STOP')):
            raise ValueError(
                'installer supervision refused: phone installer stopped with '
                f'{text.decode("ascii", "replace")!r} after '
                f'write_frames={self.write_frames}/{FRAMES} '
                f'readback_frames={self.readback_frames}/{FRAMES}')
        try:
            ack = super().accept(line)
        except ValueError as exc:
            raise ValueError(f'{exc} at line {bytes(line[:240])!r}') from exc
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
            markers = (
                b'P10 BINDING', b'BERLNA-DIAG: INSTALL INIT',
                b'P10 INSTALL progress', b'P10 INSTALL readback',
                b'P10 INSTALL verified', b'P10 INSTALL COMPLETE',
            )
            present = tuple(m for m in markers if m in payload)
            check(len(present) <= 1,
                  f'conflicting installer records in one payload: {payload!r}')
            if present == (b'P10 BINDING',):
                check(BINDING_RECORD.fullmatch(payload) is not None,
                      f'malformed binding record: {payload!r}')
                check(len(self.samples) >= 1 and not self.final,
                      'binding record before initial sample lease')
                check(not self.seen_binding, 'duplicate binding record')
                self.seen_binding = True
                self.reporter('KERNEL: binding verified under lock')
            elif present == (b'BERLNA-DIAG: INSTALL INIT',):
                check(payload == b'BERLNA-DIAG: INSTALL INIT',
                      f'malformed installer init marker: {payload!r}')
                self.reporter('KERNEL: installer init started')
            elif present == (b'P10 INSTALL progress',):
                match = PROGRESS_FRAMES.fullmatch(payload)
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
                    check(frames > self.write_frames and nbytes > self.write_bytes,
                          'non-increasing write progress')
                    self.write_frames, self.write_bytes = frames, nbytes
                    self._progress('WRITE', nbytes, frames, now)
                else:
                    coarse = PROGRESS_REQUESTS.fullmatch(payload)
                    check(coarse is not None,
                          f'malformed installer progress record: {payload!r}')
                    nbytes, requests = int(coarse.group(1)), int(coarse.group(2))
                    boundary = 256 << 20
                    maximum = 4 << 20
                    check(self.seen_binding and not self.readback_started and
                          nbytes % 4096 == 0 and boundary <= nbytes <= SIZE and
                          nbytes % boundary < maximum and
                          requests * 4096 <= nbytes <= requests * maximum,
                          f'invalid coarse kernel progress record: {payload!r}')
                    boundary_index = nbytes // boundary
                    previous_bytes = self.kernel_write_bytes
                    previous_requests = self.kernel_requests
                    if previous_requests == 0:
                        check(boundary_index == 1,
                              'first coarse kernel progress did not cross the first boundary')
                    else:
                        prev_boundary = previous_bytes // boundary
                        check(boundary_index == prev_boundary + 1,
                              'coarse kernel progress skipped a boundary')
                    delta_bytes = nbytes - previous_bytes
                    delta_requests = requests - previous_requests
                    check(delta_requests > 0 and
                          delta_requests * 4096 <= delta_bytes <=
                          delta_requests * maximum,
                          'impossible coarse kernel progress transition')
                    crossing = boundary_index * boundary
                    check(previous_bytes + (delta_requests - 1) * 4096 < crossing,
                          'coarse boundary already reached before final request')
                    self.kernel_write_bytes = nbytes
                    self.kernel_requests = requests
            elif present == (b'P10 INSTALL readback',):
                match = READBACK_FRAMES.fullmatch(payload)
                check(match is not None,
                      f'malformed installer readback record: {payload!r}')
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
                check(frames > self.readback_frames and
                      nbytes > self.readback_bytes,
                      'non-increasing readback progress')
                self.readback_frames, self.readback_bytes = frames, nbytes
                self._progress('READBACK', nbytes, frames, now)
            elif present == (b'P10 INSTALL verified',):
                self.seen_verified = True
                self.reporter('KERNEL: P10 INSTALL verified (informational)')
            elif present == (b'P10 INSTALL COMPLETE',):
                check(payload == COMPLETE_TEXT,
                      f'malformed completion kernel record: {payload!r}')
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


def final_success_problem(state, ncm_state, server_errors, server_status):
    if ncm_state.get('error') is not None:
        return f'STOP: NCM/server setup failed: {ncm_state["error"]}'
    if not ncm_state.get('ready'):
        return 'STOP: installer USB NCM was not configured'
    if server_errors:
        return f'STOP: stream server failure: {server_errors[0]}'
    problem = completion_error(state)
    if problem is not None:
        return problem
    if not (server_status.get('table_complete') and
            server_status.get('stream_complete')):
        return 'STOP: stream server did not affirm ordered table and stream completion'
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


def other_fd_holders(device: str):
    target = os.path.realpath(device)
    me = os.getpid()
    holders = []
    for fd_dir in Path('/proc').glob('[0-9]*/fd'):
        try:
            pid = int(fd_dir.parent.name)
        except ValueError:
            continue
        if pid == me:
            continue
        try:
            names = list(fd_dir.iterdir())
        except OSError:
            continue
        for name in names:
            try:
                link = os.readlink(name)
                if os.path.realpath(link) == target:
                    holders.append(pid)
                    break
            except OSError:
                continue
    return sorted(set(holders))


def open_port(device: str, expected_parent: Path) -> int:
    parent, ids = usb_parent(Path('/sys/class/tty') / Path(device).name / 'device')
    check(ids == USB_IDS and parent == expected_parent,
          f'{device} USB identity changed before open')
    holders = other_fd_holders(device)
    check(not holders,
          f'exclusive ACM ownership unavailable: already open by pid(s) {holders}')
    before = os.stat(device)
    fd = os.open(device, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        after = os.stat(device)
        fst = os.fstat(fd)
        check(after.st_rdev == before.st_rdev == fst.st_rdev and
              after.st_ino == before.st_ino,
              f'{device} node changed during open')
        fcntl.ioctl(fd, termios.TIOCEXCL, 0)
        holders = other_fd_holders(device)
        check(not holders,
              'exclusive ACM ownership unavailable after TIOCEXCL: '
              f'competing pid(s) {holders}')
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


def acm_scan(baseline, devices=None, lookup=usb_parent, disappearing=()):
    if devices is None:
        devices = sorted(glob.glob('/dev/ttyACM*'))
    linux = []
    uboot = []
    for device in devices:
        name = Path(device).name
        if name in baseline:
            continue
        parent, ids = lookup(Path('/sys/class/tty') / name / 'device')
        if ids == USB_IDS:
            linux.append((device, parent))
        elif ids == UBOOT_USB_IDS:
            uboot.append((device, parent))
        elif ids is None and name in disappearing:
            # sysfs can vanish just before the /dev node during U-Boot
            # teardown; that is the expected disconnect race, not a new device.
            continue
        else:
            check(False,
                  f'STOP: unexpected new ACM device {device}: usb={ids or "unknown"}')
    check(len(linux) <= 1,
          'STOP: multiple new installer ACM devices found: '
          + ', '.join(device for device, _ in linux))
    check(len(uboot) <= 1,
          'STOP: multiple new U-Boot intermediate ACM devices found: '
          + ', '.join(device for device, _ in uboot))
    return linux, uboot


def acm_candidates(baseline, devices=None, lookup=usb_parent, allow_uboot=True):
    found, uboot = acm_scan(baseline, devices, lookup)
    if uboot and not allow_uboot:
        device, _ = uboot[0]
        check(False,
              f'STOP: unexpected new ACM device {device}: '
              f'usb={":".join(UBOOT_USB_IDS)}')
    return found


def check_baselines(baseline_acm, baseline_net, lookup=usb_parent):
    for name in sorted(baseline_acm):
        _, ids = lookup(Path('/sys/class/tty') / name / 'device')
        check(ids not in (USB_IDS, UBOOT_USB_IDS),
              f'STOP: pre-existing installer/U-Boot ACM device {name}; '
              'do not retry this attempt')
    for name in sorted(baseline_net):
        _, ids = lookup(Path('/sys/class/net') / name / 'device')
        check(ids != USB_IDS,
              f'STOP: pre-existing installer NCM interface {name}; do not retry this attempt')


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
            check(driver == 'cdc_ncm',
                  f'STOP: unexpected USB network function {name}: driver={driver or "unknown"}')
            found.append((name, parent))
        else:
            raise RuntimeError(
                f'STOP: unexpected new network interface {name}: '
                f'usb={ids or "unknown"} driver={driver or "unknown"}')
    check(len(found) <= 1,
          'STOP: multiple new installer NCM interfaces found: '
          + ', '.join(name for name, _ in found))
    return found


def validate_selected_candidates(acm, acm_parent, iface, ncm_parent,
                                 baseline_acm, baseline_net,
                                 acm_devices=None, ncm_current=None,
                                 lookup=usb_parent, driver_lookup=None):
    acms = acm_candidates(baseline_acm, acm_devices, lookup,
                          allow_uboot=False)
    check(acms == [(acm, acm_parent)],
          f'STOP: installer ACM candidate set changed: {acms!r}')
    ncms = ncm_candidates(baseline_net, ncm_current, lookup, driver_lookup)
    check(ncms == [(iface, ncm_parent)],
          f'STOP: installer NCM candidate set changed: {ncms!r}')
    check(acm_parent == ncm_parent,
          'STOP: installer ACM and NCM do not share the same new USB device')


class HostNetwork:
    """Preauthorized, bounded host-only ip commands for the isolated NCM interface."""

    def __init__(self, reporter: Reporter):
        self.reporter = reporter
        self.ip = shutil.which('ip')
        check(self.ip is not None, 'STOP: host tool `ip` (iproute2) is not installed')
        self.prefix = []
        self.sudo = None
        self.stop_event = threading.Event()
        self.failed = None

    def prepare(self):
        if os.geteuid() != 0:
            self.sudo = shutil.which('sudo')
            check(self.sudo is not None,
                  'STOP: root or sudo is required to configure the host NCM interface')
            self.reporter('Requesting sudo authorization now, before phone boot, '
                          'for host-only NCM address configuration ...')
            try:
                result = subprocess.run([self.sudo, '-v'], timeout=120)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    'STOP: sudo authorization timed out before phone boot') from exc
            except OSError as exc:
                raise RuntimeError(f'STOP: cannot run sudo: {exc}') from exc
            check(result.returncode == 0,
                  'STOP: sudo authorization failed; run as root or with working sudo')
            self.prefix = [self.sudo, '-n']
            pre = self.run([self.ip, '-4', 'addr', 'show', 'dev', 'lo'], timeout=10)
            check(pre.returncode == 0,
                  'STOP: sudo -n ip preflight failed before phone boot')
            threading.Thread(target=self._keepalive, daemon=True).start()
        pre = self.run([self.ip, '-4', 'addr', 'show', 'dev', 'lo'], timeout=10)
        check(pre.returncode == 0, 'STOP: host `ip` preflight failed')
        addresses = self.run([self.ip, '-4', '-o', 'addr', 'show'], timeout=10)
        check(addresses.returncode == 0,
              f'STOP: cannot inspect host IPv4 addresses: {addresses.stderr.strip()}')
        check(f' {BIND}/' not in addresses.stdout,
              f'STOP: {BIND} is already assigned on the host; do not retry this attempt')
        self.nmcli = network_manager_cli(self)
        if self.nmcli:
            self.reporter('NetworkManager is running: the installer NCM interface '
                          'will be set unmanaged (runtime only) before addressing')

    nmcli = None
    nmcli_path = None
    env = '/usr/bin/env'

    def _keepalive(self):
        if self.sudo is None:
            return
        while not self.stop_event.is_set():
            try:
                result = subprocess.run(
                    [self.sudo, '-n', '-v'], timeout=5,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if result.returncode != 0:
                    self.failed = 'STOP: sudo authorization expired during wait'
                    return
            except BaseException:
                self.failed = 'STOP: sudo keepalive failed during wait'
                return
            self.stop_event.wait(60)

    def check_alive(self):
        if self.failed:
            raise RuntimeError(self.failed)

    def run(self, args, timeout=COMMAND_TIMEOUT):
        self.check_alive()
        try:
            return subprocess.run(self.prefix + args, capture_output=True,
                                  text=True, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            self.failed = f'STOP: host command timed out after {timeout}s: {" ".join(args)}'
            raise RuntimeError(self.failed) from exc
        except OSError as exc:
            self.failed = f'STOP: host command failed: {" ".join(args)}: {exc}'
            raise RuntimeError(self.failed) from exc

    def close(self):
        self.stop_event.set()


def nm_process_running(proc=Path('/proc')) -> bool:
    for comm in proc.glob('[0-9]*/comm'):
        try:
            if comm.read_text().strip() == 'NetworkManager':
                return True
        except OSError:
            continue
    return False


def nm_cmd(net, *args):
    return [net.env, 'LC_ALL=C', net.nmcli_path, *args]


def network_manager_cli(net, process_running=nm_process_running):
    """Return nmcli when NetworkManager is running, else None; fail closed.

    NetworkManager auto-activates a DHCP profile on every new Ethernet device
    and flushes its IPv4 addresses when DHCP times out (45 s). That removed
    172.16.42.2 mid-stream and stalled the 2026-12-18T22:22Z attempt."""
    running = process_running()
    net.nmcli_path = shutil.which('nmcli')
    net.env = shutil.which('env') or '/usr/bin/env'
    if net.nmcli_path is None:
        check(not running and not Path('/run/NetworkManager').exists(),
              'STOP: NetworkManager appears to run but nmcli is missing; it would '
              'flush the installer NCM address after its DHCP timeout')
        return None
    result = net.run(nm_cmd(net, '-t', '-f', 'RUNNING', 'general'), timeout=NM_TIMEOUT)
    state = (result.stdout or '').strip()
    if result.returncode == 0 and state == 'running':
        return net.nmcli_path
    check(not running,
          'STOP: NetworkManager process is running but its state could not be '
          f'confirmed (rc={result.returncode} out={state!r} '
          f'err={(result.stderr or "").strip()!r})')
    return None


def release_from_network_manager(iface: str, net: HostNetwork, reporter: Reporter,
                                 sleep=time.sleep):
    if not net.nmcli:
        return
    result = net.run(nm_cmd(net, 'device', 'set', iface, 'managed', 'no'),
                     timeout=NM_TIMEOUT)
    if result.returncode != 0:
        raise RuntimeError(
            f'STOP: could not set {iface} unmanaged in NetworkManager: '
            f'{(result.stderr or result.stdout).strip()}')
    deadline = time.monotonic() + NM_TIMEOUT
    state = ''
    while True:
        result = net.run(nm_cmd(net, '-g', 'GENERAL.STATE', 'device', 'show', iface),
                         timeout=NM_TIMEOUT)
        state = (result.stdout or '').strip()
        # NM_DEVICE_STATE_UNMANAGED == 10; numeric, locale independent.
        if result.returncode == 0 and re.fullmatch(r'10(?: \(.*\))?', state):
            break
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f'STOP: NetworkManager still manages {iface} (state={state!r}); '
                'it would flush the installer address after its DHCP timeout')
        sleep(0.1)
    reporter(f'HOST NETWORK: {iface} released from NetworkManager (state={state})')


def iface_ipv4(iface: str):
    """Primary IPv4 address of iface, or None. No subprocess, cheap per ACK."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            res = fcntl.ioctl(sock.fileno(), SIOCGIFADDR,
                              struct.pack('256s', iface.encode()[:15]))
        except OSError:
            return None
    return socket.inet_ntoa(res[20:24])


def configure_ncm(iface: str, net: HostNetwork, reporter: Reporter):
    net.check_alive()
    reporter('Configuring host NCM interface before starting stream server ...')
    release_from_network_manager(iface, net, reporter)
    for args in (
        [net.ip, 'link', 'set', 'dev', iface, 'up'],
        [net.ip, '-4', 'addr', 'replace', f'{BIND}/24', 'dev', iface],
    ):
        result = net.run(args)
        if result.returncode != 0:
            error = (result.stderr or result.stdout).strip()
            raise RuntimeError(f'STOP: host network setup failed: {" ".join(args)}: {error}')
        net.check_alive()
    result = net.run([net.ip, '-4', '-o', 'addr', 'show', 'dev', iface])
    check(result.returncode == 0 and f' {BIND}/' in result.stdout,
          f'STOP: host network setup did not assign {BIND}/24 on {iface}')
    reporter(f'HOST NETWORK ready: {BIND}/24 on {iface}')


def wait_for_acm(baseline_acm, reporter: Reporter, wait_seconds: int,
                 lookup=usb_parent, devices_fn=None, opener=open_port, net=None):
    deadline = time.monotonic() + wait_seconds if wait_seconds > 0 else None
    seen_errors = set()
    denied_since = {}
    intermediate = None
    intermediate_gone = False
    intermediate_names = set()
    while deadline is None or time.monotonic() < deadline:
        if net is not None:
            net.check_alive()
        if devices_fn is None:
            linux, uboot = acm_scan(
                baseline_acm, lookup=lookup, disappearing=intermediate_names)
        else:
            linux, uboot = acm_scan(
                baseline_acm, devices_fn(), lookup=lookup,
                disappearing=intermediate_names)
        if uboot:
            device, parent = uboot[0]
            intermediate_names.add(Path(device).name)
            if intermediate != (device, parent):
                reporter('Expected intermediate U-Boot USB ACM: '
                         f'{acm_label(device, UBOOT_USB_IDS)}; not opening it, '
                         'waiting for disconnection ...')
                intermediate = (device, parent)
            intermediate_gone = False
        else:
            if intermediate is not None and not intermediate_gone:
                reporter('Intermediate U-Boot USB ACM disconnected; '
                         'waiting for Linux installer USB ACM ...')
                intermediate_gone = True
            if linux:
                device, parent = linux[0]
                try:
                    fd = opener(device, parent)
                    reporter(f'USB ACM ready: {acm_label(device)}')
                    return fd, device, parent
                except OSError as exc:
                    if exc.errno in (13, 1):
                        # devtmpfs creates the node root-only; udev applies the
                        # uucp group moments later. Only a persistent denial is fatal.
                        first = denied_since.setdefault(device, time.monotonic())
                        if time.monotonic() - first >= PERMISSION_GRACE:
                            raise RuntimeError(
                                f'STOP: permission denied opening {device} for '
                                f'{PERMISSION_GRACE:.0f}s: {exc}. Check that this '
                                'user is in the serial-device group (uucp/dialout). '
                                'Do not retry this attempt; preserve logs.') from exc
                    key = (device, exc.errno)
                    if key not in seen_errors:
                        seen_errors.add(key)
                        reporter(f'waiting for {device}: {exc}')
        time.sleep(0.02 if devices_fn is None else 0)
    raise RuntimeError(
        f'STOP: timed out after {wait_seconds}s waiting for installer USB ACM. '
        'Do not retry this attempt; preserve logs.')


def acm_label(device: str, ids=USB_IDS) -> str:
    return f'{device} usb={":".join(ids)}'


def make_revalidate(fd, acm, acm_parent, baseline_acm, baseline_net,
                    ncm_state, net, server_errors, server_holder):
    def revalidate():
        net.check_alive()
        if server_errors:
            raise ValueError(f'STOP: stream server failure: {server_errors[0]}')
        if ncm_state.get('error') is not None:
            raise ValueError(f'STOP: NCM/server setup failed: {ncm_state["error"]}')
        check(Path(acm).exists(),
              f'STOP: installer ACM disappeared before acknowledgement: {acm}')
        parent, ids = usb_parent(Path('/sys/class/tty') / Path(acm).name / 'device')
        check(ids == USB_IDS and parent == acm_parent,
              'STOP: installer ACM USB identity changed before acknowledgement')
        stat_node = os.stat(acm)
        stat_fd = os.fstat(fd)
        check(stat_node.st_rdev == stat_fd.st_rdev,
              'STOP: installer ACM descriptor no longer matches the device')
        holders = other_fd_holders(acm)
        check(not holders,
              'STOP: competing ACM descriptor holder(s) during supervision: '
              f'{holders}')
        iface = ncm_state.get('iface')
        if iface is None:
            ncms = ncm_candidates(baseline_net)
            check(not ncms or (len(ncms) == 1 and ncms[0][1] == acm_parent),
                  'STOP: installer NCM candidate does not match the ACM USB device')
            acms = acm_candidates(baseline_acm, allow_uboot=False)
            check(acms == [(acm, acm_parent)],
                  f'STOP: installer ACM candidate set changed: {acms!r}')
        else:
            validate_selected_candidates(
                acm, acm_parent, iface, ncm_state.get('parent'),
                baseline_acm, baseline_net)
            check(Path('/sys/class/net', iface).exists(),
                  f'STOP: installer NCM interface disappeared: {iface}')
        if ncm_state.get('ready'):
            address = iface_ipv4(iface)
            check(address == BIND,
                  f'STOP: host address {BIND} was removed from {iface} '
                  f'(now {address}); another host network service reconfigured '
                  'the installer interface and the stream cannot continue')
            thread = server_holder.get('thread')
            check(thread is not None and thread.is_alive(),
                  'STOP: stream server stopped unexpectedly')
        # Asynchronous failures may be published during the checks above.
        net.check_alive()
        if server_errors:
            raise ValueError(f'STOP: stream server failure: {server_errors[0]}')
        if ncm_state.get('error') is not None:
            raise ValueError(f'STOP: NCM/server setup failed: {ncm_state["error"]}')
    return revalidate


def start_stream_server(package, store, iface, reporter, server_errors,
                        server_status, server_holder):
    ready = threading.Event()

    def serve():
        try:
            standalone_install.server(
                package, BIND, PORT, False, freebind=False, ready=ready,
                store=store, allowed_client=DEVICE_PEER, single_shot=True,
                error=server_errors.append, status=server_status,
                interface=iface)
        except BaseException as exc:
            server_errors.append(exc)
            ready.set()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    if not ready.wait(5):
        raise RuntimeError('STOP: stream server did not become ready within 5s')
    if server_errors:
        raise RuntimeError(f'STOP: stream server failed: {server_errors[0]}')
    server_holder['thread'] = thread
    reporter(f'STREAM SERVER READY on {BIND}:{PORT} interface={iface} '
             f'peer={DEVICE_PEER} single-shot')
    return thread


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
    run_dir = None
    reporter = None
    fd = log_fd = None
    store = None
    net = None
    ncm_stop = threading.Event()
    server_errors = []
    ncm_state = {'ready': False, 'iface': None, 'parent': None, 'error': None}
    try:
        capture_base.mkdir(parents=True, exist_ok=True, mode=0o700)
        run_dir = Path(tempfile.mkdtemp(
            prefix='stage1-' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-',
            dir=capture_base))
        os.chmod(run_dir, 0o700)
        reporter = Reporter(run_dir)
        reporter(f'Package: {package}')
        reporter(f'Private capture: {run_dir}')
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
        reporter('HOST READY - now enter bootloader manually and run in another terminal:')
        reporter('  fastboot devices')
        reporter('  fastboot getvar product')
        reporter('  fastboot getvar current-slot')
        reporter('Only after one device, product=berlna, current-slot=a and your '
                 'separate written approval, run:')
        reporter(f'  fastboot boot "{package / "installer.img"}"')
        reporter('Waiting for the new installer USB ACM device ...')
        fd, acm, acm_parent = wait_for_acm(
            baseline_acm, reporter, args.wait_seconds, net=net)
        server_status = {}
        server_holder = {}

        def ncm_worker():
            deadline = time.monotonic() + (
                min(args.wait_seconds, NCM_WAIT_SECONDS) if args.wait_seconds > 0
                else NCM_WAIT_SECONDS)
            try:
                while not ncm_stop.is_set():
                    net.check_alive()
                    if server_errors:
                        raise RuntimeError(f'STOP: stream server failed: {server_errors[0]}')
                    candidates = ncm_candidates(baseline_net)
                    if candidates:
                        iface, parent = candidates[0]
                        validate_selected_candidates(
                            acm, acm_parent, iface, parent,
                            baseline_acm, baseline_net)
                        configure_ncm(iface, net, reporter)
                        validate_selected_candidates(
                            acm, acm_parent, iface, parent,
                            baseline_acm, baseline_net)
                        start_stream_server(
                            package, store, iface, reporter, server_errors,
                            server_status, server_holder)
                        ncm_state.update(ready=True, iface=iface, parent=parent)
                        return
                    if time.monotonic() >= deadline:
                        raise RuntimeError(
                            'STOP: timed out waiting for installer USB NCM. '
                            'Do not retry this attempt; preserve logs.')
                    time.sleep(0.02)
            except BaseException as exc:
                ncm_state['error'] = exc
                reporter(f'NCM/SERVER SETUP FAILED: {exc}')

        reporter(f'Installer ACM connected: {acm} address={BIND}/24 will be '
                 'configured on the new NCM interface')
        reporter('Thermal limits: board<=45000 raw (43.945C), battery<40C, '
                 'PM7325==37000, GPU<55C; critical trip=60000 remains active')
        reporter('Starting continuous supervised stream acknowledgement now ...')
        log_path = run_dir / 'acm.log'
        log_fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        state = ReportingCapture(reporter)
        revalidate = make_revalidate(
            fd, acm, acm_parent, baseline_acm, baseline_net,
            ncm_state, net, server_errors, server_holder)
        worker_started = {'value': False}

        def before_ack():
            revalidate()
            if not worker_started['value']:
                worker_started['value'] = True
                threading.Thread(target=ncm_worker, daemon=True).start()

        monitor.supervise(fd, log_fd, state, before_ack=before_ack)
        problem = final_success_problem(
            state, ncm_state, server_errors, server_status)
        check(problem is None, problem)
        reporter(f'INSTALLATION VERIFIED: ordered binding, write and readback '
                 f'evidence complete; write_frames={state.write_frames}/{FRAMES} '
                 f'readback_frames={state.readback_frames}/{FRAMES}')
        reporter(f'Raw ACM log: {log_path}')
        reporter('The phone should power off now. Do not retry stage 1.')
        return 0
    except KeyboardInterrupt:
        safe_report(reporter, 'STOPPED BY OPERATOR: do not retry. If the installer '
                    'booted, hold Power until it powers off or restarts; preserve logs '
                    'and require fresh reviewed approval before another attempt.')
        return 130
    except BaseException as exc:
        safe_report(reporter, f'FAILED: {exc}')
        for err in server_errors:
            safe_report(reporter, f'STREAM SERVER ERROR: {err}')
        if ncm_state.get('error') is not None:
            safe_report(reporter, f'NCM/SERVER SETUP ERROR: {ncm_state["error"]}')
        safe_report(reporter, 'STOP: do not retry this attempt. If the installer '
                    'booted, the write lease will expire and the phone should power '
                    'off; if it does not, hold Power until it restarts.')
        safe_report(reporter, 'Preserve this capture directory and require fresh '
                    'reviewed approval before another attempt.')
        safe_report(reporter, f'Capture directory: {run_dir}')
        return 1
    finally:
        ncm_stop.set()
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
        if reporter is not None:
            try:
                reporter.close()
            except BaseException:
                safe_report(reporter, 'WARNING: private run.log close failed')


if __name__ == '__main__':
    sys.exit(main())
