#!/usr/bin/env python3
"""Verify exact signed-review and independent-report pins for Phase 9 packaging."""
import hashlib
import re
import stat
import sys
from pathlib import Path

HEX = re.compile(r"[0-9a-f]{64}")


def fail(message):
    raise SystemExit(f"FAIL Phase 9 review pins: {message}")


def regular_bytes(path):
    path = Path(path)
    try:
        info = path.lstat()
    except OSError as exc:
        fail(f"{path.name}: {exc}")
    if not stat.S_ISREG(info.st_mode):
        fail(f"{path.name}: expected a regular non-symlink file")
    try:
        return path.read_bytes()
    except OSError as exc:
        fail(f"{path.name}: {exc}")


def parse(path):
    try:
        text = regular_bytes(path).decode("ascii")
    except UnicodeDecodeError:
        fail("pin file must contain ASCII")
    lines = text.splitlines()
    if len(lines) != 2:
        fail("pin file must contain exactly two lines")
    result = {}
    for line, expected in zip(lines, ("record", "review")):
        fields = line.split()
        if len(fields) != 2 or fields[0] != expected or not HEX.fullmatch(fields[1]):
            fail(f"{expected} pin is missing, malformed, or pending")
        result[expected] = fields[1]
    return result


def main(argv):
    if len(argv) != 3:
        fail("usage: PIN_FILE SIGNED_RECORD INDEPENDENT_REVIEW")
    pins = parse(argv[0])
    for key, path in (("record", argv[1]), ("review", argv[2])):
        actual = hashlib.sha256(regular_bytes(path)).hexdigest()
        if actual != pins[key]:
            fail(f"{key} digest mismatch")
    print("PASS Phase 9 record and independent-review pins")


if __name__ == "__main__":
    main(sys.argv[1:])
