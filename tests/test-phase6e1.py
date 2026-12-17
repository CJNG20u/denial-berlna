#!/usr/bin/env python3
"""Negative KTAP controls using the two real QEMU transcripts as fixtures."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/host"))
import phase6e1 as gate


def check(path, mode):
    gate.ktap(path, mode)
    original = path.read_text(errors="replace")
    legacy = mode == "LEGACY"
    diag = mode in ("TOUCHDIAG", "TOUCHCRC")
    first = ("not ok" if legacy else "ok") + (
        " 1 nvt_test_diag_clean" if diag else " 1 nvt_test_defer_without_panel")
    last = ("not ok" if legacy else "ok") + (
        " 1 nt36675_touchdiag" if diag else " 1 nt36675_lifecycle")
    mutations = {
        "missing": original.replace(first, "", 1),
        "duplicate": original.replace(first, first + "\n" + first, 1),
        "renumbered": original.replace(first, first.replace(" 1 ", " 2 "), 1),
        "extra failure": original + "\nnot ok 23 unexpected_case\n",
        "extra success": original + "\nok 2 unexpected_suite\n",
        "truncated": original.split(last)[0],
        "suite verdict": original.replace(last, "not ok 1 unexpected_suite", 1),
        "plan": original.replace("1..1\n", "1..2\n", 1),
        "totals": original.replace("# Totals: pass:", "# Totals: pass:9", 1),
        "warning": original + "\nWARNING: unexpected kernel warning\n",
        "extra UAF": original + "\nBUG: KASAN: slab-use-after-free in other+0x1/0x2\n",
    }
    if legacy:
        mutations["missing UAF"] = original.replace("BUG: KASAN:", "removed:")
        mutations["extra failed case"] = original.replace("ok 5 nvt_test", "not ok 5 nvt_test", 1)
        mutations["unexpected pass"] = original.replace(first, first[4:], 1)
        mutations["missing skip"] = original.replace(" # SKIP needs the 6E.1 lifecycle", "", 1)
    else:
        mutations["skip"] = original.replace(first, first + " # SKIP", 1)
        mutations["failure"] = original.replace(first, "not " + first, 1)
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        bad = Path(tmp) / "mutant.log"
        for name, text in mutations.items():
            if text == original:
                sys.exit(f"{mode}: mutation did not apply: {name}")
            bad.write_text(text)
            try:
                gate.ktap(bad, mode)
            except SystemExit as error:
                if error.code:
                    continue
            sys.exit(f"{mode}: accepted {name}")
    print(f"PASS {mode} rejected {len(mutations)} KTAP mutations")


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2])
