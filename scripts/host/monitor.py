"""Phase 9 ACM monitor. Run isolated from a private, verified monitor bundle."""
import math
import os
import re
import stat
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

if not sys.flags.isolated or not __debug__:
    sys.exit("requires isolated Python with assertions enabled")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from phase9_events import DiscoveryEvents, STORAGE

# Fixed read-only sysfs probe. Only userdata has entry 27 in the pinned layout.
# Keep the actual PARTUUID in the private ACM log, never in monitor output.
PROBE = (
    'echo; echo P9BAT "$(cat /sys/class/power_supply/qcom-battmgr-bat/status)"; '
    'for p in /sys/class/block/sd[a-f]27; do (cd -P "$p" && '
    'echo P9MAP "$PWD" $(cat ../size ../queue/logical_block_size ../ro '
    'start size ro dev uevent)); done; echo P9END'
)
RETURN = 'reboot -f'
MARKER = ('BERLNA-DIAG: P9-INVENTORY 6 LUNs 77 partitions RO dual-GPT match '
          'userdata_offset=15989735424')
# The r6 watch forwards these two supply notices before the 35 denials.
# Other captured storage messages must consume an exact classifier entry.
SUPPLIES = tuple(
    '<6> ufshcd-qcom 1d84000.ufshc: ufshcd_populate_vreg: Unable to find '
    + name + '-supply regulator, assuming enabled' for name in ('vdd-hba', 'vccq2'))
MEDIA = re.compile(r'\b(?:1d84000|sd|block|mount\w*|ext[234]|f2fs|btrfs|xfs|jbd2|vfat)\b', re.I)
FAULT = re.compile(r'WARNING:|BERLNA-KWATCH gap|I/O error|SMMU.*fault|unhandled context|'
                   r'Kernel panic|BUG:|Oops:|START_STOP failed|EXT4-fs|# cmd NOT sent|'
                   r'# incomplete ACM record|DIAG-SUMMARY errors=[1-9]|BERLNA-DIAG: ERROR|\ufffd', re.I)


def mapping(line):
    _, path, disk, block, parent_ro, start, size, ro, dev, props = line.split(' ', 9)
    match = re.fullmatch(r'/sys/devices/.*/1d84000\.ufshc/host(\d+)/target\1:0:0/'
                         r'\1:0:0:([0-5])/block/(?P<disk>sd[a-f])/(?P=disk)27', path)
    if not match or (int(disk)*512, block, parent_ro, int(start)*512, int(size)*512, ro) != (
            253361127424, '4096', '1', 15989735424, 237371371520, '1'):
        raise ValueError
    fields = props.split()
    data = dict(item.split('=', 1) for item in fields)
    if (len(fields) != len(data) or not uuid.UUID(data['PARTUUID']).int or
            str(uuid.UUID(data['PARTUUID'])) != data['PARTUUID'].lower() or
            not re.fullmatch(r'[0-9]+:[0-9]+', dev)):
        raise ValueError
    name = match[3] + '27'
    if (data['DEVNAME'], data['DEVTYPE'], data['PARTN'], data['PARTNAME'],
            data['MAJOR'] + ':' + data['MINOR']) != (name, 'partition', '27', 'userdata', dev):
        raise ValueError
    return match[2]


