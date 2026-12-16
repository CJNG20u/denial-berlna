#!/usr/bin/env bash
# Phase 8: checks for the display-first initramfs variant. HOST ONLY.
#
#   STATIC    build it (no touch firmware); the file set is the 5H set plus
#             exactly the Phase 8 additions; /init differs from the source by
#             the two hook lines; the added scripts carry no storage, flash or
#             reboot operation; the RAM-root step is gated on berlna.rootfs=1
#             and berlna.usbnet=1 and returns to the shell on every failure;
#             the boot watch only reads and never writes sysfs; /sbin/poweroff
#             powers off only for a kernel (PID 2 parent) request and is
#             BusyBox poweroff for everyone else
#   EMULATED  QEMU virt, emulation kernel, berlna.qemu_test=1 berlna.rootfs=1,
#             virtio-net standing in for NCM at the same addresses:
#               timeout   no server: ROOTFS-TIMEOUT, then the normal init end
#               corrupt   one flipped byte: ROOTFS-FAIL rc=5, init continues
#               every run: WATCH-START, THERM samples and the t0 state
#                         snapshot appear, and the QEMU-mode poweroff -f still
#                         powers down (wrapper passes PID 1's request through)
#               switch    synthetic root: PID 1 switches (kill -1 of the USB-mode
#                         children is not exercised: QEMU mode has none),
#                         marker history carried into the new root
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need qemu-system-aarch64 python3 cpio socat timeout
work=$(mktemp -d "${TMPDIR:-/tmp}/p8i.XXXXXX")
trap 'stop_pid "${srv:-}"; rm -rf -- "$work"' EXIT
cd "$REPO_ROOT"
kernel="$OUT_DIR/phase7-emu-kernel/Image"
scripts/host/phase8-initramfs.sh "$work/out" >/dev/null
ird="$work/out/initramfs-berlna-phase8.cpio.gz"
mkdir "$work/new" "$work/old"
(cd "$work/new" && zcat "$ird" | cpio -id --quiet --no-absolute-filenames 2>/dev/null || true)
(cd "$work/old" && zcat "$OUT_DIR/preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz" |
	cpio -id --quiet --no-absolute-filenames 2>/dev/null || true)
added=$(comm -13 <(cd "$work/old" && find . ! -type d | sort) <(cd "$work/new" && find . ! -type d | sort))
[[ $added == $'./usr/bin/berlna-kms-test\n./usr/bin/fetch-rootfs\n./usr/lib/berlna/boot-watch\n./usr/lib/berlna/rootfs-step' ]] ||
	die "unexpected file set: $added"
[[ -z $(comm -23 <(cd "$work/old" && find . ! -type d | sort) <(cd "$work/new" && find . ! -type d | sort)) ]] ||
	die "a 5H file is missing"
for f in $(cd "$work/old" && find . -type f ! -name init); do
	cmp -s "$work/old/$f" "$work/new/$f" || die "5H file changed: $f"
done
delta=$(diff "$work/old/init" "$work/new/init" | grep '^[<>]' || true)
[[ $delta == $'> [ -r /usr/lib/berlna/boot-watch ] && . /usr/lib/berlna/boot-watch && boot_watch_start\n> [ -r /usr/lib/berlna/rootfs-step ] && . /usr/lib/berlna/rootfs-step' ]] ||
	die "init differs by more than the two hook lines"
grep -A1 -xF 'marker "pseudo-fs-mounted"' "$work/new/init" | tail -1 | grep -qF 'boot_watch_start' ||
	die "the watch does not start right after pseudo-fs-mounted"
[[ -L $work/old/sbin/poweroff && -f $work/new/sbin/poweroff && ! -L $work/new/sbin/poweroff ]] ||
	die "/sbin/poweroff must replace the BusyBox link with the wrapper"
cmp -s "$work/new/sbin/poweroff" tools/boot-watch/poweroff || die "/sbin/poweroff differs from tools/boot-watch/poweroff"
cmp -s "$work/new/usr/lib/berlna/boot-watch" tools/boot-watch/boot-watch || die "boot-watch differs from source"
for l in $(cd "$work/old" && find . -type l ! -path ./sbin/poweroff); do
	[[ $(readlink "$work/old/$l") == $(readlink "$work/new/$l") ]] || die "5H link changed: $l"
done
echo "PASS file set: 5H plus the KMS test, fetcher, RAM-root step and boot watch; /sbin/poweroff wrapped; init differs by two hook lines"
for s in usr/lib/berlna/rootfs-step usr/bin/fetch-rootfs; do
	code=$(grep -vE '^\s*#' "$work/new/$s")
	if grep -nE '/dev/(block|sd[a-z]|mmcblk|ufs|nvme|mtd)|\bmkfs|\bmke2fs|\bfdisk|\bdd\b|\bflash|\bfastboot|\breboot\b|\bpoweroff\b' <<<"$code"; then
		die "$s contains a storage, flash, reboot or poweroff operation"
	fi
	if grep -oE 'mount -t [a-z]+' <<<"$code" | awk '{print $3}' | grep -vxE 'tmpfs'; then
		die "$s mounts something other than tmpfs"
	fi
