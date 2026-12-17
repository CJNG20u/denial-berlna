"""Compare FIT geometry against observed RAM boots. No device operations."""
import hashlib
import sys
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo / "scripts/firmware"))
from memory_contract import Fdt, parse_fit, verify_fit_hashes

prefix = 0x1af59d
page = 4096
# All endpoints here are exclusive. These are observations, not ABL source.
for start, end in [(0xae362000, 0xafffe1ee), (0xae363000, 0xafffedaa),
                   (0xae362000, 0xafffe372), (0xae2f4000, 0xafffe42e)]:
    if (end + page - 1) // page * page != 0xaffff000 or start % page:
        sys.exit("unexpected historical alignment")


def load(where, pins):
    for line in pins.read_text().splitlines():
        expected, filename = line.split()
        if hashlib.sha256((where / filename).read_bytes()).hexdigest() != expected:
            sys.exit(f"pin mismatch for {filename}")
    blob = (where / "payload.itb").read_bytes()
    fit = Fdt(blob)
    images = parse_fit(fit)
    verify_fit_hashes(fit, images)
    return blob, images


a, old = load(Path(sys.argv[1]), repo/"kernel/phase9/discovery-r2.sha256")
b, new = load(Path(sys.argv[2]), repo/"kernel/phase9/discovery-r3.sha256")
if any(old[k].data != new[k].data for k in ("kernel-1", "fdt-1")):
    sys.exit("unexpected kernel or DTB change")
if len(b) + prefix != 0xafffe42e - 0xae2f4000:
    sys.exit("size differs from observed boot 17")
for name, blob in (("r2", a), ("r3", b)):
    start = (0xaffff000 - prefix - len(blob)) & -page
    # Counterfactual only. We do not know the real ABL FDT address.
    candidate = start - 0x200000
    print(f"{name} modeled initrd {start:#x}, hypothetical FDT {candidate:#x}, "
          f"offset from ramoops end {candidate-0xae0c0000:+d} bytes")
