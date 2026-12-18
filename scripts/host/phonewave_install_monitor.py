"""One supervised installer stream. No device discovery, launch, or retry."""
import os
import re
import select
import stat
import time

from phase9_events import EXPECTED

DENIALS = tuple(row.removeprefix('<3> ').encode() for row in EXPECTED)
EARLY_NOTICES = {
    b'qcom-smem smem: Found an unknown type of DRAM info struct (size = 216)',
    b'msm_dpu ae01000.display-controller: no GPU device was found',
}


def require(ok):
    if not ok:
        raise ValueError('installer supervision refused')


class Capture:
    def __init__(self):
        self.sequence = None
        self.started = self.final = self.done = False
        self.denials = 0
        self.notices = set()
        self.samples = []
        self.challenges = set()

    def accept(self, line):
        if line.endswith(b"\r\n"):
            line = line[:-2] + b"\n"
        require(not self.done and line.endswith(b'\n') and len(line) <= 8194)
        if self.final:
            require(line == b'P10 INSTALL COMPLETE readback=verified\n')
            self.done = True
            return
        if self.sequence is not None and re.fullmatch(rb' (DEVICE|SUBSYSTEM)=[^\n]*\n', line):
            return
        if line.startswith(b'K '):
            item = re.fullmatch(rb'K (\d+),(\d+),\d+,[^;\n]+;([^\n]*)\n', line)
            require(item)
            seq = int(item[2])
            require(seq == (0 if self.sequence is None else self.sequence + 1))
            self.sequence = seq
            text = item[3]
            require(not re.search(rb'BUG:|WARNING:|Oops:|Kernel panic|I/O error|P10 .*refused|thermal timeout|Call trace:', text))
            # UFS discovery can finish after PID 1 starts. Only the exact
            # ordered kernel denials may cross INIT, never the first ACK.
            priority = int(item[1])
            if priority % 8 <= 3:
                require(priority == 3 and not self.challenges)
                if not self.started and text in EARLY_NOTICES:
                    require(text not in self.notices)
                    self.notices.add(text)
                else:
                    require(self.denials < len(DENIALS) and text == DENIALS[self.denials])
                    self.denials += 1
            if text == b'BERLNA-DIAG: INSTALL INIT':
                require(not self.started)
                self.started = True
            return
        match = re.fullmatch(rb'LEASE ([0-9a-f]{16}) (sample|finish)((?: [0-9]{1,5}){8})\n', line)
        require(self.started and self.denials == len(DENIALS) and match and match[1] not in self.challenges)
        self.challenges.add(match[1])
        values = list(map(int, match[3].split()))
        require(all(10240 <= x <= 40960 for x in values[:4]) and values[4] == 37000
                and 10000 <= values[5] < 40000 and all(10000 <= x < 55000 for x in values[6:]))
        self.samples = (self.samples + [values])[-4:]
        if len(self.samples) == 4:
            for gpu in (6, 7):
                require(not all(a[gpu] < b[gpu] for a, b in zip(self.samples, self.samples[1:])))
        self.final = match[2] == b'finish'
        require(not self.final or len(self.samples) >= 2)
        return b'ACK ' + match[1] + b'\n'


def supervise(fd, log):
    """Caller supplies exclusive raw duplex transport and a new private file."""
    st = os.fstat(log)
    require(stat.S_ISREG(st.st_mode) and st.st_mode & 0o077 == 0 and
            st.st_uid == os.getuid() and st.st_size == 0)
    state = Capture()
    pending = bytearray()
    stop = time.monotonic() + 4500
    deadline = time.monotonic() + 20
    while not state.done:
        left = min(stop, deadline) - time.monotonic()
        require(left > 0 and select.select([fd], [], [], left)[0])
        data = os.read(fd, 65536)
        require(data and os.write(log, data) == len(data))
        pending.extend(data)
        while b'\n' in pending:
            end = pending.index(10) + 1
            ack = state.accept(bytes(pending[:end]))
            del pending[:end]
            if ack:
                os.fsync(log)
                require(time.monotonic() < min(stop, deadline) and os.write(fd, ack) == len(ack))
                deadline = time.monotonic() + 3
        require(len(pending) <= 8194)
    require(not pending)
    os.fsync(log)