done
step="$work/new/usr/lib/berlna/rootfs-step"
[[ $(grep -vE '^\s*#' "$step" | grep -m1 -E '\S' | tr -d '\t') == 'rootfs_step() {' ]] || die "step layout"
grep -A1 -m1 '^rootfs_step() {' "$step" | grep -qxF $'\tcmdline_has berlna.rootfs=1 || return 0' ||
	die "the step is not gated on berlna.rootfs=1 first"
grep -q 'needs berlna.usbnet=1' "$step" || die "the step does not require berlna.usbnet=1"
# Every exit from the step before switch_root is a return to the init.
[[ $(grep -cE '\bexit\b' "$step") == 0 ]] || die "the step can exit PID 1"
[[ $(grep -c 'exec switch_root' "$step") == 1 ]] || die "switch_root"
echo "PASS scripts: tmpfs only, no storage/flash/reboot, gated on berlna.rootfs=1 and usbnet, never exits PID 1"
w="$work/new/usr/lib/berlna/boot-watch"
code=$(grep -vE '^\s*#' "$w")
if grep -nE '/dev/(block|sd[a-z]|mmcblk|ufs|nvme|mtd)|\bmkfs|\bmke2fs|\bfdisk|\bdd\b|\bflash|\bfastboot|\breboot\b|\bpoweroff\b|\bmount\b|\bexit\b' <<<"$code"; then
	die "boot-watch contains a storage, flash, reboot, poweroff, mount or exit operation"
fi
# Writes only to /run, /dev/kmsg (marker) and the ACM tty; never to sysfs or debugfs.
if grep -nE '>>? *"?/(sys|proc)' <<<"$code"; then die "boot-watch writes to sysfs or procfs"; fi
if grep -oE '>>? *"?/[a-z]+' <<<"$code" | grep -vE '/(run|dev)$'; then die "boot-watch writes outside /run and /dev"; fi
pw="$work/new/sbin/poweroff"
code=$(grep -vE '^\s*#' "$pw" | grep -E '\S')
[[ $(sed -n 1,2p <<<"$code") == $'PATH=/bin:/sbin:/usr/bin:/usr/sbin\n[ "$PPID" = 2 ] || exec /bin/busybox poweroff "$@"' ]] ||
	die "/sbin/poweroff must pass every non-kernel caller to BusyBox first"
[[ $(grep -c 'busybox poweroff' <<<"$code") == 2 &&
	$(grep -v 'busybox poweroff' <<<"$code" | grep -vF 'marker "POWEROFF-REQUEST' | grep -c poweroff) == 0 && $(tail -1 <<<"$code") == 'exec /bin/busybox poweroff -f' ]] ||
	die "/sbin/poweroff may power off only at its end"
if grep -nE '/dev/(block|sd[a-z]|mmcblk|ufs|nvme|mtd)|\bdd\b|\bflash|\bfastboot|\breboot\b|\bmount\b|>>? *"?/(sys|proc)' <<<"$code"; then
	die "/sbin/poweroff contains a storage, flash, reboot, mount or sysfs write"
fi
echo "PASS boot watch reads only and writes /run, kmsg and ACM; /sbin/poweroff acts only for the kernel (PID 2) and ends in BusyBox poweroff -f"

[[ -f $kernel ]] || { echo "SKIP emulated runs: no emulation kernel"; exit 0; }
t=tools/rootfs-transfer
# A synthetic root whose "systemd" reports what it inherited, then powers off.
sr="$work/sroot"
mkdir -p "$sr"/{bin,usr/bin,usr/lib/systemd,etc,proc,sys,dev,run,var/log}
cp "$work/new/bin/busybox" "$sr/bin/busybox"
for a in sh cat ls grep wc poweroff sleep echo ps; do ln -s busybox "$sr/bin/$a"; done
echo 'ID=synthetic' >"$sr/etc/os-release"
printf '#!/bin/sh\n' >"$sr/usr/bin/deniald"
chmod 755 "$sr/usr/bin/deniald"
cat >"$sr/usr/lib/systemd/systemd" <<'EOF'
#!/bin/sh
echo "SWITCHED pid=$$ proc=$(ls /proc/self >/dev/null 2>&1 && echo ok) dev=$(ls /dev/console >/dev/null 2>&1 && echo ok) markers=$(grep -c BERLNA-DIAG /var/log/berlna-stage1-markers)"
ps
poweroff -f
EOF
chmod 755 "$sr/usr/lib/systemd/systemd"
# make-image.sh packs in a user namespace; a plain directory packs the same.
"$t/make-image.sh" "$sr" "$work/img" >/dev/null
port=$((20000 + RANDOM % 20000))
boot() { # NAME WAIT
	timeout -k 5 120 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 2048 -nographic -no-reboot \
		-kernel "$kernel" -initrd "$ird" \
		-append "console=ttyAMA0 berlna.qemu_test=1 berlna.rootfs=1 berlna.rootfs_wait=$2 panic=-1" \
		-netdev "user,id=n0,net=172.16.42.0/24,host=172.16.42.254,restrict=on,guestfwd=tcp:172.16.42.2:8080-cmd:socat - TCP:127.0.0.1:$port" \
		-device virtio-net-pci,netdev=n0 >"$work/$1.log" 2>&1 || true
	tr -d '\r' <"$work/$1.log" | grep -E 'ROOTFS-|fetch-rootfs:|SWITCHED|qemu-test-complete' | sed "s/^/[$1] /"
	grep -q 'BERLNA-DIAG: WATCH-START' "$work/$1.log" && grep -q 'BERLNA-DIAG: THERM up=' "$work/$1.log" &&
		grep -q 'BERLNA-DIAG: WATCH t0 bound' "$work/$1.log" || die "$1: boot watch did not start"
}
boot timeout 5
grep -q 'ROOTFS-TIMEOUT' "$work/timeout.log" && grep -q 'qemu-test-complete' "$work/timeout.log" ||
	die "timeout did not return to the init"
