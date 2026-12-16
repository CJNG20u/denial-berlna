#!/usr/bin/env bash
# Phase 8B: host checks for tools/kms-test/berlna-kms-test.c. HOST ONLY.
#
#   BUILD     host and static aarch64, -Werror, against the pinned UAPI
#   SELFTEST  pattern bounds and evdev parsing, natively and under qemu-user
#   STRICT    the host binary against tests/kms-stub.c, an LD_PRELOAD model of
#             the KMS ioctls (P8-1 review H1, M1): strict mode accepts exactly
#             "msm-kms" (msm.separate_gpu_kms=1) with a DSI connector and the
#             kept 1080x2460 mode through 300 flips; it refuses msm, other
#             names, other connectors and modes; an incomplete run is code 7;
#             the watchdog exits 9 with stdout blocked on a full pipe
#   EMULATED  one short QEMU virt boot (emulation kernel, copy of the 5H
#             initramfs, bochs-display sized 1080x2460):
#               - without --any it must refuse: no msm-kms card (code 2)
#               - with --any it keeps the running mode, flips 120 frames and
#                 a screendump shows the border and the four corner colours
#               - a synthetic evdev file reaches the touch summary
# Physical behaviour (msm, DSI, panel, digitizer) is NOT tested here.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need cc aarch64-linux-gnu-gcc qemu-aarch64-static qemu-system-aarch64 git socat python3 cpio timeout
work=$(mktemp -d "${TMPDIR:-/tmp}/kmst.XXXXXX")
trap 'stop_pid "${vm:-}"; rm -rf -- "$work"' EXIT
cd "$REPO_ROOT"
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
src=tools/kms-test/berlna-kms-test.c
kernel="$OUT_DIR/phase7-emu-kernel/Image"
mkdir -p "$work/include/drm"
for f in drm.h drm_mode.h; do
	git -C "$KERNEL_SRC" show "$pinned:include/uapi/drm/$f" |
		sed -E 's/\b(__user|__force|__iomem)\b//g' >"$work/include/drm/$f"
done
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -I"$work/include")
cc "${flags[@]}" -fsanitize=address,undefined "$src" -o "$work/kms-host"
aarch64-linux-gnu-gcc "${flags[@]}" -static "$src" -o "$work/berlna-kms-test"
file "$work/berlna-kms-test" | grep -q 'ARM aarch64.*statically linked' || die "not a static aarch64 binary"
echo "PASS build: host (ASan/UBSan) and static aarch64, -Werror, pinned UAPI"
"$work/kms-host" --selftest | grep -qx 'KMS-SELFTEST PASS'
qemu-aarch64-static "$work/berlna-kms-test" --selftest | grep -qx 'KMS-SELFTEST PASS'
rc=0; "$work/kms-host" --seconds 0 >/dev/null 2>&1 || rc=$?
((rc == 9)) || die "argument bounds not enforced (rc=$rc)"
echo "PASS selftest native and aarch64; argument bounds enforced"
# The stub cannot share a process with ASan: a plain host build for it.
cc "${flags[@]}" "$src" -o "$work/kms-plain"
cc "${flags[@]}" -shared -fPIC tests/kms-stub.c -o "$work/kstub.so" -ldl
python3 -I tests/test-kms-strict.py "$work/kms-plain" "$work/kstub.so" "$work"
echo "PASS strict host regressions: msm-kms accepted, 300 flips required, watchdog independent of stdout"

[[ -f $kernel ]] || { echo "SKIP emulated run: no emulation kernel at \$OUT_DIR/phase7-emu-kernel"; exit 0; }
mkdir "$work/ird"
(cd "$work/ird" && zcat "$OUT_DIR/preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz" |
	cpio -id --quiet --no-absolute-filenames 2>/dev/null || true)
install -m 0755 "$work/berlna-kms-test" "$work/ird/usr/bin/berlna-kms-test"
# Synthetic touches: (0,2459), (1079,0), (540,1230), then lift.
python3 -I - "$work/ird/touch.events" <<'PY'
import struct, sys
EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
ev = lambda t, c, v: struct.pack("<qqHHi", 0, 0, t, c, v)
out = b""
out += ev(EV_ABS, 0x39, 1) + ev(EV_KEY, 0x14a, 1)
for x, y in ((0, 2459), (1079, 0), (540, 1230)):
    out += ev(EV_ABS, 0x35, x) + ev(EV_ABS, 0x36, y) + ev(EV_SYN, 0, 0)