class Monitor:
    def __init__(self):
        self.events = DiscoveryEvents()
        self.errors = set()
        self.supplies = 0
        self.handoff = self.ready = self.temp = self.up = self.stamp = None
        self.start = self.shell_stamp = self.last = None
        self.console = self.kernel = self.summary = self.watch = False
        self.probe = self.inventory = self.battery = self.end = self.sent = self.confirm = False
        self.lun = None
        self.gpu = []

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
            self.start = datetime.fromisoformat(line[1:line.index(']')]).timestamp()
        if line.startswith('# opened ') and ' usb=1d6b:0104 ' in line:
            if self.console or self.handoff is None:
                raise SystemExit('unverified console')
            self.console = True
            return
        if not self.console:
            return
        if line.startswith(('# opened ', '# device disappeared', '# read error')):
            raise SystemExit('console lost, verify return')
        if FAULT.search(line):
            self.errors.add('abort signal')
        if 'K[' in line:
            record = re.fullmatch(r'\[[^]]+\] (?:~ # )?K\[ *[0-9]+\.[0-9]{6}\] (<[0-7]> .+)', line)
            before = self.events.count
            try:
                if not record or not self.watch:
                    raise ValueError
                message = record[1]
                self.events.feed(line)
                if self.events.count == before and (STORAGE.search(message) or MEDIA.search(message)):
                    if before or self.supplies >= len(SUPPLIES) or message != SUPPLIES[self.supplies]:
                        raise ValueError
                    self.supplies += 1
            except ValueError:
                self.errors.add('storage abort')
        try:
            prefix, body = line.split('] ', 1)
            body = body.removeprefix('~ # ')
            stamp = datetime.fromisoformat(prefix[1:]).timestamp()
            if self.last is not None and stamp < self.last:
                self.errors.add('clock regression')
            self.last = stamp
            if stamp < self.start or stamp-self.start > (60 if self.sent else 55):
                self.errors.add('deadline')
            if self.stamp is not None and stamp-self.stamp > 3:
                self.errors.add('thermal gap')
            if self.shell_stamp is not None and stamp-self.shell_stamp > 3 and (
                    not self.end or self.temp is None):
                self.errors.add('missing evidence')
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
                self.shell_stamp = stamp
            if 'BERLNA-DIAG: THERM ' in body:
                self.thermal(body, now, stamp)
            if body.startswith('>>> '):
                if body == '>>> ' + PROBE and not self.probe and self.ready is not None:
                    self.probe = True
                elif body == '>>> ' + RETURN and not self.sent:
                    self.sent = True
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
            if body.startswith('P9MAP '):
                if not self.battery or self.lun is not None or self.end:
                    raise ValueError
                self.lun = mapping(body)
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
        return self.inventory and self.summary and self.watch and self.end and self.temp is not None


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
    previous = ''
    if not replay and (not math.isfinite(baseline) or baseline > time.monotonic()):
        sys.exit('invalid disconnect baseline')
    if not replay and (not (root/'acm.cmd').is_fifo() or not (root/'acm.log').is_file()):
        sys.exit('capture unavailable')
    print('armed', flush=True)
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
                if state.errors or not state.complete():
                    sys.exit(', '.join(sorted(state.errors)) or 'incomplete inventory')
                print('console return, replay required' if not replay else 'capture verified')
                return
            if not replay and state.handoff is None and now >= limit:
                sys.exit('handoff timeout')
            state.feed(line, now)
        previous = log
        if replay:
            sys.exit(', '.join(sorted(state.errors)) or 'incomplete return')
        if state.handoff is not None:
            # Account for a delayed first poll without extending the live deadline.
            elapsed = max(0, time.time()-state.start)
            limit = min(state.handoff+55, now+55-elapsed)
            if state.stamp is not None and time.time()-state.stamp > 3:
                state.errors.add('thermal gap')
        if state.temp is not None and now-state.temp > 3:
            state.errors.add('thermal gap')
        if state.ready is not None and now-state.ready >= .25 and not returning:
            if log.count('opcode 0x04 for idn') > 24:
                state.errors.add('retry limit')
            if now-state.ready > 3 and (not state.end or state.temp is None):
                state.errors.add('missing evidence')
            if now >= limit:
                state.errors.add('deadline')
            if state.inventory and not state.complete():
                state.errors.add('incomplete inventory')
            if state.errors or state.inventory:
                print('RETURN', sorted(state.errors) or 'inventory result', flush=True)
                send(root/'acm.cmd', RETURN)
                returning = True
                until = min(now+5, limit+5)
            elif not probed:
                send(root/'acm.cmd', PROBE)
                probed = True
        if returning and now >= until:
            sys.exit('return unconfirmed, owner power key required')
        if not returning and now >= limit:
            sys.exit('no verified console, owner power key required')
        time.sleep(.04)


if __name__ == '__main__':
    directory = Path(sys.argv[1])
    offline = sys.argv[2] == '--replay'
    try:
        run(directory, 0 if offline else float(sys.argv[2]), offline)
    except (OSError, ValueError, OverflowError):
        sys.exit('capture or transport failure, verify return immediately')
