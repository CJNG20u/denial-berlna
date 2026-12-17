"""Read-only ACM receiver for the qualification guard after RAM handoff only."""
import math
import os
import re
import select
import time

BOARD = {'xo-thermal', 'quiet-thermal', 'sdm-skin-thermal', 'chg-skin-thermal'}
GPU = {'gpuss0-thermal', 'gpuss1-thermal'}
ZONES = BOARD | GPU | {'pm7325-thermal', 'qcom-battmgr-bat'}


class Guard:
    """A failed or incomplete stream never certifies shutdown or USB return."""
    def __init__(self, handoff, uptime):
        if not math.isfinite(handoff) or not math.isfinite(uptime) or uptime <= 0:
            raise ValueError('handoff')
        self.start = self.last = handoff
        self.up = uptime
        self.deadline = handoff+10
        self.rows = 0
        self.failed = self.complete = False

    def check(self, now):
        if self.failed or self.complete or not self.last <= now <= min(self.deadline, self.start+100):
            self.failed = True
            raise ValueError('telemetry deadline')

    def feed(self, raw, now):
        self.check(now)
        self.failed = True
        if len(raw) > 512 or not raw.endswith(b'\n'):
            raise ValueError('record')
        line = raw.decode('ascii').removesuffix('\n').removesuffix('\r')
        if line == 'P10 GUARD limit':
            if (self.rows < 31 or not 89 <= self.up-self.entry_up <= 93 or
                    not 88 <= now-self.entry_time <= 95):
                raise ValueError('unexpected trial limit')
            self.complete, self.failed = True, False
            return
        phase = 'running' if self.rows else 'entry'
        pattern = r'P10 GUARD '+phase+r' ([0-9]+\.[0-9]{2})((?: [a-z0-9-]+=[1-9][0-9]{4}){8})'
        row = re.fullmatch(pattern, line)
        if not row:
            raise ValueError('unexpected record')
        up = float(row[1])
        if not 0 < up-self.up <= (3 if self.rows else 10):
            raise ValueError('stale device clock')
        temps = {k:int(v) for k,v in (item.split('=') for item in row[2].split())}
        if (temps.keys() != ZONES or temps['pm7325-thermal'] != 37000 or
                not 10000 <= temps['qcom-battmgr-bat'] <= (43999 if self.rows else 40000) or
                any(not 10240 <= temps[k] <= (44999 if self.rows else 40960) for k in BOARD) or
                any(not 10000 <= temps[k] <= (79999 if self.rows else 55000) for k in GPU)):
            raise ValueError('unsafe or missing zone')
        self.last, self.up, self.deadline = now, up, now+3
        if not self.rows:
            self.entry_up, self.entry_time = up, now
        self.rows += 1
        self.failed = False

    def receive(self, fd):
        # The caller owns the already selected raw stream. Never send commands.
        buf = bytearray()
        try:
            while True:
                now = time.monotonic()
                self.check(now)
                if not select.select([fd], [], [], max(0,min(self.deadline,self.start+100)-now))[0]:
                    raise ValueError('silent link')
                data = os.read(fd,4096)
                if not data:
                    raise ValueError('link lost')
                buf.extend(data)
                while b'\n' in buf:
                    end = buf.index(10)+1
                    self.feed(bytes(buf[:end]),time.monotonic())
                    del buf[:end]
                if self.complete:
                    if buf:
                        self.failed = True
                        raise ValueError('trailing data')
                    return
                if len(buf) > 512:
                    raise ValueError('oversize')
        except BaseException:
            self.failed = True
            raise
