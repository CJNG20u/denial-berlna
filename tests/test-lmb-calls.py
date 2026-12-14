#!/usr/bin/env python3
"""Unit tests for tests/check-lmb-calls.py on synthetic AArch64 disassembly.

The "inverted" fixture has the shape of the Phase 5F board_late_init():
    bl lmb_alloc_mem; cbnz w0, <continue>; mov w20, #-12; ...; ret
"""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lmbcalls", ROOT / "tests/check-lmb-calls.py")
lc = importlib.util.module_from_spec(spec)
sys.modules["lmbcalls"] = lc  # dataclasses need the module registered
spec.loader.exec_module(lc)

ALLOC_ENV_OK = """
0000000000003000 <berlna_alloc_env>:
    3000:\tstp\tx29, x30, [sp, #-32]!
    3004:\tbl\t9000 <lmb_alloc_mem>
    3008:\tcbz\tw0, 3014 <berlna_alloc_env+0x14>
    300c:\tmov\tw0, #0xfffffff4            \t// #-12
    3010:\tb\t3020 <berlna_alloc_env+0x20>
    3014:\tldr\tx1, [sp, #24]
    3018:\tbl\t9100 <env_set_hex>
    301c:\tnop
    3020:\tldp\tx29, x30, [sp], #32
    3024:\tret
"""


def late_init(test: str, extra: str = "") -> str:
    return f"""
0000000000001000 <board_late_init>:
    1000:\tstp\tx29, x30, [sp, #-32]!
    1004:\tmov\tw0, #0x2                   \t// #2
    1008:\tbl\t9000 <lmb_alloc_mem>
{extra}    100c:\t{test}
    1010:\tmov\tw20, #0xfffffff4            \t// #-12
    1014:\tmov\tw0, w20
    1018:\tldp\tx29, x30, [sp], #32
    101c:\tret
    1020:\tldr\tx1, [sp, #24]
    1024:\tbl\t9100 <env_set_hex>
    1028:\tmov\tw0, #0x0                   \t// #0
    102c:\tldp\tx29, x30, [sp], #32
    1030:\tret
""" + ALLOC_ENV_OK


class CheckLmbCalls(unittest.TestCase):
    def test_phase5f_inverted_check_is_rejected(self):
        text = late_init("cbnz\tw0, 1020 <board_late_init+0x20>")
        with self.assertRaisesRegex(lc.CheckError, "success path"):
            lc.check(text, {})

    def test_correct_check_passes(self):
        text = late_init("cbz\tw0, 1020 <board_late_init+0x20>")
        report = lc.check(text, {"board_late_init:lmb_alloc_mem": 1})
        self.assertTrue(any("env_set_hex" in line for line in report))

    def test_sign_test_passes(self):
        text = late_init("tbz\tw0, #31, 1020 <board_late_init+0x20>")
        lc.check(text, {})

    def test_cmp_zero_branch_passes(self):
        text = late_init("b.eq\t1020 <board_late_init+0x20>",
                         "    100a:\tcmp\tw0, #0x0\n")
        lc.check(text, {})

    def test_result_copied_then_tested(self):
        text = late_init("cbz\tw19, 1020 <board_late_init+0x20>",
                         "    100a:\tmov\tw19, w0\n")
        lc.check(text, {})

    def test_result_overwritten_before_test_is_rejected(self):
        text = late_init("cbz\tw0, 1020 <board_late_init+0x20>",
                         "    100a:\tmov\tw0, #0x1                   \t// #1\n")
        # w0 is no longer the call result: the cbz does not test it.
        with self.assertRaises(lc.CheckError):
            lc.check(text, {})

    def test_untested_result_is_rejected(self):
        text = """
0000000000001000 <board_late_init>:
    1000:\tbl\t9000 <lmb_alloc_mem>
    1004:\tbl\t9100 <env_set_hex>
    1008:\tret
""" + ALLOC_ENV_OK
        with self.assertRaisesRegex(lc.CheckError, "not tested"):
            lc.check(text, {})

    def test_failure_path_returning_zero_is_rejected(self):
        text = """
0000000000001000 <board_late_init>:
    1000:\tbl\t9000 <lmb_alloc_mem>
    1004:\tcbz\tw0, 1010 <board_late_init+0x10>
    1008:\tmov\tw0, #0x0                   \t// #0
    100c:\tret
    1010:\tbl\t9100 <env_set_hex>
    1014:\tret
""" + ALLOC_ENV_OK
        with self.assertRaisesRegex(lc.CheckError, "can return 0"):
            lc.check(text, {})

    def test_missing_helper_and_wrong_counts_are_rejected(self):
        text = late_init("cbz\tw0, 1020 <board_late_init+0x20>").replace(ALLOC_ENV_OK, "")
        with self.assertRaisesRegex(lc.CheckError, "berlna_alloc_env: function not found"):
            lc.check(text, {})
        with self.assertRaisesRegex(lc.CheckError, "expected 6"):
            lc.check(late_init("cbz\tw0, 1020 <board_late_init+0x20>"),
                     {"board_late_init:berlna_alloc_env": 6})


if __name__ == "__main__":
    unittest.main()
