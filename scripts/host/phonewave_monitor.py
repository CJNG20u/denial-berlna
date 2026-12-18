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
OWNER_TOKEN = b'SCREEN-OK'
OWNER_FILE_TEXTS = (OWNER_TOKEN, OWNER_TOKEN + b'\n')
QUERY_TIMEOUT = 0.75
QUERY_RETRY = 0.10
SHELL_RESPONSE_TIMEOUT = 4.0
OBSERVATION_SECONDS = 3.0
TIME_TOLERANCE = 0.001
RETURN_DISPATCH_LIMIT = 0.5
RETURN_CONFIRM_LIMIT = 5.0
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


def canonical_seconds(value):
    return f'{value:.6f}'


def valid_owner_text(text):
    return text in OWNER_FILE_TEXTS


def validated_owner_mtime(root, state, expected_mtime=None):
    path = root / 'owner.ok'
    try:
        info = path.lstat()
    except FileNotFoundError:
        state.fail('owner confirmation missing')
        return None
    except OSError:
        state.fail('invalid owner confirmation')
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > 64:
        state.fail('invalid owner confirmation')
        return None
    try:
        text = path.read_bytes()
        after = path.lstat()
    except FileNotFoundError:
        state.fail('owner confirmation missing')
        return None
    except OSError:
        state.fail('invalid owner confirmation')
        return None
    if (not stat.S_ISREG(after.st_mode) or after.st_ino != info.st_ino or
            after.st_dev != info.st_dev or after.st_size != info.st_size or
            after.st_mtime_ns != info.st_mtime_ns):
        state.fail('owner evidence changed')
        return None
    if not valid_owner_text(text):
        state.fail('invalid owner confirmation')
        return None
    if (expected_mtime is not None and
            canonical_seconds(info.st_mtime) != canonical_seconds(expected_mtime)):
        state.fail('owner evidence changed')
        return None
    if state.start is None or info.st_mtime < state.start:
        state.fail('owner confirmation before handoff')
        return None
    if (state.observation_deadline is not None and
            info.st_mtime > state.observation_deadline + TIME_TOLERANCE):
        state.fail('owner confirmation after deadline')
        return None
    return info.st_mtime


def check_owner(root, state, expected_mtime=None):
    return validated_owner_mtime(root, state, expected_mtime) is not None


def query_record(session, completed, values):
    lines = [session, canonical_seconds(completed)]
    lines.extend(f'{name}={values[name]}' for name, _ in EXPECTED_QUERIES)
    return ('\n'.join(lines) + '\n').encode()


def record_queries(root, state):
    with (root / 'queries.txt').open('xb') as stream:
        stream.write(query_record(state.handoff_iso, state.queries_complete_at, state.qual_values))


def load_qualification(root):
    if lstat_regular(root / 'owner.ok', 64) is None:
        return None
    try:
        if not valid_owner_text((root / 'owner.ok').read_bytes()):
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
    for key in ('shell-ready', 'observation-deadline', 'queries-complete', 'owner-mtime'):
        if not re.fullmatch(r'-?[0-9]+\.[0-9]{6}', values[key]):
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
    for key, parsed in (('shell-ready', shell_ready),
                        ('observation-deadline', deadline),
                        ('queries-complete', queries_done),
                        ('owner-mtime', owner_mtime)):
        if values[key] != canonical_seconds(parsed):
            return None
    if (canonical_seconds(deadline) !=
            canonical_seconds(shell_ready + OBSERVATION_SECONDS)):
        return None
    if queries_done > deadline + 0.001 or owner_mtime > deadline + 0.001:
        return None
    try:
        actual = (root / 'owner.ok').lstat().st_mtime
    except OSError:
        return None
    if canonical_seconds(actual) != values['owner-mtime']:
        return None
    record = root / 'queries.txt'
    try:
        if (lstat_regular(record) is None or
                record.read_bytes() != query_record(values['session'], queries_done, values)):
            return None
    except OSError:
        return None
    result = {
        'session': values['session'], 'shell-ready': shell_ready,
        'observation-deadline': deadline, 'queries-complete': queries_done,
        'owner-mtime': owner_mtime,
    }
    for name, expected in EXPECTED_QUERIES:
        result[name] = expected
    return result


