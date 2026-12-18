#!/usr/bin/env python3
"""Stage the isolated #24 monitor adapted for the Phonewave rescue path.

The boot image is unchanged from the review candidate except for the minimal
ramdisk hook that emits the reviewed markers. This host bundle pins the same
monitor, classifier and ACM logger, and patches monitor.py to:
  - accept the single expected ext4 probe failure on f2fs stock userdata;
  - complete on the fixed probe result after the watched 35 denials and two
    supply notices, rather than an inventory marker;
  - hold three seconds after shell readiness so the rescue screen is visible
    while thermal monitoring continues.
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

EXT4_LINE = ("EXT4_PROBE = (r'\\[[^]]+\\] (?:~ # )?K\\[ *[0-9]+\\.[0-9]{6}\\] '\n"
             "              r\"<3> EXT4-fs \\(sd[a-f]27\\): VFS: Can't find ext4 filesystem\")\n"
             "EXT4_MSG = r\"<3> EXT4-fs \\(sd[a-f]27\\): VFS: Can't find ext4 filesystem\"")

K_BLOCK_OLD = """        if 'K[' in line:
            record = re.fullmatch(r'\\[[^]]+\\] (?:~ # )?K\\[ *[0-9]+\\.[0-9]{6}\\] (<[0-7]> .+)', line)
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
                self.errors.add('storage abort')"""

K_BLOCK_NEW = """        if 'K[' in line:
            record = re.fullmatch(r'\\[[^]]+\\] (?:~ # )?K\\[ *[0-9]+\\.[0-9]{6}\\] (<[0-7]> .+)', line)
            before = self.events.count
            try:
                if not record or not self.watch:
                    raise ValueError
                message = record[1]
                if ext4:
                    if not re.fullmatch(EXT4_MSG, message):
                        raise ValueError
                else:
                    self.events.feed(line)
                    if self.events.count == before and (STORAGE.search(message) or MEDIA.search(message)):
                        if before or self.supplies >= len(SUPPLIES) or message != SUPPLIES[self.supplies]:
                            raise ValueError
                        self.supplies += 1
            except ValueError:
                self.errors.add('storage abort')"""


def patched_monitor(data: bytes) -> bytes:
    body = data.decode()
    replacements = [
        ("from phase9_events import DiscoveryEvents, STORAGE",
         "from phase9_events import DiscoveryEvents, EXPECTED, STORAGE"),
        ("FAULT = re.compile(r'WARNING:|BERLNA-KWATCH gap|I/O error|SMMU.*fault|unhandled context|'\n"
         "                   r'Kernel panic|BUG:|Oops:|START_STOP failed|EXT4-fs|# cmd NOT sent|'\n"
         "                   r'# incomplete ACM record|DIAG-SUMMARY errors=[1-9]|BERLNA-DIAG: ERROR|\\ufffd', re.I)",
         "FAULT = re.compile(r'WARNING:|BERLNA-KWATCH gap|I/O error|SMMU.*fault|unhandled context|'\n"
         "                   r'Kernel panic|BUG:|Oops:|START_STOP failed|EXT4-fs|# cmd NOT sent|'\n"
         "                   r'# incomplete ACM record|DIAG-SUMMARY errors=[1-9]|BERLNA-DIAG: ERROR|\\ufffd', re.I)\n"
         + EXT4_LINE),
        ("        self.lun = None\n        self.gpu = []",
         "        self.lun = None\n        self.gpu = []\n        self.ext4 = 0"),
        ("        if FAULT.search(line):\n            self.errors.add('abort signal')",
         "        ext4 = re.fullmatch(EXT4_PROBE, line)\n"
         "        if ext4:\n"
         "            if self.ext4 or self.end:\n"
         "                self.errors.add('storage abort')\n"
         "            else:\n"
         "                self.ext4 += 1\n"
         "        elif FAULT.search(line):\n"
         "            self.errors.add('abort signal')"),
        (K_BLOCK_OLD, K_BLOCK_NEW),
        ("    def complete(self):\n"
         "        return self.inventory and self.summary and self.watch and self.end and self.temp is not None",
         "    def complete(self):\n"
         "        return (not self.errors and self.summary and self.watch and self.end and\n"
         "                self.temp is not None and self.supplies == 2 and\n"
         "                self.events.count == len(EXPECTED) and self.ext4 == 1)"),
        ("            if now-state.ready > 3 and (not state.end or state.temp is None):\n"
         "                state.errors.add('missing evidence')",
         "            if now-state.ready > 3 and not state.complete():\n"
         "                state.errors.add('missing evidence')"),
        ("            if state.inventory and not state.complete():\n"
         "                state.errors.add('incomplete inventory')\n"
         "            if state.errors or state.inventory:\n"
         "                print('RETURN', sorted(state.errors) or 'inventory result', flush=True)",
         "            if state.errors or (state.complete() and now-state.ready >= 3):\n"
         "                print('RETURN', sorted(state.errors) or 'rescue result', flush=True)"),
    ]
    for old, new in replacements:
        if body.count(old) != 1:
            raise ValueError(f'monitor layout changed ({body.count(old)}): {old[:60]!r}')
        body = body.replace(old, new)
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
