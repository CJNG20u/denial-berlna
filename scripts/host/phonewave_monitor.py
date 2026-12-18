#!/usr/bin/env python3
"""Stage the isolated #24 monitor adapted for the Phonewave rescue path.

The boot image is unchanged from the review candidate. This host bundle pins
the same monitor, classifier and ACM logger, keeps the base thermal/gpu/mapping
checks, and replaces the monitor loop with a bounded rescue qualification:
  - actual shell readiness is established by the fixed probe output;
  - four read-only fastboot getvar queries run from a bounded worker; identity
    is established first by denial-install=yes, then product, userdata size and
    max-download-size are validated;
  - owner visual confirmation is a fresh SCREEN-OK file written after handoff;
  - the three-second observation window begins at actual shell readiness while
    queries run concurrently, and all evidence is required before return;
  - the single expected ext4 probe failure may arrive before or after the probe;
  - any other storage/filesystem change, poweroff request, duplicate/late event
    or incomplete evidence aborts and returns through the verified shell.
"""
import hashlib
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
PINS = {
    'monitor.py': 'cea79e13ad50c7b6130346d86e5d6c494f465986e1111865ea092a88b3a4d77e',
    'phase9_events.py': 'e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708',
    'acm-log.py': '2cd8675ab48e799b9f775d7fabd25fd2b434e02498bf877f000a7c41a1bc2d61',
}