def qualification_matches(state, qual):
    return (
        qual is not None and qual['session'] == state.handoff_iso and
        state.shell_ready_stamp is not None and
        state.observation_deadline is not None and
        state.queries_complete_at is not None and state.owner_mtime is not None and
        canonical_seconds(qual['shell-ready']) == canonical_seconds(state.shell_ready_stamp) and
        canonical_seconds(qual['observation-deadline']) ==
        canonical_seconds(state.observation_deadline) and
        canonical_seconds(qual['queries-complete']) ==
        canonical_seconds(state.queries_complete_at) and
        canonical_seconds(qual['owner-mtime']) == canonical_seconds(state.owner_mtime))


def validate_evidence(root, state):
    owner = check_owner(root, state, expected_mtime=state.owner_mtime)
    qual = load_qualification(root)
    if qual is None:
        state.fail('qualification evidence invalid')
        return False
    if (not qualification_matches(state, qual) or
            any(qual[name] != state.qual_values.get(name) for name, _ in EXPECTED_QUERIES)):
        state.fail('qualification evidence changed')
        return False
    return owner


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
    created = False
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        created = True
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
        if created:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise


QUERY_SUMMARY = re.compile(r'Finished\. Total time: [0-9]+(?:\.[0-9]+)?s')
QUERY_TRANSIENT_ERROR = 'fastboot: error: no devices found'


def parse_query_output(out, name, expected):
    response = False
    summaries = 0
    for raw in (out or '').replace('\r', '').splitlines():
        if not raw.strip():
            continue
        if raw in (f'{name}: {expected}', f'(bootloader) {name}: {expected}'):
            if response:
                return None
            response = True
            continue
        if QUERY_SUMMARY.fullmatch(raw):
            summaries += 1
            if summaries > 1:
                return None
            continue
        return None
    return (name, expected) if response else None


class QueryRunner:
    def __init__(self):
        self.exe = os.environ.get('PHONEWAVE_FASTBOOT', 'fastboot')
        self.clock = time.monotonic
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

    def tick(self, now=None, observation_deadline=None, window_check=None):
        if self.stopped or self.done:
            return
        now = self.clock()
        if window_check is not None and not window_check():
            if self.proc is not None:
                self._finish()
            self.errors.add('late query')
            self.done = True
            return
        if observation_deadline is not None and now > observation_deadline:
            if self.proc is not None:
                self._finish()
            if self.errors:
                self.done = True
            return
        if self.proc is not None:
            if now >= self.deadline:
                self._finish()
                if self.errors:
                    self.done = True
                    return
                if not self.stopped:
                    self.next = self.clock() + QUERY_RETRY
                return
            rc = self.proc.poll()
            if rc is None:
                return
            observed = self.clock()
            out = self._finish()
            completed = self.clock()
            if self.errors or self.stopped:
                self.done = True
                return
            if (observed >= self.deadline or completed >= self.deadline or
                    (observation_deadline is not None and
                     (observed > observation_deadline or completed > observation_deadline))):
                if not self.stopped:
                    self.next = completed + QUERY_RETRY
                return
            if window_check is not None and not window_check():
                self.errors.add('late query')
                self.done = True
                return
            name, expected = EXPECTED_QUERIES[self.index]
            if rc == 0:
                matched = parse_query_output(out, name, expected)
                if matched == (name, expected):
                    if window_check is not None and not window_check():
                        self.errors.add('late query')
                        self.done = True
                        return
                    commit = self.clock()
                    if (commit >= self.deadline or
                            (observation_deadline is not None and
                             commit > observation_deadline)):
                        if not self.stopped:
                            self.next = commit + QUERY_RETRY
                        return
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
                    self.next = commit
                    return
                self.errors.add('invalid rescue query')
                self.done = True
                return
            if rc == 1 and out in (QUERY_TRANSIENT_ERROR, QUERY_TRANSIENT_ERROR + '\n'):
                self.next = completed + QUERY_RETRY
                return
            self.errors.add('invalid rescue query')
            self.done = True
            return
        if self.next is not None and now < self.next:
            return
        name, expected = EXPECTED_QUERIES[self.index]
        if self.index > 0 and not self.identity:
            self.errors.add('rescue identity missing')
            self.done = True
            return
        launch = self.clock()
        if observation_deadline is not None and launch > observation_deadline:
            return
        if window_check is not None and not window_check():
            self.errors.add('late query')
            self.done = True
            return
        if self.next is not None and launch < self.next:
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
        self.deadline = launch + QUERY_TIMEOUT
        if window_check is not None and not window_check():
            self._finish()
            self.errors.add('late query')
            self.done = True
            return