grep -q 'reboot: Power down' "$work/timeout.log" || die "QEMU-mode poweroff -f did not power down through the wrapper"
python3 -I "$t/serve.py" "$work/img" 127.0.0.1 "$port" --corrupt-at 100 2>"$work/serve1.log" &
srv=$!; sleep 1
boot corrupt 30
kill $srv; wait $srv 2>/dev/null || true
grep -q 'ROOTFS-FAIL rc=5' "$work/corrupt.log" && grep -q 'qemu-test-complete' "$work/corrupt.log" ||
	die "a corrupt image did not return to the init"
python3 -I "$t/serve.py" "$work/img" 127.0.0.1 "$port" 2>"$work/serve2.log" &
srv=$!; sleep 1
boot switch 30
kill $srv; wait $srv 2>/dev/null || true
srv=
grep -qE 'SWITCHED pid=1 proc=ok dev=ok markers=[1-9]' "$work/switch.log" ||
	die "PID 1 did not switch cleanly"
grep -q 'qemu-test-complete' "$work/switch.log" && die "init continued after switching"
echo "PASS emulated: timeout and corrupt image return to the init; verified root switched as PID 1 with markers; boot watch started in every run; PID 1 poweroff -f still powers down"

# Optional (PHASE8_REAL_ROOT=1): the real display-only root through the same
# PID-1 step into its systemd. QEMU has no DSI panel, so only the hand-off,
# the guard and the absence of the panel are observable.
[[ ${PHASE8_REAL_ROOT:-0} == 1 ]] || exit 0
img="${PHASE8_ROOT_IMAGE:-$OUT_DIR/phase8-rootfs/image}"
[[ -f $img/rootfs.manifest ]] || die "pack the root first (PHASE8_IMAGE=1 tests/check-phase8-rootfs.sh)"
python3 -I "$t/serve.py" "$img" 127.0.0.1 "$port" 2>"$work/serve3.log" &
srv=$!; sleep 1
log="$work/real.log"
timeout -k 5 600 qemu-system-aarch64 -M virt -cpu max -smp 4 -m 4096 -nographic -no-reboot \
	-kernel "$kernel" -initrd "$ird" \
	-append "console=ttyAMA0 berlna.qemu_test=1 berlna.rootfs=1 berlna.rootfs_wait=30 panic=-1" \
	-netdev "user,id=n0,net=172.16.42.0/24,host=172.16.42.254,restrict=on,guestfwd=tcp:172.16.42.2:8080-cmd:socat - TCP:127.0.0.1:$port" \
	-device virtio-net-pci,netdev=n0 >"$log" 2>&1 &
vm=$!
for _ in $(seq 580); do
	grep -q 'BERLNA-GUARD: STOP no thermal zones' "$log" && break
	kill -0 $vm 2>/dev/null || break
	sleep 1
done
kill $vm 2>/dev/null; wait $vm 2>/dev/null || true
kill $srv; wait $srv 2>/dev/null || true
srv=
tr -d '\r' <"$log" | grep -E 'ROOTFS-|SHA-256 verified|root ready|systemd\[1\]: systemd [0-9]|BERLNA-GUARD|Failed to start' | sed 's/^/[real] /' | head -30
grep -q 'ROOTFS-SWITCH' "$log" || die "real root: no switch"
grep -qE 'systemd\[1\]: systemd [0-9]' "$log" || die "real root: systemd did not start as PID 1"
grep -q 'BERLNA-GUARD: start' "$log" && grep -q 'BERLNA-GUARD: STOP no thermal zones' "$log" || die "real root: the session guard did not run"
if grep -qE "BERLNA-GUARD: ready|Started Denial phone session" "$log"; then die "unprotected session"; fi
echo "PASS emulated real root: verified transfer, PID-1 switch to systemd, session guard denied launch without thermal zones"
