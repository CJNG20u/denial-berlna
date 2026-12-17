"""Synthetic faults and optional private capture replay. No device access."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/host"))
from phase9_events import DiscoveryEvents, EXPECTED


def replay(lines):
    events = DiscoveryEvents()
    for line in lines:
        events.feed(line)
    events.finish()
    return events.count


def refused(lines):
    try:
        replay(lines)
    except ValueError:
        return
    raise AssertionError("unexpected event accepted")


lines = ["K[  1.0] " + message for message in EXPECTED]
assert replay(lines) == 35
for i, line in enumerate(lines):
    refused(lines[:i])
    refused(lines[:i] + [line.replace("-1", "-110")] + lines[i+1:])
    refused(lines[:i] + lines[i+1:])
    refused(lines[:i] + [line] + lines[i:])
for bad in ("<6> sd 0:0:0:0: [sda] Write Protect is off",
            "<3> ufshcd-qcom 1d84000.ufshc: unknown",
            "<4> scsi host0: reset", "<3> blk_update_request: I/O error"):
    refused(lines + ["K[  1.0] " + bad])
refused([line.replace("opcode 6", "opcode 7") for line in lines])
refused(lines + lines[-5:])
if len(sys.argv) == 2:
    with open(sys.argv[1], errors="replace") as capture:
        assert replay(capture) == 35
    print("PASS private boot 19 denial replay")
print("PASS bounded UFS denial and fault checks")
