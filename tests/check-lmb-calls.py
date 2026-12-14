#!/usr/bin/env python3
"""Binary check of every 0-on-success allocation call in the berlna U-Boot.

Phase 5G found that patch 0004 tested "!lmb_alloc(...)" as a failure. That
compiled to "cbnz w0, <continue>; mov w20, #-12; ret": a successful
lmb_alloc_mem() made board_late_init() return -ENOMEM, and every physical boot
hung. Reading the source missed it, so this check reads the compiled code.

For each call to a function that returns 0 on success (lmb_alloc_mem,
berlna_alloc_env) inside the audited functions, the checker follows the
AArch64 control flow to the first test of the return value. It then checks:

  success (w0 == 0)  must be able to reach a "progress" call (env_set_hex, the
                     next allocation, memcpy/memmove) or return 0
  failure (w0 != 0)  must reach no progress call and never return 0

Usage:
  tests/check-lmb-calls.py <u-boot ELF> [--expect NAME=COUNT ...]
  tests/check-lmb-calls.py --text <objdump -d output> [...]

The objdump binary is $OBJDUMP, or aarch64-linux-gnu-objdump. Host-only. It
never runs the target code.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections import deque
from dataclasses import dataclass

ZERO_ON_SUCCESS = ("lmb_alloc_mem", "berlna_alloc_env")
PROGRESS = frozenset({"lmb_alloc_mem", "berlna_alloc_env", "env_set_hex",
                      "memcpy", "memmove"})
NORETURN = frozenset({"hang", "panic", "__stack_chk_fail", "do_reset",
                      "reset_cpu"})
AUDITED = ("board_late_init", "berlna_alloc_env", "do_abl_fit")
NO_DEST = re.compile(r"^(st[a-z0-9]*|cmp|cmn|tst|ccmp|ccmn|fcmp|fcmpe|b|b\..*|bl|blr|br|"
                     r"cbz|cbnz|tbz|tbnz|ret|nop|prfm|dmb|dsb|isb|hint|"
                     r"bti|paciasp|autiasp|msr|dc|ic|tlbi|sev|wfe|wfi|svc|hvc|smc|brk)$")
LINE = re.compile(r"^\s*([0-9a-f]+):\s+(\S+)(?:\s+(.*?))?\s*$")
FUNC = re.compile(r"^([0-9a-f]+) <([^>]+)>:$")
TARGET = re.compile(r"^([0-9a-f]+) <([^>+]+)(?:\+0x[0-9a-f]+)?>")
MAX_STEPS = 200000


class CheckError(Exception):
    pass


@dataclass
class Insn:
    addr: int
    op: str
    args: str


def parse(text: str) -> dict[str, list[Insn]]:
    funcs: dict[str, list[Insn]] = {}
    current = None
    for raw in text.splitlines():
        m = FUNC.match(raw.strip())
        if m:
            current = funcs.setdefault(m.group(2), [])
            continue
        m = LINE.match(raw)
        if m and current is not None:
            args = (m.group(3) or "").split("//")[0].strip()
            current.append(Insn(int(m.group(1), 16), m.group(2), args))
    return funcs


def reg_num(token: str) -> int | None:
    token = token.strip()
    m = re.fullmatch(r"[wx](\d+)", token)
    if m:
        return int(m.group(1))
    return None


def operands(args: str) -> list[str]:
    out, depth, cur = [], 0, ""
    for ch in args:
        if ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def dests(insn: Insn) -> set[int]:
    if NO_DEST.match(insn.op):
        return set()
    ops = operands(insn.args)
    n = 2 if insn.op in ("ldp", "ldnp", "ldpsw", "ldxp", "ldaxp") else 1
    regs = set()
    for tok in ops[:n]:
        r = reg_num(tok)
        if r is not None:
            regs.add(r)
    return regs


def branch_target(insn: Insn) -> tuple[int | None, str | None]:
    ops = operands(insn.args)
    if not ops:
        return None, None
    m = TARGET.match(ops[-1])
    if not m:
        return None, None
    return int(m.group(1), 16), m.group(2)


class Function:
    def __init__(self, name: str, insns: list[Insn]):
        if not insns:
            raise CheckError(f"{name}: no instructions")
        self.name = name
        self.insns = insns
        self.index = {i.addr: n for n, i in enumerate(insns)}

    def at(self, addr: int) -> int | None:
        return self.index.get(addr)

    def calls(self, callee: str) -> list[int]:
        found = []
        for n, insn in enumerate(self.insns):
            if insn.op == "bl":
                _, sym = branch_target(insn)
                if sym == callee:
                    found.append(n)
        return found

    # -- step 1: where does the return value get tested? ---------------------
    def split(self, call: int) -> tuple[set[int], set[int]]:
        """Return (success successors, failure successors) of a call."""
        success: set[int] = set()
        failure: set[int] = set()
        start = (call + 1, frozenset({0}), None)
        seen = set()
        work = deque([start])
        steps = 0
        while work:
            n, tracked, pending = work.popleft()
            if (n, tracked, pending) in seen:
                continue
            seen.add((n, tracked, pending))
            steps += 1
            if steps > MAX_STEPS or n >= len(self.insns):
                raise CheckError(f"{self.name}: call at {self.insns[call].addr:#x} runs off the function before its result is tested")
            if not tracked:
                raise CheckError(f"{self.name}: result of call at {self.insns[call].addr:#x} is overwritten before it is tested")
            insn = self.insns[n]
            ops = operands(insn.args)
            tgt, sym = branch_target(insn)
            tn = self.at(tgt) if tgt is not None else None
            first = reg_num(ops[0]) if ops else None
            if insn.op in ("cbz", "cbnz") and first in tracked:
                if tn is None:
                    raise CheckError(f"{self.name}: result test at {insn.addr:#x} leaves the function")
                if insn.op == "cbz":
                    success.add(tn); failure.add(n + 1)
                else:
                    success.add(n + 1); failure.add(tn)
                continue
            if insn.op in ("tbz", "tbnz") and first in tracked:
                bit = ops[1].lstrip("#")
                if int(bit, 0) not in (31, 63):
                    raise CheckError(f"{self.name}: result tested on bit {bit} at {insn.addr:#x}")
                if tn is None:
                    raise CheckError(f"{self.name}: result test at {insn.addr:#x} leaves the function")
                # Sign test: negative is failure. lmb_alloc_mem() never
                # returns a positive value, so non-negative means 0.
                if insn.op == "tbnz":
                    failure.add(tn); success.add(n + 1)
                else:
                    success.add(tn); failure.add(n + 1)
                continue
            if insn.op == "cmp" and first in tracked and len(ops) == 2 and \
                    ops[1] in ("#0x0", "#0", "wzr", "xzr"):
                work.append((n + 1, tracked, "cmp0"))
                continue
            if insn.op.startswith("b.") and pending == "cmp0":
                cond = insn.op[2:]
                if tn is None:
                    raise CheckError(f"{self.name}: result test at {insn.addr:#x} leaves the function")
                taken_ok = {"eq": True, "ne": False, "ge": True, "pl": True,
                            "lt": False, "mi": False}.get(cond)
                if taken_ok is None:
                    raise CheckError(f"{self.name}: unsupported result test b.{cond} at {insn.addr:#x}")
                (success if taken_ok else failure).add(tn)
                (failure if taken_ok else success).add(n + 1)
                continue
            if insn.op in ("ret", "br", "blr") or (insn.op == "b" and tn is None) or \
                    (insn.op == "bl" and sym in PROGRESS):
                raise CheckError(f"{self.name}: result of call at {self.insns[call].addr:#x} is not tested before {insn.op} at {insn.addr:#x}")
            new = set(tracked)
            if insn.op == "bl":
                new -= set(range(0, 19))
            else:
                d = dests(insn)
                if insn.op == "mov" and len(ops) == 2 and reg_num(ops[1]) in tracked:
                    new |= d
                else:
                    new -= d
            new_pending = None if (pending and insn.op in ("cmp", "cmn", "tst", "adds", "subs", "ands", "ccmp")) else pending
            new_t = frozenset(new)
            if insn.op == "b":
                work.append((tn, new_t, new_pending))
            elif insn.op.startswith("b.") or insn.op in ("cbz", "cbnz", "tbz", "tbnz"):
                work.append((n + 1, new_t, new_pending))
                work.append((tn, new_t, new_pending))
            else:
                work.append((n + 1, new_t, new_pending))
        if not success or not failure:
            raise CheckError(f"{self.name}: call at {self.insns[call].addr:#x}: no test of its result found")
        return success, failure

    # -- step 2: what can each side reach? ------------------------------------
    def reach(self, starts: set[int]) -> tuple[set[str], bool]:
        """Return (progress callees reached, can return 0)."""
        progress: set[str] = set()
        ret_zero = False
        seen = set()
        work = deque((n, False) for n in starts)
        steps = 0
        while work:
            n, zero = work.popleft()
            if (n, zero) in seen:
                continue
            seen.add((n, zero))
            steps += 1
            if steps > MAX_STEPS or n >= len(self.insns):
                raise CheckError(f"{self.name}: control flow runs off the function")
            insn = self.insns[n]
            ops = operands(insn.args)
            tgt, sym = branch_target(insn)
            tn = self.at(tgt) if tgt is not None else None
            if insn.op == "ret":
                ret_zero |= zero
                continue
            if insn.op == "br":
                raise CheckError(f"{self.name}: indirect branch at {insn.addr:#x}")
            if insn.op == "bl":
                if sym in PROGRESS:
                    progress.add(sym)
                    continue
                if sym in NORETURN:
                    continue
                work.append((n + 1, False))
                continue
            if insn.op == "blr":
                work.append((n + 1, False))
                continue
            if insn.op == "b":
                if tn is None:  # tail call
                    if sym in PROGRESS:
                        progress.add(sym)
                    continue
                work.append((tn, zero))
                continue
            if insn.op.startswith("b.") or insn.op in ("cbz", "cbnz", "tbz", "tbnz"):
                work.append((n + 1, zero))
                if tn is not None:
                    work.append((tn, zero))
                continue
            d = dests(insn)
            if 0 in d:
                zero = insn.op == "mov" and len(ops) == 2 and \
                    ops[1] in ("#0x0", "#0", "wzr", "xzr")
            work.append((n + 1, zero))
        return progress, ret_zero

    def audit(self) -> list[str]:
        lines = []
        for callee in ZERO_ON_SUCCESS:
            for call in self.calls(callee):
                addr = self.insns[call].addr
                success, failure = self.split(call)
                s_prog, s_zero = self.reach(success)
                f_prog, f_zero = self.reach(failure)
                where = f"{self.name}+{addr - self.insns[0].addr:#x} bl {callee}"
                if not (s_prog or s_zero):
                    raise CheckError(f"{where}: success path (0) reaches neither the next step nor return 0 (inverted check?)")
                if f_prog:
                    raise CheckError(f"{where}: failure path (nonzero) reaches {sorted(f_prog)} (inverted check?)")
                if f_zero:
                    raise CheckError(f"{where}: failure path (nonzero) can return 0")
                lines.append(f"{where}: success -> {sorted(s_prog) or ['return 0']}; failure -> stop")
        return lines


def check(text: str, expect: dict[str, int]) -> list[str]:
    funcs = parse(text)
    report = []
    for name in AUDITED:
        if name not in funcs:
            if name == "berlna_alloc_env" or name in expect:
                raise CheckError(f"{name}: function not found")
            continue
        fn = Function(name, funcs[name])
        report.extend(fn.audit())
    for key, want in expect.items():
        name, _, callee = key.partition(":")
        if name not in funcs:
            raise CheckError(f"{name}: function not found")
        got = len(Function(name, funcs[name]).calls(callee))
        if got != want:
            raise CheckError(f"{name} calls {callee} {got} times, expected {want}")
        report.append(f"{name} calls {callee} {got} times (expected)")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("elf", nargs="?")
    ap.add_argument("--text", help="read objdump -d output instead of an ELF")
    ap.add_argument("--expect", action="append", default=[],
                    help="FUNC:CALLEE=COUNT, e.g. board_late_init:berlna_alloc_env=6")
    args = ap.parse_args()
    if bool(args.elf) == bool(args.text):
        ap.error("give exactly one of ELF or --text")
    expect = {}
    for item in args.expect:
        key, _, count = item.partition("=")
        expect[key] = int(count)
    if args.text:
        with open(args.text, encoding="utf-8") as f:
            text = f.read()
    else:
        objdump = os.environ.get("OBJDUMP", "aarch64-linux-gnu-objdump")
        # GNU objdump honours only one --disassemble=SYM, so take everything.
        cmd = [objdump, "-d", "--no-show-raw-insn", args.elf]
        text = subprocess.run(cmd, check=True, capture_output=True,
                              text=True).stdout
    try:
        for line in check(text, expect):
            print(f"PASS  {line}")
    except CheckError as e:
        print(f"FAIL  {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