TAIL = r"""# Phonewave rescue qualification constants and helpers.
EXPECTED_QUERIES = (
    ('denial-install', 'yes'),
    ('product', 'Motorola Edge (2021)'),
    ('partition-size:userdata', '0x37446fb000'),
    ('max-download-size', '0x40000000'),
)
OWNER_TOKEN = 'SCREEN-OK'
QUERY_TIMEOUT = 0.75
QUERY_RETRY = 0.10
SHELL_RESPONSE_TIMEOUT = 4.0
OBSERVATION_SECONDS = 3.0
TIME_TOLERANCE = 0.05
EXT4_PROBE = (r'\[[^]]+\] (?:~ # )?K\[ *[0-9]+\.[0-9]{6}\] '
              r"<3> EXT4-fs \((sd[a-f])27\): VFS: Can't find ext4 filesystem")
EXT4_MSG = r"<3> EXT4-fs \((sd[a-f])27\): VFS: Can't find ext4 filesystem"
FAULT_PHONE = re.compile(FAULT.pattern + r'|BERLNA-DIAG: POWEROFF-REQUEST|HARDWARE PROTECTION', re.I)


def lstat_regular(path, limit=1024):
    try:
        info = path.lstat()
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        return None
    return info


def check_owner(root, state, expected_mtime=None):
    path = root / 'owner.ok'
    try:
        info = path.lstat()
    except FileNotFoundError:
        state.errors.add('owner confirmation missing')
        return False
    except OSError:
        state.errors.add('invalid owner confirmation')
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_size > 64:
        state.errors.add('invalid owner confirmation')
        return False
    try:
        text = path.read_text(errors='replace').strip()
    except OSError:
        state.errors.add('invalid owner confirmation')
        return False
    if text != OWNER_TOKEN:
        state.errors.add('invalid owner confirmation')
        return False
    if expected_mtime is not None and abs(info.st_mtime - expected_mtime) > 0.01:
        state.errors.add('owner evidence changed')
        return False
    if state.start is None or info.st_mtime < state.start:
        state.errors.add('owner confirmation before handoff')
        return False
    if state.observation_deadline is not None and info.st_mtime > state.observation_deadline + 0.001:
        state.errors.add('owner confirmation after deadline')
        return False
    return True


def load_qualification(root):
    if lstat_regular(root / 'owner.ok', 64) is None:
        return None
    try:
        if (root / 'owner.ok').read_text(errors='replace').strip() != OWNER_TOKEN:
            return None
    except OSError:
        return None
    qpath = root / 'rescue-qualification.txt'
    if lstat_regular(qpath) is None:
        return None
    try:
        lines = qpath.read_text(errors='replace').splitlines()
    except OSError:
        return None
    if not lines or lines[0] != '# phonewave rescue qualification':
        return None
    values = {}
    for line in lines[1:]:
        if '=' not in line:
            return None
        key, value = line.split('=', 1)
        if key in values:
            return None
        values[key] = value
    keys = {'session', 'shell-ready', 'observation-deadline', 'queries-complete',
            'owner-mtime', 'owner-screen', 'partition-size:userdata',
            'denial-install', 'product', 'max-download-size'}
    if set(values) != keys or values['owner-screen'] != 'confirmed':
        return None
    if not values['session']:
        return None
    for name, expected in EXPECTED_QUERIES:
        if values.get(name) != expected:
            return None
    try:
        shell_ready = float(values['shell-ready'])
        deadline = float(values['observation-deadline'])
        queries_done = float(values['queries-complete'])
        owner_mtime = float(values['owner-mtime'])
    except ValueError:
        return None
    if (not math.isfinite(shell_ready) or not math.isfinite(deadline) or
            not math.isfinite(queries_done) or not math.isfinite(owner_mtime)):
        return None
    if abs(deadline - (shell_ready + OBSERVATION_SECONDS)) > 0.01:
        return None
    if queries_done > deadline + 0.001 or owner_mtime > deadline + 0.001:
        return None
    try:
        actual = (root / 'owner.ok').lstat().st_mtime
    except OSError:
        return None
    if abs(actual - owner_mtime) > 0.01:
        return None
    result = {
        'session': values['session'], 'shell-ready': shell_ready,
        'observation-deadline': deadline, 'queries-complete': queries_done,
        'owner-mtime': owner_mtime,
    }
    for name, expected in EXPECTED_QUERIES:
        result[name] = expected
    return result


def write_qualification(root, state):
    path = root / 'rescue-qualification.txt'
    tmp = root / 'rescue-qualification.txt.tmp'
    if path.exists() or path.is_symlink():
        raise OSError('qualification path exists')
    lines = [
        '# phonewave rescue qualification',
        f"session={state.handoff_iso}",
        f"shell-ready={state.shell_ready_stamp:.6f}",
        f"observation-deadline={state.observation_deadline:.6f}",
        f"queries-complete={state.queries_complete_at:.6f}",
        f"owner-mtime={state.owner_mtime:.6f}",
    ]
    for name, _ in EXPECTED_QUERIES:
        lines.append(f"{name}={state.qual_values[name]}")
    lines.append('owner-screen=confirmed')
    body = ('\n'.join(lines) + '\n').encode()
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            view = memoryview(body)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError('short qualification write')
                view = view[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class QueryRunner:
    def __init__(self):
        self.exe = os.environ.get('PHONEWAVE_FASTBOOT', 'fastboot')
        self.index = 0
        self.proc = None
        self.deadline = None
        self.next = None
        self.values = {}
        self.done = False
        self.errors = set()
        self.identity = False
        self.stopped = False

    def _finish(self):
        proc = self.proc
        self.proc = None
        if proc is None:
            return ''
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            self.errors.add('query cleanup failed')
        try:
            out, _ = proc.communicate(timeout=0.5)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except OSError:
                pass
            try:
                out, _ = proc.communicate(timeout=0.2)
            except Exception:
                out = ''
            self.errors.add('query cleanup failed')
        except Exception:
            out = ''
            self.errors.add('query cleanup failed')
        try:
            if proc.stdout is not None:
                proc.stdout.close()
        except Exception:
            pass
        return out or ''

    def stop(self):
        self.stopped = True
        self._finish()
        return not self.errors

    def tick(self, now):
        if self.stopped or self.done:
            return
        if self.proc is not None:
            if now >= self.deadline:
                self._finish()
                if self.errors:
                    self.done = True
                    return
                if not self.stopped:
                    self.next = now + QUERY_RETRY
                return
            rc = self.proc.poll()
            if rc is None:
                return
            out = self._finish()
            if self.errors or self.stopped:
                self.done = True
                return
            name, expected = EXPECTED_QUERIES[self.index]
            lines = [line.strip() for line in (out or '').replace('\r', '').splitlines()]
            keyed = [line for line in lines if line.startswith(name + ':')]
            good = f'{name}: {expected}'
            if (rc == 0 and len(keyed) == 1 and keyed[0] == good and
                    not any('FAIL' in line for line in lines)):
                if self.index > 0 and not self.identity:
                    self.errors.add('rescue identity missing')
                    self.done = True
                    return
                self.values[name] = expected
                if self.index == 0:
                    self.identity = True
                self.index += 1
                if self.index == len(EXPECTED_QUERIES):
                    self.done = True
                self.next = now
                return
            if keyed:
                self.errors.add('invalid rescue query')
                self.done = True
                return
            self.next = now + QUERY_RETRY
            return
        if self.next is not None and now < self.next:
            return
        name, expected = EXPECTED_QUERIES[self.index]
        if self.index > 0 and not self.identity:
            self.errors.add('rescue identity missing')
            self.done = True
            return
        try:
            self.proc = subprocess.Popen(
                [self.exe, 'getvar', name], stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                start_new_session=True)
        except OSError:
            self.errors.add('fastboot unavailable')
            self.done = True
            return
        self.deadline = now + QUERY_TIMEOUT


class Monitor:
    def __init__(self):
        self.events = DiscoveryEvents()
        self.errors = set()
        self.supplies = 0
        self.handoff = self.ready = self.temp = self.up = self.stamp = None
        self.start = self.last = None
        self.handoff_iso = self.shell_ready = None
        self.shell_ready_stamp = self.shell_ready_iso = self.observation_deadline = None
        self.owner_mtime = self.queries_complete_at = None
        self.console = self.kernel = self.summary = self.watch = False
        self.probe = self.inventory = self.battery = self.end = self.sent = self.confirm = False
        self.returning = False
        self.lun = self.userdata_disk = self.ext4_disk = None
        self.gpu = []
        self.ext4 = 0
        self.queries_ok = self.owner_ok = self.qual_written = False
        self.qual_session = None
        self.qual_values = {}
        self.replay_qual = None

    def thermal(self, line, now, stamp):
        fields = line.split('BERLNA-DIAG: THERM ', 1)[1].split()
        z = dict(item.split('=', 1) for item in fields)
        up = float(z['up'])
        if (len(fields) != len(z) or len(z) != 10 or 'cdev' not in z or
                z['pm7325-thermal'] != '37000' or not math.isfinite(up) or up <= 0 or
                not 10000 <= int(z['qcom-battmgr-bat']) < 40000 or
                any(not 10240 <= int(z[x+'-thermal']) <= 40960
                    for x in ('xo', 'sdm-skin', 'quiet', 'chg-skin'))):
            self.errors.add('unsafe thermal')
        if ((self.temp is None and up > 3) or
                (self.temp is not None and (now-self.temp > 3 or
                 not 0 < up-self.up <= 3 or not 0 <= stamp-self.stamp <= 3))):
            self.errors.add('thermal gap')
        self.temp, self.up, self.stamp = now, up, stamp
        g = [int(z[f'gpuss{i}-thermal']) for i in (0, 1)]
        self.gpu.append(g)
        if min(g) <= 0 or max(g) >= 55000 or (len(self.gpu) >= 4 and any(
                all(a < b for a, b in zip(v, v[1:])) for v in zip(*self.gpu[-4:]))):
            self.errors.add('GPU abort')

    def feed(self, line, now):
        if line.endswith('] Starting kernel ...'):
            if self.handoff is not None:
                self.errors.add('duplicate handoff')
            self.handoff = now
            self.handoff_iso = line[1:line.index(']')]
            self.start = datetime.fromisoformat(self.handoff_iso).timestamp()
        if line.startswith('# opened ') and ' usb=1d6b:0104 ' in line:
            if self.console or self.handoff is None:
                raise SystemExit('unverified console')
            self.console = True
            return
        if not self.console:
            return
        if line.startswith(('# opened ', '# device disappeared', '# read error')):
            raise SystemExit('console lost, verify return')
        try:
            prefix, body = line.split('] ', 1)
            body = body.removeprefix('~ # ')
            stamp = datetime.fromisoformat(prefix[1:]).timestamp()
        except (ValueError, IndexError):
            self.errors.add('invalid evidence')
            return
        if self.last is not None and stamp < self.last:
            self.errors.add('clock regression')
        self.last = stamp
        if self.start is None or stamp < self.start or stamp-self.start > (60 if self.sent else 55):
            self.errors.add('deadline')
        if self.stamp is not None and stamp-self.stamp > 3:
            self.errors.add('thermal gap')
        if (self.shell_ready_stamp is not None and not self.returning and not self.sent and
                stamp > self.observation_deadline + 0.001 and body != '>>> ' + RETURN):
            if not (body.startswith('BERLNA-DIAG: THERM ') or
                    body.startswith('BERLNA-DIAG: WATCH')):
                self.errors.add('late evidence')
                return
        ext4 = re.fullmatch(EXT4_PROBE, line)
        if ext4:
            disk = ext4.group(1)
            if (self.ext4 or self.sent or self.returning or
                    (self.userdata_disk is not None and disk != self.userdata_disk)):
                self.errors.add('storage abort')
            else:
                self.ext4 += 1
                self.ext4_disk = disk
        elif FAULT_PHONE.search(line):
            self.errors.add('abort signal')
        if 'K[' in line:
            record = re.fullmatch(r'\[[^]]+\] (?:~ # )?K\[ *[0-9]+\.[0-9]{6}\] (<[0-7]> .+)', line)
            before = self.events.count
            try:
                if not record or not self.watch:
                    raise ValueError
                message = record[1]
                if ext4:
                    m = re.fullmatch(EXT4_MSG, message)
                    if not m or m.group(1) != self.ext4_disk:
                        raise ValueError
                else:
                    self.events.feed(line)
                    if self.events.count == before and (STORAGE.search(message) or MEDIA.search(message)):
                        if before or self.supplies >= len(SUPPLIES) or message != SUPPLIES[self.supplies]:
                            raise ValueError
                        self.supplies += 1
            except ValueError:
                self.errors.add('storage abort')
        try:
            if body.startswith("BERLNA-DIAG: KERNEL-OK 7.3.7-berlna-stage1 on 'Motorola Edge (2021)'"):
                self.kernel = True
            if body.startswith('BERLNA-DIAG: DIAG-SUMMARY errors=0 '):
                self.summary = True
            if body == '=== BERLNA kernel watch (since boot) ===':
                if self.watch:
                    raise ValueError
                self.watch = True
            if body == 'BERLNA-DIAG: SHELL-READY ttyGS0 (USB ACM)' and self.kernel:
                if self.ready is not None:
                    raise ValueError
                self.ready = now
            if 'BERLNA-DIAG: THERM ' in body:
                self.thermal(body, now, stamp)
            if body.startswith('>>> '):
                if body == '>>> ' + PROBE and not self.probe and self.ready is not None:
                    self.probe = True
                elif body == '>>> ' + RETURN and not self.sent:
                    self.sent = True
                    if (self.shell_ready_stamp is None or
                            stamp < self.shell_ready_stamp + OBSERVATION_SECONDS - TIME_TOLERANCE):
                        self.errors.add('early return')
                    if not self.complete():
                        self.errors.add('early return')
                else:
                    raise ValueError
            if body.startswith(('P9BAT', 'P9END', 'P9MAP')) and not (
                    body.startswith(('P9BAT ', 'P9MAP ')) or body == 'P9END'):
                raise ValueError
            if body.startswith('P9BAT '):
                if not self.probe or self.battery or body[6:] not in ('Full', 'Charging', 'Not charging'):
                    raise ValueError
                self.battery = True
                if self.shell_ready is None:
                    self.shell_ready = now
                    self.shell_ready_stamp = stamp
                    self.shell_ready_iso = prefix[1:]
                    self.observation_deadline = stamp + OBSERVATION_SECONDS
                    if (self.owner_mtime is not None and
                            self.owner_mtime > self.observation_deadline + 0.001):
                        self.errors.add('owner confirmation after deadline')
            if body.startswith('P9MAP '):
                if not self.battery or self.lun is not None or self.end:
                    raise ValueError
                self.lun = mapping(body)
                if self.lun != '4':
                    raise ValueError
                parts = body.split()
                m = re.search(r'/block/(sd[a-f])/sd[a-f]27$', parts[1])
                if not m:
                    raise ValueError
                disk = m.group(1)
                if self.ext4_disk is not None and self.ext4_disk != disk:
                    raise ValueError
                self.userdata_disk = disk
            if body == 'P9END':
                if self.end or self.lun is None or not self.battery:
                    raise ValueError
                self.end = True
            if 'BERLNA-DIAG: P9-' in body:
                if body != MARKER or self.inventory:
                    raise ValueError
                self.events.finish()
                self.inventory = True
            if self.sent and body in (RETURN, 'Rebooting.'):
                self.confirm = True
        except (KeyError, ValueError, OverflowError):
            self.errors.add('invalid evidence')

    def complete(self):
        if self.errors:
            return False
        if not (self.summary and self.watch and self.end and self.temp is not None and
                self.supplies == 2 and self.events.count == len(EXPECTED) and
                self.ext4 == 1 and self.shell_ready is not None and
                self.queries_ok and self.owner_ok and self.qual_session is not None and
                self.qual_session == self.handoff_iso and self.observation_deadline is not None):
            return False
        if (self.userdata_disk is None or self.ext4_disk is None or
                self.userdata_disk != self.ext4_disk or self.shell_ready_stamp is None):
            return False
        if abs(self.observation_deadline - (self.shell_ready_stamp + OBSERVATION_SECONDS)) > 0.01:
            return False
        if (self.owner_mtime is None or self.queries_complete_at is None or
                self.start is None or self.owner_mtime < self.start or
                self.queries_complete_at < self.start or
                self.owner_mtime > self.observation_deadline + 0.001 or
                self.queries_complete_at > self.observation_deadline + 0.001):
            return False
        if self.replay_qual is not None:
            q = self.replay_qual
            if q['session'] != self.handoff_iso:
                return False
            if abs(q['shell-ready'] - self.shell_ready_stamp) > 0.01:
                return False
            if abs(q['observation-deadline'] - self.observation_deadline) > 0.01:
                return False
            if abs(q['queries-complete'] - self.queries_complete_at) > 0.01:
                return False
            if abs(q['owner-mtime'] - self.owner_mtime) > 0.01:
                return False
        return True


def send(path, command):
    data = (command+'\n').encode()
    fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode) or os.write(fd, data) != len(data):
            raise SystemExit('invalid command FIFO')
    finally:
        os.close(fd)


def run(root, baseline, replay=False):
    state = Monitor()
    limit = baseline + 20
    probed = returning = False
    probe_at = None
    previous = ''
    queries = QueryRunner()
    if not replay:
        if not math.isfinite(baseline) or baseline > time.monotonic():
            sys.exit('invalid disconnect baseline')
        if not (root/'acm.cmd').is_fifo() or not (root/'acm.log').is_file():
            sys.exit('capture unavailable')
        qpath = root / 'rescue-qualification.txt'
        if qpath.exists() or qpath.is_symlink():
            sys.exit('capture not fresh')
    else:
        qual = load_qualification(root)
        if qual is not None:
            state.queries_ok = True
            state.owner_ok = True
            state.owner_mtime = qual['owner-mtime']
            state.queries_complete_at = qual['queries-complete']
            state.qual_session = qual['session']
            state.qual_values = {name: qual[name] for name, _ in EXPECTED_QUERIES}
            state.replay_qual = qual
    print('armed', flush=True)
    try:
        while True:
            raw = (root/'acm.log').read_text(errors='replace')
            log = raw[:raw.rfind('\n')+1]
            if not log.startswith('# phase9 single Linux session\n'):
                if not replay:
                    sys.exit('missing phase9 logger')
                state.errors.add('missing phase9 logger')
            if not log.startswith(previous):
                sys.exit('capture changed')
            now = time.monotonic()
            for line in log[len(previous):].splitlines():
                if line.startswith('# device disappeared') and state.console:
                    queries.stop()
                    if not state.confirm or not (returning or replay):
                        state.errors.add('unconfirmed return')
                    if raw != log or not log.endswith(line+'\n') or log.count(line+'\n') != 1:
                        state.errors.add('trailing capture')
                    disconnected = datetime.fromisoformat(line.split()[-1]).timestamp()
                    if (disconnected-state.start > 60 or state.last is None or
                            disconnected < state.last or (returning and now >= until)):
                        state.errors.add('deadline')
                    if state.stamp is None or not 0 <= disconnected-state.stamp <= 3:
                        state.errors.add('thermal gap')
                    if not replay and returning and not state.errors:
                        if not check_owner(root, state, expected_mtime=state.owner_mtime):
                            pass
                        if lstat_regular(root / 'rescue-qualification.txt') is None:
                            state.errors.add('qualification missing')
                    if state.errors or not state.complete():
                        sys.exit(', '.join(sorted(state.errors)) or 'incomplete qualification')
                    print('console return, replay required' if not replay else 'capture verified')
                    return
                if not replay and state.handoff is None and now >= limit:
                    sys.exit('handoff timeout')
                state.feed(line, now)
            previous = log
            if replay:
                sys.exit(', '.join(sorted(state.errors)) or 'incomplete return')
            if state.handoff is not None:
                elapsed = max(0, time.time()-state.start)
                limit = min(state.handoff+55, now+55-elapsed)
                if state.stamp is not None and time.time()-state.stamp > 3:
                    state.errors.add('thermal gap')
            if state.temp is not None and now-state.temp > 3:
                state.errors.add('thermal gap')
            if returning:
                if now >= until:
                    sys.exit('return unconfirmed, owner power key required')
                time.sleep(.04)
                continue
            if state.errors:
                queries.stop()
                if state.shell_ready is not None:
                    print('RETURN', sorted(state.errors), flush=True)
                    send(root/'acm.cmd', RETURN)
                    returning = True
                    state.returning = True
                    until = min(now+5, limit+5)
                else:
                    print('OWNER POWER REQUIRED: abort before verified shell', flush=True)
                    sys.exit('abort before verified shell, owner power key required')
                time.sleep(.04)
                continue
            within = state.shell_ready is None or now <= state.shell_ready + OBSERVATION_SECONDS
            if state.console and state.handoff is not None and not state.queries_ok and within:
                queries.tick(now)
                if queries.errors:
                    state.errors.update(queries.errors)
                if queries.done and not queries.errors:
                    state.queries_complete_at = time.time()
                    if (state.observation_deadline is not None and
                            state.queries_complete_at > state.observation_deadline + 0.001):
                        state.errors.add('late query')
                    else:
                        state.queries_ok = True
                        state.qual_values = dict(queries.values)
            if (state.console and state.handoff is not None and not state.owner_ok and
                    within and not state.errors):
                owner_path = root / 'owner.ok'
                if owner_path.exists() or owner_path.is_symlink():
                    if check_owner(root, state):
                        state.owner_ok = True
                        state.owner_mtime = owner_path.lstat().st_mtime
                        if (state.observation_deadline is not None and
                                state.owner_mtime > state.observation_deadline + 0.001):
                            state.errors.add('owner confirmation after deadline')
            if state.queries_ok and state.owner_ok and state.handoff_iso is not None:
                state.qual_session = state.handoff_iso
            if state.errors:
                queries.stop()
                if state.shell_ready is not None:
                    print('RETURN', sorted(state.errors), flush=True)
                    send(root/'acm.cmd', RETURN)
                    returning = True
                    state.returning = True
                    until = min(now+5, limit+5)
                else:
                    print('OWNER POWER REQUIRED: abort before verified shell', flush=True)
                    sys.exit('abort before verified shell, owner power key required')
                time.sleep(.04)
                continue
            if state.ready is not None and state.shell_ready is None:
                if now-state.ready >= .25 and not probed:
                    send(root/'acm.cmd', PROBE)
                    probed = True
                    probe_at = now
                if probed and now - probe_at > SHELL_RESPONSE_TIMEOUT:
                    queries.stop()
                    print('OWNER POWER REQUIRED: no verified shell console', flush=True)
                    sys.exit('no verified shell console, owner power key required')
            if state.shell_ready is not None:
                if now - state.shell_ready > OBSERVATION_SECONDS and not state.complete():
                    state.errors.add('missing evidence')
                if state.errors:
                    queries.stop()
                    print('RETURN', sorted(state.errors), flush=True)
                    send(root/'acm.cmd', RETURN)
                    returning = True
                    state.returning = True
                    until = min(now+5, limit+5)
                    time.sleep(.04)
                    continue
                if state.complete() and now - state.shell_ready >= OBSERVATION_SECONDS:
                    if not check_owner(root, state, expected_mtime=state.owner_mtime):
                        pass
                    if state.errors:
                        queries.stop()
                        print('RETURN', sorted(state.errors), flush=True)
                        send(root/'acm.cmd', RETURN)
                        returning = True
                        state.returning = True
                        until = min(now+5, limit+5)
                        time.sleep(.04)
                        continue
                    try:
                        write_qualification(root, state)
                    except OSError:
                        state.errors.add('qualification write failed')
                    queries.stop()
                    if queries.errors:
                        state.errors.update(queries.errors)
                    if state.errors:
                        print('RETURN', sorted(state.errors), flush=True)
                    else:
                        print('RETURN rescue result', flush=True)
                    send(root/'acm.cmd', RETURN)
                    returning = True
                    state.returning = True
                    until = min(now+5, limit+5)
                    time.sleep(.04)
                    continue
            if not returning and now >= limit:
                sys.exit('no verified console, owner power key required')
            time.sleep(.04)
    finally:
        queries.stop()


if __name__ == '__main__':
    directory = Path(sys.argv[1])
    offline = sys.argv[2] == '--replay'
    try:
        run(directory, 0 if offline else float(sys.argv[2]), offline)
    except (OSError, ValueError, OverflowError):
        sys.exit('capture or transport failure, verify return immediately')
"""


