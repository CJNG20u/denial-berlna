#!/usr/bin/env python3
"""EMULATION test of the Phase 5H Linux framebuffer breadcrumbs (kernel patch 0003).

Boots the built arm64 kernel + diagnostic initramfs directly on QEMU "virt"
with a DT that adds a no-map /reserved-memory region and a /chosen
simple-framebuffer inside it, then reads the frame back from guest RAM with the
QEMU monitor (pmemsave) and checks the six-band code pixel by pixel.

Proves on generic arm64 (NOT the phone):
  - the breadcrumb sequence 33..44 runs and the last code is drawn exactly;
  - a panic redraws the last code with magenta bands;
  - nothing is drawn when berlna.breadcrumb=1 is absent;
  - the frame is refused (and left untouched) if it is not inside a no-map
    region, overlaps ramoops, or has an unaligned base;
  - once simpledrm + fbcon register, breadcrumbs stop and do not overwrite the
    console.

Usage: tests/qemu-breadcrumb.py Image initramfs.cpio.gz
Host-only; never touches a device.
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QEMU = os.environ.get("QEMU", "qemu-system-aarch64")
MEM = 1024                      # MiB: RAM 0x40000000..0x80000000
FB_BASE = 0x7F000000
REGION = 0x100000               # no-map reserved region containing the frame
WIDTH, HEIGHT, STRIDE = 320, 240, 1280
FRAME = STRIDE * HEIGHT
WHITE, BLACK, MAGENTA = 0xFFFFFFFF, 0x00000000, 0xFFFF00FF
BASE_ARGS = ["-M", "virt", "-cpu", "max", "-smp", "2", "-m", str(MEM),
             "-nographic", "-no-reboot", "-nic", "none"]


def env():
    e = dict(os.environ)
    lib = os.environ.get("DENIAL_TOOLS_LIBDIR")
    if lib:
        e["LD_LIBRARY_PATH"] = lib + (":" + e["LD_LIBRARY_PATH"] if e.get("LD_LIBRARY_PATH") else "")
    return e


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, env=env(), **kw)


def make_dtb(work: Path, *, status="disabled", no_map=True, fb_base=FB_BASE,
             ramoops_over_fb=False) -> Path:
    base = work / "virt.dtb"
    if not base.exists():
        run([QEMU, *BASE_ARGS, "-machine", f"virt,dumpdtb={base}"])
    dts = run(["dtc", "-q", "-I", "dtb", "-O", "dts", str(base)]).stdout
    ramoops = ""
    if ramoops_over_fb:
        ramoops = f"""
		ramoops@{FB_BASE + 0x20000:x} {{
			compatible = "ramoops";
			reg = <0x0 {FB_BASE + 0x20000:#x} 0x0 0x40000>;
			record-size = <0x10000>;
			no-map;
		}};"""
    overlay = f"""
/ {{
	reserved-memory {{
		#address-cells = <2>;
		#size-cells = <2>;
		ranges;
		splash@{FB_BASE:x} {{
			reg = <0x0 {FB_BASE:#x} 0x0 {REGION:#x}>;
			{"no-map;" if no_map else ""}
		}};{ramoops}
	}};
	chosen {{
		#address-cells = <2>;
		#size-cells = <2>;
		ranges;
		framebuffer@{fb_base:x} {{
			compatible = "simple-framebuffer";
			reg = <0x0 {fb_base:#x} 0x0 {FRAME:#x}>;
			width = <{WIDTH}>;
			height = <{HEIGHT}>;
			stride = <{STRIDE}>;
			format = "a8r8g8b8";
			status = "{status}";
		}};
	}};
}};
"""
    src = work / "bc.dts"
    out = work / f"bc-{status}-{int(no_map)}-{fb_base:x}-{int(ramoops_over_fb)}.dtb"
    src.write_text(dts + overlay)
    run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", str(out), str(src)])
    return out


class Guest:
    """One QEMU run with a monitor socket for pmemsave."""

    def __init__(self, work: Path, name: str, image: str, initrd: str, dtb: Path,
                 append: str):
        self.log = work / f"{name}.log"
        self.mon_path = work / f"{name}.mon"
        self.work = work
        self.proc = subprocess.Popen(
            [QEMU, *BASE_ARGS, "-no-shutdown",
             "-monitor", f"unix:{self.mon_path},server=on,wait=off",
             "-kernel", image, "-initrd", initrd, "-dtb", str(dtb),
             "-append", append],
            stdout=open(self.log, "wb"), stderr=subprocess.STDOUT, env=env())

    def text(self) -> str:
        return self.log.read_bytes().decode("utf-8", "replace")

    def wait_for(self, pattern: str, timeout: float = 180) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if re.search(pattern, self.text(), re.M):
                return True
            if self.proc.poll() is not None:
                return bool(re.search(pattern, self.text(), re.M))
            time.sleep(0.5)
        return False

    def monitor(self, command: str) -> None:
        for _ in range(50):
            if self.mon_path.exists():
                break
            time.sleep(0.1)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(10)
            s.connect(str(self.mon_path))
            s.sendall(command.encode() + b"\n")
            time.sleep(1.0)

    def frame(self) -> bytes:
        dump = self.work / "frame.bin"
        dump.unlink(missing_ok=True)
        self.monitor(f'pmemsave {FB_BASE:#x} {FRAME} "{dump}"')
        for _ in range(50):
            if dump.exists() and dump.stat().st_size == FRAME:
                return dump.read_bytes()
            time.sleep(0.1)
        raise RuntimeError("pmemsave produced no frame")

    def stop(self) -> None:
        if self.proc.poll() is None:
            try:
                self.monitor("quit")
            except OSError:
                pass
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def bands(frame: bytes) -> list[set[int]]:
    rows = HEIGHT // 6
    out = []
    for band in range(6):
        chunk = frame[band * rows * STRIDE:(band + 1) * rows * STRIDE]
        out.append(set(struct.unpack(f"<{len(chunk) // 4}I", chunk)))
    return out


def expect_code(frame: bytes, code: int, on: int) -> str | None:
    for band, words in enumerate(bands(frame)):
        want = on if code & (1 << (5 - band)) else BLACK
        if words != {want}:
            return f"band {band}: {sorted(hex(w) for w in words)[:4]} != {want:#x}"
    return None


class Results:
    def __init__(self):
        self.fail = 0

    def check(self, name: str, ok: bool, what: str) -> None:
        print(f"{'PASS' if ok else 'FAIL'}  [{name}] {what}")
        if not ok:
            self.fail = 1


def main() -> int:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    image, initrd = sys.argv[1:]
    for tool in (QEMU, "dtc"):
        if not shutil.which(tool):
            print(f"SKIP  {tool} not installed")
            return 0
    r = Results()
    work = Path(tempfile.mkdtemp(prefix="bc-"))
    logdir = os.environ.get("QEMU_BREADCRUMB_LOGDIR")
    common = "console=ttyAMA0 berlna.qemu_test=1 panic=0 loglevel=7"
    try:
        # 1. Normal boot: codes 33..44 in order; the frame shows 44 (101100).
        g = Guest(work, "sequence", image, initrd, make_dtb(work),
                  common + " berlna.breadcrumb=1")
        done = g.wait_for(r"BERLNA-DIAG: qemu-test-complete")
        frame = g.frame() if done else b""
        g.stop()
        log = g.text()
        r.check("sequence", done, "kernel reached the initramfs and finished")
        r.check("sequence", "berlna-bc: frame 0x7f000000+0x4b000 height 240 stride 1280 validated" in log,
                "frame validated from the FDT")
        states = [int(s) for s in re.findall(r"berlna-bc: state (\d+)\r?$", log, re.M)]
        r.check("sequence", states == list(range(33, 45)), f"states in order: {states}")
        r.check("sequence", bool(frame) and expect_code(frame, 44, WHITE) is None,
                f"frame shows code 44 in white bands ({expect_code(frame, 44, WHITE) if frame else 'no frame'})")
        r.check("sequence", "Kernel panic" not in log, "no panic")

        # 2. Panic: the last code is redrawn with magenta bands. With rdinit
        #    pointing nowhere the kernel skips the initramfs init and panics in
        #    prepare_namespace() (no root device) right after state 43.
        g = Guest(work, "panic", image, initrd, make_dtb(work),
                  common + " berlna.breadcrumb=1 rdinit=/nonexistent init=/nonexistent")
        hit = g.wait_for(r"Kernel panic - not syncing")
        time.sleep(2)
        frame = g.frame() if hit else b""
        g.stop()
        r.check("panic", hit, "kernel panicked (no working init)")
        last = re.findall(r"berlna-bc: state (\d+)\r?$", g.text(), re.M)
        r.check("panic", last[-1:] == ["43"], f"last state before the panic is 43 ({last[-1:]})")
        r.check("panic", bool(frame) and expect_code(frame, 43, MAGENTA) is None,
                f"frame shows code 43 in magenta ({expect_code(frame, 43, MAGENTA) if frame else 'no frame'})")

        # 3. Without berlna.breadcrumb=1 nothing is validated or drawn.
        g = Guest(work, "off", image, initrd, make_dtb(work), common)
        done = g.wait_for(r"BERLNA-DIAG: qemu-test-complete")
        frame = g.frame() if done else b""
        g.stop()
        r.check("off", done and "berlna-bc" not in g.text(), "no breadcrumb activity without the parameter")
        r.check("off", bool(frame) and frame.count(b"\0") == len(frame), "frame memory untouched (still zero)")

        # 4. Refusals: each must log its reason and leave the frame untouched.
        for name, dtb, reason in (
            ("reject-mapped", make_dtb(work, no_map=False),
             "frame is not inside a no-map reserved-memory region"),
            ("reject-ramoops", make_dtb(work, ramoops_over_fb=True),
             "frame overlaps the kernel, FDT, initrd or ramoops"),
            ("reject-unaligned", make_dtb(work, fb_base=FB_BASE + 0x40),
             "framebuffer reg does not cover an aligned frame"),
        ):
            g = Guest(work, name, image, initrd, dtb, common + " berlna.breadcrumb=1")
            done = g.wait_for(r"BERLNA-DIAG: qemu-test-complete")
            log = g.text()
            g.stop()
            r.check(name, done and f"berlna-bc: {reason}; breadcrumbs off" in log,
                    f"refused: {reason}")
            r.check(name, not re.search(r"berlna-bc: state \d+", log), "nothing drawn")

        # 5. simpledrm + fbcon take over; later breadcrumbs are not drawn.
        g = Guest(work, "fbcon", image, initrd, make_dtb(work, status="okay"),
                  common + " berlna.breadcrumb=1 console=tty0")
        done = g.wait_for(r"BERLNA-DIAG: qemu-test-complete")
        g.stop()
        log = g.text()
        r.check("fbcon", done, "kernel reached the initramfs")
        r.check("fbcon", bool(re.search(r"simpledrm|simple-framebuffer", log)), "simpledrm bound the framebuffer")
        r.check("fbcon", "framebuffer driver owns the panel; not drawn" in log,
                "breadcrumbs stop once the framebuffer driver registered")
        r.check("fbcon", "berlna-bc: state 33" in log, "early breadcrumbs were drawn before the driver")
    finally:
        if logdir:
            for f in work.glob("*.log"):
                shutil.copy(f, Path(logdir) / f"qemu-breadcrumb-{f.name}")
        shutil.rmtree(work, ignore_errors=True)
    return r.fail


if __name__ == "__main__":
    sys.exit(main())