def dispatch_timestamp_ok(shell_ready_stamp, stamp):
    shell_ms = round(shell_ready_stamp * 1000)
    stamp_ms = round(stamp * 1000)
    earliest = shell_ms + round((OBSERVATION_SECONDS - TIME_TOLERANCE) * 1000)
    latest = shell_ms + round((OBSERVATION_SECONDS + RETURN_DISPATCH_LIMIT) * 1000)
    return earliest <= stamp_ms <= latest


def observation_window_open(state):
    if state.shell_ready is None:
        return True
    if state.observation_deadline is None:
        return False
    return (time.monotonic() <= state.shell_ready + OBSERVATION_SECONDS and
            time.time() <= state.observation_deadline + TIME_TOLERANCE)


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
        self.replay = False
        self.abort_shell_ready = None
        self.return_line_stamp = self.confirm_stamp = self.probe_stamp = None
        self.probe_at = None

    def fail(self, reason):
        self.errors.add(reason)
        if self.abort_shell_ready is None:
            self.abort_shell_ready = self.shell_ready is not None
        return True

    def thermal(self, line, now, stamp):
        fields = line.split('BERLNA-DIAG: THERM ', 1)[1].split()
        z = dict(item.split('=', 1) for item in fields)
        up = float(z['up'])
        if (len(fields) != len(z) or len(z) != 10 or 'cdev' not in z or
                z['pm7325-thermal'] != '37000' or not math.isfinite(up) or up <= 0 or
                not 10000 <= int(z['qcom-battmgr-bat']) < 40000 or
                any(not 10240 <= int(z[x+'-thermal']) <= 40960
                    for x in ('xo', 'sdm-skin', 'quiet', 'chg-skin'))):
            return self.fail('unsafe thermal')
        if ((self.temp is None and up > 3) or
                (self.temp is not None and (now-self.temp > 3 or
                 not 0 < up-self.up <= 3 or not 0 <= stamp-self.stamp <= 3))):
            return self.fail('thermal gap')
        self.temp, self.up, self.stamp = now, up, stamp
        g = [int(z[f'gpuss{i}-thermal']) for i in (0, 1)]
        self.gpu.append(g)
        if min(g) <= 0 or max(g) >= 55000 or (len(self.gpu) >= 4 and any(
                all(a < b for a, b in zip(v, v[1:])) for v in zip(*self.gpu[-4:]))):
            return self.fail('GPU abort')

    def feed(self, line, now):
        if line.endswith('] Starting kernel ...'):
            if self.handoff is not None:
                return self.fail('duplicate handoff')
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
        if line.startswith('# opened '):
            raise SystemExit('unverified console')
        if line.startswith('# read error'):
            return self.fail('console lost')
        if (not self.replay and self.probe_at is not None and self.shell_ready is None and
                now - self.probe_at > SHELL_RESPONSE_TIMEOUT):
            return self.fail('shell response timeout')
        try:
            prefix, body = line.split('] ', 1)
            body = body.removeprefix('~ # ')
            stamp = datetime.fromisoformat(prefix[1:]).timestamp()
        except (ValueError, IndexError):
            return self.fail('invalid evidence')
        if self.last is not None and stamp < self.last:
            return self.fail('clock regression')
        self.last = stamp
        if self.start is None or stamp < self.start or stamp-self.start > (60 if self.sent or self.returning else 55):
            return self.fail('deadline')
        if self.stamp is not None and stamp-self.stamp > 3:
            return self.fail('thermal gap')
        live_wall_late = (not self.replay and self.shell_ready is not None and
                          self.observation_deadline is not None and
                          time.time() > self.observation_deadline + TIME_TOLERANCE)
        if (self.shell_ready_stamp is not None and not self.returning and not self.sent and
                ((stamp > self.observation_deadline + TIME_TOLERANCE) or
                 (not self.replay and (now > self.shell_ready + OBSERVATION_SECONDS or
                                       live_wall_late)))) and (
                body != '>>> ' + RETURN):
            if not (body.startswith('BERLNA-DIAG: THERM ') or
                    body.startswith('BERLNA-DIAG: WATCH')):
                return self.fail('late evidence')
        ext4 = re.fullmatch(EXT4_PROBE, line)
        if ext4:
            disk = ext4.group(1)
            if (self.ext4 or self.sent or self.returning or
                    (self.userdata_disk is not None and disk != self.userdata_disk)):
                return self.fail('storage abort')
            self.ext4 += 1
            self.ext4_disk = disk
        elif FAULT_PHONE.search(line):
            return self.fail('abort signal')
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
                return self.fail('storage abort')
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
                if self.errors:
                    return
            if body.startswith('>>> '):
                if body == '>>> ' + PROBE and not self.probe and self.ready is not None:
                    self.probe = True
                    self.probe_stamp = stamp
                elif body == '>>> ' + RETURN and not self.sent:
                    self.sent = True
                    self.return_line_stamp = stamp
                    if self.returning and self.errors:
                        return
                    if self.shell_ready_stamp is None:
                        return self.fail('early return')
                    shell_ms = round(self.shell_ready_stamp * 1000)
                    stamp_ms = round(stamp * 1000)
                    earliest = shell_ms + round(
                        (OBSERVATION_SECONDS - TIME_TOLERANCE) * 1000)
                    latest = shell_ms + round(
                        (OBSERVATION_SECONDS + RETURN_DISPATCH_LIMIT) * 1000)
                    if not dispatch_timestamp_ok(self.shell_ready_stamp, stamp):
                        if stamp_ms < earliest:
                            return self.fail('early return')
                        return self.fail('late return')
                    if not self.complete():
                        return self.fail('early return')
                    return
                else:
                    raise ValueError
            if body.startswith(('P9BAT', 'P9END', 'P9MAP')) and not (
                    body.startswith(('P9BAT ', 'P9MAP ')) or body == 'P9END'):
                raise ValueError
            if body.startswith('P9BAT '):
                if not self.probe or self.battery or body[6:] not in ('Full', 'Charging', 'Not charging'):
                    raise ValueError
                if (self.shell_ready is None and self.probe_stamp is not None and
                        stamp > self.probe_stamp + SHELL_RESPONSE_TIMEOUT + TIME_TOLERANCE):
                    return self.fail('shell response timeout')
                self.battery = True
                if self.shell_ready is None:
                    self.shell_ready = now
                    self.shell_ready_stamp = stamp
                    self.shell_ready_iso = prefix[1:]
                    self.observation_deadline = stamp + OBSERVATION_SECONDS
                    if (self.owner_mtime is not None and
                            self.owner_mtime > self.observation_deadline + 0.001):
                        return self.fail('owner confirmation after deadline')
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
                if not self.confirm:
                    self.confirm = True
                    self.confirm_stamp = stamp
                    if (self.return_line_stamp is None or
                            stamp < self.return_line_stamp or
                            stamp > self.return_line_stamp + RETURN_CONFIRM_LIMIT + TIME_TOLERANCE):
                        return self.fail('confirmation timing')
        except (KeyError, ValueError, OverflowError):
            return self.fail('invalid evidence')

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
        if self.replay_qual is not None and not qualification_matches(self, self.replay_qual):
            return False
        return True


