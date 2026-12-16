#!/usr/bin/env python3
# Usage: test-kms-strict.py BINARY KSTUB_SO WORKDIR. Host only, no device.
# Host strict-mode regressions (P8-1 review H1, M1) through tests/kms-stub.c.
import os, subprocess, sys, tempfile, time
binary, stub, work = sys.argv[1:4]
card = os.path.join(work, "card0")
def run(*args, discover=False, timeout=60, **envs):
    env = {"PATH": "/usr/bin:/bin", "LD_PRELOAD": stub, "KSTUB_LOG": os.path.join(work, "kstub.log")}
    env.update({k: str(v) for k, v in envs.items()})
    open(card, "wb").close()
    selection = [] if discover else ["--card", card]
    p = subprocess.run([binary, *selection, *args], env=env, capture_output=True,
                       text=True, timeout=timeout)
    return p.returncode, p.stdout
def expect(name, want_rc, got, *needles):
    rc, out = got
    missing = [n for n in needles if n not in out]
    if rc != want_rc or missing:
        sys.exit(f"FAIL {name}: rc={rc} (want {want_rc}) missing={missing}\n{out}")
    print(f"PASS {name}")
open(os.path.join(work, "kstub.log"), "w").close()
expect("strict msm-kms: kept 1080x2460, 300 flips", 0, run(),
       "driver=msm-kms", "KMS-CONNECTOR id=30 type=16 status=1",
       "1080x2460@144", "(kept, not changed)", "KMS-FLIP-OK frames=300 ", "KMS-DONE ok")
log = open(os.path.join(work, "kstub.log")).read()
assert "UNEXPECTED" not in log and "same=1" in log and "same=0" not in log, log
print("PASS strict scanout used SETCRTC with the running mode unchanged")
expect("eighth boot: card0 absent, card1 Writeback before DSI", 0,
       run("--seconds", "20", "--frames", "300", discover=True, KSTUB_CARD1=card),
       "KMS-OPEN /dev/dri/card1 driver=msm-kms", "KMS-CONNECTOR id=31 type=18",
       "KMS-CONNECTOR id=30 type=16", "KMS-FLIP-OK frames=300 ", "KMS-DONE ok")
expect("card1 Writeback without DSI refused", 3,
       run(discover=True, KSTUB_CARD1=card, KSTUB_CONNECTOR=18), "KMS-FAIL 3")
for name in ("msm", "bochs-drm", "msm-kms-x", "msm-km"):
    expect(f"strict refuses driver {name}", 2, run(KSTUB_DRIVER=name), "KMS-FAIL 2 no msm-kms KMS card")
expect("--any accepts another driver", 0, run("--any", "--frames", "10", KSTUB_DRIVER="bochs-drm"),
       "KMS-FLIP-OK frames=10 ")
expect("strict refuses a non-DSI connector", 3, run(KSTUB_CONNECTOR=15), "KMS-FAIL 3")
expect("strict refuses a non-panel mode", 4, run(KSTUB_H=2400), "KMS-FAIL 4")
# 300 flips at 20 Hz cannot finish in 2 s: failure 7, never KMS-FLIP-OK.
rc, out = run("--seconds", "2", KSTUB_FLIP_US=50000)
expect("incomplete run is failure 7", 7, (rc, out), "KMS-FAIL 7 incomplete:", "of 300 flips within 2 s")
assert "KMS-FLIP-OK" not in out and "KMS-DONE" not in out, out
# P8-1 re-review M1: the deadline applies when a flip completes, the final
# required flip included. Every flip below completes within the 1 s flip
# timeout; only the deadline can refuse them.
rc, out = run("--frames", "2", "--seconds", "1", KSTUB_FLIP_US=650000)
expect("late final flip (2 x 650 ms in 1 s) is failure 7", 7, (rc, out),
       "KMS-FAIL 7 incomplete: 1 of 2 flips within 1 s; flip 2 completed")
assert "KMS-FLIP-OK" not in out and "KMS-DONE" not in out, out
# Codex profile at the real 20 s / 300 settings: 298 x 63.5 ms, then 0.6 s and
# 0.9 s. The waits alone total 20.423 s, so frame 300 completes late.
t0 = time.monotonic()
rc, out = run(KSTUB_FLIP_US=63500, KSTUB_FLIP_US_AT="298=600000,299=900000")
expect("late final frame at 20 s / 300 frames is failure 7", 7, (rc, out),
       "KMS-FAIL 7 incomplete: 299 of 300 flips within 20 s; flip 300 completed")
assert "KMS-FLIP-OK" not in out and "KMS-DONE" not in out, out
print(f"PASS late final frame refused after {time.monotonic() - t0:.1f} s, no success marker")
# On-time control for the same mechanism: the final flip is slow but in time.
expect("slow but on-time final flip still passes", 0,
       run("--frames", "3", "--seconds", "2", KSTUB_FLIP_US_AT="2=700000"),
       "KMS-FLIP-OK frames=3 ", "KMS-DONE ok")
expect("stalled flips fail within 1 s", 7, run(KSTUB_STALL_AFTER=10),
       "KMS-FAIL 7 no flip completion within 1 s at frame 10")
# Watchdog with stdout on a full pipe that nobody drains: must end on its own.
r, w = os.pipe()
os.set_blocking(w, False)
try:
    while True:
        os.write(w, b"x" * 65536)
except BlockingIOError:
    pass
os.set_blocking(w, True)
open(card, "wb").close()
env = {"PATH": "/usr/bin:/bin", "LD_PRELOAD": stub, "KSTUB_STALL_AFTER": "0"}
t0 = time.monotonic()
p = subprocess.Popen([binary, "--card", card, "--seconds", "1", "--frames", "300"], stdout=w,
                     stderr=subprocess.DEVNULL, env=env)
os.close(w)
try:
    rc = p.wait(timeout=30)
except subprocess.TimeoutExpired:
    p.kill(); p.wait()
    sys.exit("FAIL watchdog: still blocked on a full stdout after 30 s")
elapsed = time.monotonic() - t0
os.close(r)
if rc != 9 or not 15 <= elapsed < 20:
    sys.exit(f"FAIL watchdog: rc={rc} after {elapsed:.1f} s (want 9 at ~16 s)")
print(f"PASS watchdog exits 9 after {elapsed:.1f} s with stdout blocked on a full pipe")
