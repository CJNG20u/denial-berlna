"""Host-side regression cases against the private captured inventory."""
import runpy
import sys
from pathlib import Path

layout = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/host/phase9-layout.py"))
compare = layout["compare"]
raw = layout["load"](Path(sys.argv[1]))
compare(raw, raw)
compare(raw, b"\n".join(reversed(raw.splitlines())))
compare(raw, raw.replace(b"sde", b"sdz").replace(b"sdf", b"sde").replace(b"sdz", b"sdf"))
for changed in (
    raw.replace(b"userdata", b"persist"),
    raw.replace(b"237371371520", b"237371367424"),
    raw.replace(b"sde27", b"sde26"),
    raw.replace(b"sde27", b"sdf27"),
    raw.replace(b"sde27", b"sde28"),
    raw.replace(b"modemst2", b"unknown"),
    raw.replace(b"prodpersist", b"userdata"),
    raw.replace(b"1258291200", b"1258295296"),
    raw.split(b"\n", 1)[1],
    raw + raw,
):
    try:
        compare(raw, changed)
    except ValueError:
        continue
    raise AssertionError("accepted changed partition map")
print("PASS 3 valid layouts and 10 refusals")