out += ev(EV_ABS, 0x39, -1) + ev(EV_KEY, 0x14a, 0) + ev(EV_SYN, 0, 0)
open(sys.argv[1], "wb").write(out)
PY
cat >"$work/ird/init" <<'EOF'
#!/bin/sh
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev
i=0; while [ ! -e /dev/dri/card0 ] && [ $i -lt 50 ]; do sleep 0.2; i=$((i+1)); done
berlna-kms-test --seconds 5 --frames 10; echo "TEST strict rc=$?"
berlna-kms-test --any --frames 120 --seconds 10; echo "TEST any rc=$?"
berlna-kms-test --any --touch /touch.events --frames 5 --seconds 2 | grep KMS-TOUCH-SUMMARY
echo "TEST hold"
berlna-kms-test --any --frames 100000 --seconds 12 >/dev/null
echo "TEST cleanup rc=$?"
printf '\033[2J\033[HBERLNA-CONSOLE-RESTORED' >/dev/tty0
sleep 5
poweroff -f
EOF
chmod 0755 "$work/ird/init"
python3 -I tools/rootfs-transfer/mkcpio.py "$work/ird" "$work/initrd.gz"
mon="$work/m.sock"
timeout -k 5 150 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1024 -nographic -no-reboot \
	-kernel "$kernel" -initrd "$work/initrd.gz" -append "console=ttyAMA0 rdinit=/init panic=-1" \
	-device bochs-display,xres=1080,yres=2460,romfile= -monitor "unix:$mon,server,nowait" \
	>"$work/console.log" 2>&1 &
vm=$!
for _ in $(seq 120); do grep -q 'TEST hold' "$work/console.log" && break; sleep 1; done
grep -q 'TEST hold' "$work/console.log" || { tail -30 "$work/console.log"; die "guest did not reach the test"; }
sleep 3
for shot in 1 2 3; do
	echo "screendump $work/shot$shot.ppm" | socat - "UNIX-CONNECT:$mon" >/dev/null
	sleep 0.4
done
for _ in $(seq 30); do grep -q 'TEST cleanup rc=7' "$work/console.log" && break; sleep 1; done
grep -q 'TEST cleanup rc=7' "$work/console.log" || die "hold run did not time out cleanly"
sleep 0.5
echo "screendump $work/console.ppm" | socat - "UNIX-CONNECT:$mon" >/dev/null
wait "$vm" || true
vm=
grep -E 'KMS-|TEST' "$work/console.log" | tr -d '\r'
grep -q 'TEST strict rc=2' "$work/console.log" || die "strict mode did not refuse a non-msm-kms card"
grep -q 'TEST any rc=0' "$work/console.log" || die "emulated KMS run failed"
grep -q 'KMS-MODE .*1080x2460.*(kept, not changed)' "$work/console.log" || die "mode not kept"
grep -q 'KMS-FLIP-OK frames=120' "$work/console.log" || die "flips"
grep -q 'KMS-TOUCH-SUMMARY contacts=3 x=0..1079 y=0..2459' "$work/console.log" || die "touch summary"
python3 -I - "$work"/shot{1,2,3}.ppm "$work/console.ppm" <<'PY' || die "screendump pattern"
import sys
d = open(sys.argv[1], "rb").read()
parts = d.split(b"\n", 3)
assert parts[0] == b"P6", parts[0]
w, h = map(int, parts[1].split()); px = parts[3]
assert (w, h) == (1080, 2460), (w, h)
at = lambda x, y: tuple(px[3 * (y * w + x): 3 * (y * w + x) + 3])
W, R, G, B, Y = (255,) * 3, (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)
checks = {"border TL": ((0, 0), W), "border BR": ((w - 1, h - 1), W), "border mid-left": ((3, h // 2), W),
          "TL red": ((68, 68), R), "TR green": ((w - 69, 68), G), "BL blue": ((68, h - 69), B),
          "BR yellow": ((w - 69, h - 69), Y)}
bad = {k: at(*p) for k, (p, want) in checks.items() if at(*p) != want}
assert not bad, bad
bars = [W, Y, (0, 255, 255), G, (255, 0, 255), R, B, (128, 128, 128)]
positions = []
for path in sys.argv[1:-1]:
    px = open(path, "rb").read().split(b"\n", 3)[3]
    assert len(px) == w*h*3
    band = [y for y in range(8, h-8) if at(w//2, y) == (0, 0, 0)]
    assert 32 <= len(band) <= 40 and band[-1]-band[0]+1 == len(band), band
    positions.append(band[0])
    row = 500 if 500 not in band else 1000
    assert [at(67 + 135*i, row) for i in range(8)] == bars
assert len(set(positions)) > 1, positions
px = open(sys.argv[-1], "rb").read().split(b"\n", 3)[3]
assert len(px) == w*h*3
assert any(px[:w*32*3]) and not any(px[w*64*3:]), "fbcon did not replace test bars"
print("PASS console text on cleared framebuffer after incomplete run")
print("PASS 1080x2460 border, corners, eight bars and moving band at rows", positions)
PY
echo "PASS emulated KMS: strict refusal, kept mode, 120 flips, pattern on screen, touch summary"