def send(path, command, guard):
    data = (command+'\n').encode()
    fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise SystemExit('invalid command FIFO')
        guard()
        if os.write(fd, data) != len(data):
            raise SystemExit('invalid command FIFO')
    finally:
        os.close(fd)


def run(root, baseline, replay=False):
    state = Monitor()
    state.replay = replay
    limit = math.inf
    returning = False
    until = math.inf
    probed = False
    probe_at = None
    previous = ''
    queries = QueryRunner()

    def stop_queries():
        queries.stop()
        for error in sorted(queries.errors):
            state.fail(error)

    def expired():
        nonlocal limit
        if replay or returning or state.handoff is None:
            return False
        now = time.monotonic()
        bound = min(state.handoff + 55, now + 55 - max(0, time.time() - state.start))
        limit = min(limit, bound)
        if time.monotonic() >= limit:
            state.fail('global deadline')
            return True
        return False

    def guard_command():
        if (time.time() >= state.start + 60 or
                time.monotonic() >= min(state.handoff + 60, limit + 5)):
            sys.exit('hard deadline, owner power key required')

    def request_return(now):
        nonlocal returning, until
        stop_queries()
        expired()
        if state.abort_shell_ready is None:
            state.abort_shell_ready = state.shell_ready is not None
        if not state.abort_shell_ready:
            if 'global deadline' in state.errors:
                sys.exit('no verified console, owner power key required')
            print('OWNER POWER REQUIRED: abort before verified shell', flush=True)
            sys.exit('abort before verified shell, owner power key required')
        if state.errors:
            print('RETURN', sorted(state.errors), flush=True)
        else:
            print('RETURN rescue result', flush=True)
        guard_command()
        send(root/'acm.cmd', RETURN, guard_command)
        returning = True
        state.returning = True
        until = min(now + RETURN_CONFIRM_LIMIT, limit + RETURN_CONFIRM_LIMIT)

    if not replay:
        if not math.isfinite(baseline) or baseline > time.monotonic():
            sys.exit('invalid disconnect baseline')
        if not (root/'acm.cmd').is_fifo() or not (root/'acm.log').is_file():
            sys.exit('capture unavailable')
        for qname in ('queries.txt', 'rescue-qualification.txt', 'rescue-qualification.txt.tmp'):
            qpath = root / qname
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
            if not replay and state.handoff is None and time.monotonic() >= baseline + 20:
                sys.exit('handoff timeout')
            raw = (root/'acm.log').read_text(errors='replace')
            log = raw[:raw.rfind('\n')+1]
            if not log.startswith('# phase9 single Linux session\n'):
                if not replay:
                    sys.exit('missing phase9 logger')
                state.fail('missing phase9 logger')
            if not log.startswith(previous):
                sys.exit('capture changed')
            now = time.monotonic()
            if (not replay and state.ready is not None and state.shell_ready is None and
                    state.probe_at is not None and
                    now - state.probe_at > SHELL_RESPONSE_TIMEOUT):
                stop_queries()
                print('OWNER POWER REQUIRED: no verified shell console', flush=True)
                sys.exit('no verified shell console, owner power key required')
            for line in log[len(previous):].splitlines():
                if line.startswith('# device disappeared') and state.console:
                    stop_queries()
                    if not state.confirm or not (returning or replay):
                        state.fail('unconfirmed return')
                    if raw != log or not log.endswith(line+'\n') or log.count(line+'\n') != 1:
                        state.fail('trailing capture')
                    disconnected = datetime.fromisoformat(line.split()[-1]).timestamp()
                    if (state.start is None or disconnected-state.start > 60 or
                            state.last is None or disconnected < state.last or
                            (returning and now >= until)):
                        state.fail('deadline')
                    if state.return_line_stamp is None:
                        state.fail('return timing missing')
                    elif (disconnected < state.return_line_stamp or
                            disconnected > state.return_line_stamp + RETURN_CONFIRM_LIMIT + TIME_TOLERANCE):
                        state.fail('deadline')
                    if state.stamp is None or not 0 <= disconnected-state.stamp <= 3:
                        state.fail('thermal gap')
                    if not state.errors and (returning or replay):
                        validate_evidence(root, state)
                    if state.errors and returning and state.confirm and 'deadline' not in state.errors:
                        print('return confirmation and disconnect observed, qualification rejected', flush=True)
                    if state.errors or not state.complete():
                        sys.exit(', '.join(sorted(state.errors)) or 'incomplete qualification')
                    print('console return, replay required' if not replay else 'capture verified')
                    return
                if not replay and state.handoff is None and time.monotonic() >= baseline + 20:
                    sys.exit('handoff timeout')
                if expired():
                    break
                state.feed(line, time.monotonic())
                if state.errors and not returning:
                    break
            previous = log
            if replay:
                sys.exit(', '.join(sorted(state.errors)) or 'incomplete return')
            if state.handoff is not None:
                expired()
                if state.stamp is not None and time.time()-state.stamp > 3:
                    state.fail('thermal gap')
            if state.temp is not None and now-state.temp > 3:
                state.fail('thermal gap')
            if returning:
                if now >= until:
                    sys.exit('return unconfirmed, owner power key required')
                time.sleep(.04)
                continue
            if state.errors:
                request_return(now)
                time.sleep(.04)
                continue
            now = time.monotonic()
            obs_deadline = (state.shell_ready + OBSERVATION_SECONDS
                            if state.shell_ready is not None else None)
            if state.console and state.handoff is not None and not state.queries_ok:
                if state.shell_ready is not None and not observation_window_open(state):
                    state.fail('late query')
                elif observation_window_open(state):
                    queries.tick(now, obs_deadline,
                                 window_check=lambda: not expired() and observation_window_open(state))
                    for error in sorted(queries.errors):
                        state.fail(error)
                    if (not state.errors and state.shell_ready is not None and
                            not observation_window_open(state)):
                        state.fail('late query')
                    if queries.done and not queries.errors and not state.errors:
                        state.queries_complete_at = time.time()
                        if (state.observation_deadline is not None and
                                (state.queries_complete_at > state.observation_deadline + TIME_TOLERANCE or
                                 not observation_window_open(state))):
                            state.fail('late query')
                        else:
                            state.queries_ok = True
                            state.qual_values = dict(queries.values)
                            try:
                                record_queries(root, state)
                            except OSError:
                                state.fail('query record failed')
            expired()
            if (state.console and state.handoff is not None and not state.owner_ok and
                    not state.errors):
                if state.shell_ready is not None and not observation_window_open(state):
                    state.fail('owner confirmation after deadline')
                elif observation_window_open(state):
                    owner_path = root / 'owner.ok'
                    try:
                        owner_path.lstat()
                    except FileNotFoundError:
                        pass
                    except OSError:
                        state.fail('invalid owner confirmation')
                    else:
                        if not observation_window_open(state):
                            state.fail('owner confirmation after deadline')
                        else:
                            owner_mtime = validated_owner_mtime(root, state)
                            if owner_mtime is not None:
                                if (state.shell_ready is not None and
                                        not observation_window_open(state)):
                                    state.fail('owner confirmation after deadline')
                                elif (state.observation_deadline is not None and
                                        owner_mtime > state.observation_deadline + TIME_TOLERANCE):
                                    state.fail('owner confirmation after deadline')
                                else:
                                    state.owner_ok = True
                                    state.owner_mtime = owner_mtime
            expired()
            if state.queries_ok and state.owner_ok and state.handoff_iso is not None:
                state.qual_session = state.handoff_iso
            if state.errors:
                request_return(now)
                time.sleep(.04)
                continue
            now = time.monotonic()
            if state.ready is not None and state.shell_ready is None:
                if now-state.ready >= .25 and not probed:
                    if expired():
                        request_return(now)
                        continue
                    guard_command()
                    send(root/'acm.cmd', PROBE, guard_command)
                    probed = True
                    probe_at = now
                    state.probe_at = now
                if probed and now - probe_at > SHELL_RESPONSE_TIMEOUT:
                    stop_queries()
                    print('OWNER POWER REQUIRED: no verified shell console', flush=True)
                    sys.exit('no verified shell console, owner power key required')
            if state.shell_ready is not None:
                if now - state.shell_ready > OBSERVATION_SECONDS and not state.complete():
                    state.fail('missing evidence')
                if state.errors:
                    request_return(now)
                    time.sleep(.04)
                    continue
                if state.complete() and now - state.shell_ready >= OBSERVATION_SECONDS:
                    if (check_owner(root, state, expected_mtime=state.owner_mtime) and
                            not expired() and not state.errors):
                        try:
                            if not state.qual_written:
                                write_qualification(root, state)
                                state.qual_written = True
                        except OSError:
                            state.fail('qualification write failed')
                        if not state.errors:
                            validate_evidence(root, state)
                    stop_queries()
                    if not state.errors:
                        if not check_owner(root, state, expected_mtime=state.owner_mtime):
                            pass
                        if not state.errors:
                            validate_evidence(root, state)
                    now = time.monotonic()
                    request_return(now)
                    time.sleep(.04)
                    continue
            if expired():
                request_return(time.monotonic())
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


