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
    def __init__(self, last_sample, uptime):
        # Anchor to the last validated pre-handoff THERM pair. The handoff
        # marker alone carries no device clock and must not reset freshness.
        if not math.isfinite(last_sample) or not math.isfinite(uptime) or uptime <= 0:
            raise ValueError('handoff')
        self.start = self.last = last_sample
        self.origin = self.up = uptime
        self.deadline = last_sample+3
        self.gpu = []
        self.rows = 0
        self.failed = self.limit_seen = False

    def check(self, now):
        if self.failed or self.limit_seen or not self.last <= now <= min(self.deadline, self.start+100):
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
            self.limit_seen, self.failed = True, False
            return
        phase = 'running' if self.rows else 'entry'
        pattern = r'P10 GUARD '+phase+r' ([0-9]+\.[0-9]{2})((?: [a-z0-9-]+=[1-9][0-9]{4}){8})'
        row = re.fullmatch(pattern, line)
        if not row:
            raise ValueError('unexpected record')
        up = float(row[1])
        if not 0 < up-self.up <= 3:
            raise ValueError('stale device clock')
        if abs((now-self.start)-(up-self.origin)) > 2:
            raise ValueError('cumulative clock divergence')
        temps = {k:int(v) for k,v in (item.split('=') for item in row[2].split())}
        if (temps.keys() != ZONES or temps['pm7325-thermal'] != 37000 or
                not 10000 <= temps['qcom-battmgr-bat'] < 40000 or
                any(not 10240 <= temps[k] <= 40960 for k in BOARD) or
                any(not 10000 <= temps[k] < 55000 for k in GPU)):
            raise ValueError('unsafe or missing zone')
        self.last, self.up, self.deadline = now, up, now+3
        self.gpu.append(tuple(temps[k] for k in sorted(GPU)))
        if len(self.gpu) >= 4 and any(a < b < c < d for a,b,c,d in zip(*self.gpu[-4:])):
            raise ValueError('rising GPU temperature')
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
                if self.limit_seen:
                    if buf:
                        self.failed = True
                        raise ValueError('trailing data')
                    return
                if len(buf) > 512:
                    raise ValueError('oversize')
        except BaseException:
            self.failed = True
            raise
