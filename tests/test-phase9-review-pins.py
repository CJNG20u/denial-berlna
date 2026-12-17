#!/usr/bin/env python3
"""Host-only tests for the fail-closed Phase 9 review pin gate."""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
tool = repo / "scripts/host/phase9-review-pins.py"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(pin, record, review):
    return subprocess.run(
        [sys.executable, "-I", str(tool), str(pin), str(record), str(review)],
        capture_output=True, text=True,
    )


with tempfile.TemporaryDirectory(prefix="p9-review-pins.") as tmp:
    root = Path(tmp)
    pin = root / "pins"
    record = root / "REVIEW-RECORD"
    review = root / "REVIEW-REPORT"
    record.write_bytes(b"signed owner record fixture\n")
    review.write_bytes(b"independent review fixture\n")

    pin.write_text("record pending\nreview pending\n")
    result = run(pin, record, review)
    assert result.returncode != 0 and "record pin" in result.stderr, result
    print("PASS pending pins refuse packaging")

    pin.write_text(f"record {digest(record.read_bytes())}\nreview {digest(review.read_bytes())}\n")
    result = run(pin, record, review)
    assert result.returncode == 0 and "PASS" in result.stdout, result
    print("PASS exact record and independent-review hashes")

    record.write_bytes(b"changed record\n")
    result = run(pin, record, review)
    assert result.returncode != 0 and "record digest mismatch" in result.stderr, result
    print("PASS changed owner record refused")

    record.write_bytes(b"signed owner record fixture\n")
    review.write_bytes(b"changed review\n")
    result = run(pin, record, review)
    assert result.returncode != 0 and "review digest mismatch" in result.stderr, result
    print("PASS changed independent report refused")

    pin.write_text(f"review {digest(review.read_bytes())}\nrecord {digest(record.read_bytes())}\n")
    result = run(pin, record, review)
    assert result.returncode != 0 and "record pin" in result.stderr, result
    print("PASS reordered pin entries refused")