def patched_monitor(data: bytes) -> bytes:
    body = data.decode()
    replacements = [
        ("import math\nimport os\nimport re\nimport stat",
         "import math\nimport os\nimport re\nimport signal\nimport stat\nimport subprocess"),
        ("from phase9_events import DiscoveryEvents, STORAGE",
         "from phase9_events import DiscoveryEvents, EXPECTED, STORAGE"),
    ]
    for old, new in replacements:
        if body.count(old) != 1:
            raise ValueError(f'monitor layout changed ({body.count(old)}): {old!r}')
        body = body.replace(old, new)
    marker = '\n\nclass Monitor:\n'
    if body.count(marker) != 1:
        raise ValueError('monitor class marker changed')
    body = body.split(marker, 1)[0] + '\n\n' + TAIL
    return body.encode()


def files():
    for name, pin in PINS.items():
        data = (SOURCE / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            raise ValueError('monitor source changed: ' + name)
        if name == 'monitor.py':
            data = patched_monitor(data)
        yield name, data


if __name__ == '__main__':
    directory = Path(sys.argv[1])
    directory.mkdir(mode=0o700)
    with (directory / 'SHA256SUMS').open('x') as manifest:
        for name, data in files():
            (directory / name).write_bytes(data)
            print(hashlib.sha256(data).hexdigest(), name, sep='  ', file=manifest)
