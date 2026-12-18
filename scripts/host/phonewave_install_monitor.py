"""One supervised installer stream. No device discovery, launch, or retry."""
import os
import re
import select
import stat
import time

from phase9_events import EXPECTED

DENIALS = tuple(row.removeprefix('<3> ').encode() for row in EXPECTED)
RTC_PAIR = (
    b'ufshcd-qcom 1d84000.ufshc: ufshcd_query_attr: opcode 0x04 for idn 15 failed, index 0, err = -1',
    b'ufshcd-qcom 1d84000.ufshc: ufshcd_update_rtc: Failed to update rtc -1',
)
UFS_PREFIX = b'ufshcd-qcom 1d84000.ufshc: '

def wb_group(idn, message):
    return (
        (UFS_PREFIX + b'ufshcd_query_flag: Sending flag query for idn '
         + idn + b' failed, err = -1',) * 3
        + (UFS_PREFIX + b'ufshcd_query_flag_retry: query flag, opcode 6, idn '
           + idn + b', failed with error -1 after 3 retries',
           UFS_PREFIX + message)
    )

WB_GROUPS = (
    wb_group(b'14', b'ufshcd_wb_toggle: Write Booster enabling failed -1'),
    wb_group(b'15', b'ufshcd_wb_toggle_buf_flush: WB-Buf Flush enabling failed -1'),
)

EARLY_NOTICES = {
    b'qcom-smem smem: Found an unknown type of DRAM info struct (size = 216)',
    b'msm_dpu ae01000.display-controller: no GPU device was found',
}

# ADC7 raw units (1024 counts per degC) in LEASE order: xo, quiet, sdm-skin,
# chg-skin. Match BERLNA_PHYSICAL_BOARD_MIN/MAX in
# tools/standalone/physical-abi.h and the kernel passive trip (45000) in
# kernel/phase8/berlna-thermal.dtsi. chg-skin's 37888/39936/41984 charge
# current trips remain active below this ceiling; the critical trip is 60000.
BOARD_MIN = 10240
BOARD_MAX = (45000, 45000, 45000, 45000)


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
        self.rtc = 0
        self.wb_pending = ()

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
                require(priority == 3)
                if self.wb_pending:
                    require(text == self.wb_pending[0])
                    self.wb_pending = self.wb_pending[1:]
                elif (self.started and self.denials == len(DENIALS) and
                        self.rtc < len(RTC_PAIR) and
                        (self.rtc == 1 or text == RTC_PAIR[0])):
                    require(text == RTC_PAIR[self.rtc])
                    self.rtc += 1
                elif self.challenges:
                    groups = [g for g in WB_GROUPS if text == g[0]]
                    require(len(groups) == 1)
                    require(all(row in DENIALS for row in groups[0]))
                    self.wb_pending = groups[0][1:]
                else:
                    require(not self.challenges)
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
        require(not self.wb_pending and self.rtc in (0, len(RTC_PAIR)))
        self.challenges.add(match[1])
        values = list(map(int, match[3].split()))
        require(values[4] == 37000 and
                all(BOARD_MIN <= x <= m for x, m in zip(values[:4], BOARD_MAX)) and
                10000 <= values[5] < 40000 and all(10000 <= x < 55000 for x in values[6:]))
        self.samples = (self.samples + [values])[-4:]
        if len(self.samples) == 4:
            for gpu in (6, 7):
                require(not all(a[gpu] < b[gpu] for a, b in zip(self.samples, self.samples[1:])))
        self.final = match[2] == b'finish'
        require(not self.final or len(self.samples) >= 2)
        return b'ACK ' + match[1] + b'\n'


def supervise(fd, log, state=None, before_ack=None):
    """Caller supplies exclusive raw duplex transport and a new private file."""
    st = os.fstat(log)
    require(stat.S_ISREG(st.st_mode) and st.st_mode & 0o077 == 0 and
            st.st_uid == os.getuid() and st.st_size == 0)
    if state is None:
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
        # Validate every complete buffered record before any ACK is sent, so a
        # STOP or fault that arrived with a lease is never acknowledged.
        acks = []
        while b'\n' in pending:
            end = pending.index(10) + 1
            ack = state.accept(bytes(pending[:end]))
            del pending[:end]
            if ack:
                acks.append(ack)
        if acks:
            os.fsync(log)
            require(time.monotonic() < min(stop, deadline))
            if before_ack is not None:
                before_ack()
            out = b''.join(acks)
            require(time.monotonic() < min(stop, deadline) and os.write(fd, out) == len(out))
            deadline = time.monotonic() + 3
        require(len(pending) <= 8194)
    require(not pending)
    os.fsync(log)