def patched_logger(data):
    """Constrain only the Phonewave bundle, leaving prior monitor pins intact."""
    body = data.decode()
    changes = [
        ('timeout: float = 5.0) -> None:', 'timeout: float = 5.0, *, cutoff=None) -> None:'),
        ('    view = memoryview(data)', """    if cutoff is not None:
        deadline = min(deadline, cutoff[0])
    view = memoryview(data)"""),
        ('            written = os.write(fd, view)', """            if cutoff is not None and (
                    time.time() >= cutoff[1] or time.monotonic() >= deadline):
                raise TimeoutError("serial deadline, owner power key required")
            written = os.write(fd, view)"""),
        ('    writable = forward_stdin', """    cutoff = None
    writable = forward_stdin"""),
        ('                    out.write(f"[{stamp()}] {text}\\n")', """                    observed = time.monotonic()
                    timestamp = stamp()
                    if phase9 and text == "Starting kernel ..." and cutoff is None:
                        cutoff = (observed + 60, datetime.fromisoformat(timestamp).timestamp() + 60)
                    out.write(f"[{timestamp}] {text}\\n")"""),
        ('                            write_all(fd, line.rstrip(b"\\r") + b"\\n")',
         """                            if phase9 and cutoff is None:
                                raise TimeoutError("missing handoff")
                            write_all(fd, line.rstrip(b"\\r") + b"\\n", cutoff=cutoff)"""),
    ]
    for old, new in changes:
        if body.count(old) != 1:
            raise ValueError('logger layout changed: ' + old)
        body = body.replace(old, new)
    return body.encode()


def files():
    for name, pin in PINS.items():
        data = (SOURCE / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            raise ValueError('monitor source changed: ' + name)
        if name == 'monitor.py':
            data = patched_monitor(data)
        elif name == 'acm-log.py':
            data = patched_logger(data)
        yield name, data


if __name__ == '__main__':
    directory = Path(sys.argv[1])
    directory.mkdir(mode=0o700)
    with (directory / 'SHA256SUMS').open('x') as manifest:
        for name, data in files():
            (directory / name).write_bytes(data)
            print(hashlib.sha256(data).hexdigest(), name, sep='  ', file=manifest)
