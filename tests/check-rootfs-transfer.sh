#!/usr/bin/env bash
# Phase 7: the RAM root filesystem transfer (tools/rootfs-transfer), tested
# in EMULATION. QEMU virt with the emulation kernel and a copy of the 5H
# initramfs plus fetch-rootfs; virtio-net stands in for the USB NCM link
# (QEMU user networking, restrict=on: the guest reaches only the server
# port). Scenarios:
#   ok        synthetic root: download, verify, extract, report memory
#   resume    the server cuts the first download at 40%: wget -c resumes
#   corrupt   one flipped byte: refused at the SHA-256, both tmpfs gone
#   memory    512 MiB guest, larger manifest: refused before any download
#   errors    malformed manifest, exhausted retries, invalid tar, incomplete root
#   phone     the real minimal phone root (303 packages): switch_root to its
#             systemd (PHASE7_SKIP_PHONE=1 skips this slow case)
# PHASE7_ONLY=graphics runs the separate software-rendering root in RAM.
# PHASE7_ONLY=errors or phone selects a standalone group. PHASE7_SKIP_OK=1
# skips a completed baseline. PHASE7_LOGDIR selects an existing log parent.
# No device; the 5H snapshot is only read (its initramfs is copied).
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need timeout qemu-system-aarch64 python3 cpio gzip unshare socat
case ${PHASE7_ONLY:-all} in all|errors|phone|graphics) ;; *) die "invalid PHASE7_ONLY";; esac
work=$(mktemp -d "${TMPDIR:-/tmp}/rootfs-transfer.XXXXXXXX")
logs=$(mktemp -d "${PHASE7_LOGDIR:-${TMPDIR:-/tmp}}/transfer-logs.XXXXXXXX")
echo "Evidence: $logs"
stop_server() {
	if [[ -n ${srv:-} ]]; then
		kill "$srv" 2>/dev/null || true
		wait "$srv" 2>/dev/null || true
		srv=
	fi
}
cleanup() {
	stop_server
	rm -rf "$work"
}
trap cleanup EXIT
cd "$REPO_ROOT"
kernel="$OUT_DIR/phase7-emu-kernel/Image"
phone_root="$OUT_DIR/phase7-rootfs/root"
[[ -f $kernel ]] || die "build the emulation kernel first (emulation/build-emu-kernel.sh)"
t=tools/rootfs-transfer

# Test initramfs: the 5H one, plus fetch-rootfs and a test /init.
mkdir "$work/ird"
(cd "$work/ird" && zcat "$OUT_DIR/preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz" |
	cpio -id --quiet --no-absolute-filenames 2>/dev/null || true)
[[ -x $work/ird/bin/busybox ]] || die "5H initramfs did not unpack"
install -m 0755 "$t/fetch-rootfs" "$work/ird/usr/bin/fetch-rootfs"
# Test-only instrumentation in the guest's disposable tmpfs after verification.
# Observe the real launcher without adding a fake Qualcomm display.
cat >"$work/ird/inspect-root" <<'EOF'
cp /bin/busybox "$new/usr/bin/cmp" || exit 1
chmod 755 "$new/usr/bin/cmp" || exit 1
units="$new/etc/systemd/system"
cat >"$units/transfer-probe.service" <<'UNIT'
[Unit]
After=systemd-logind.service dbus.service denial.service
[Service]
Type=simple
StandardOutput=journal+console
ExecStart=/bin/bash /transfer-probe
UNIT
ln -s ../transfer-probe.service "$units/multi-user.target.wants/"
cat >"$new/transfer-probe" <<'PROBE'
sleep 40
systemctl --failed --no-legend --no-pager
systemctl show denial -p ActiveState -p SubState -p NRestarts
journalctl -b -u denial --no-pager -o cat | tail -15
free -m
if systemctl is-active --quiet dbus && systemctl is-active --quiet systemd-logind &&
   test -d /home/denial && /usr/bin/cmp -s -- /etc/os-release /etc/os-release; then
    echo "TRANSFER services ready"
else
    echo "TRANSFER services failed"
fi
PROBE
EOF
if [[ ${PHASE7_ONLY:-all} == graphics ]]; then
	# No USB gadget on virt. Keep the emulation overlay's ttyAMA0 console.
	sed -i '/^units=/,$d' "$work/ird/inspect-root"
	# Isolate the shell and test client from the optional first-run wizard.
	cat >>"$work/ird/inspect-root" <<'EOF'
rm -f "$new/etc/systemd/system/getty.target.wants/serial-getty@ttyGS0.service"
cat >"$new/usr/lib/tmpfiles.d/emulation-welcome.conf" <<'RULES'
d /home/denial/.config 0700 denial denial -
d /home/denial/.config/denial 0700 denial denial -
f /home/denial/.config/denial/welcome 0600 denial denial -
C /home/denial/.config/denial/settings.json 0600 denial denial - /usr/share/emu-settings.json
RULES
# Denial mobile enlarges clients again by 1.5. Keep the shell at 2.75,
# give applications the full logical width, and keep the VM awake.
cat >"$new/usr/share/emu-settings.json" <<'JSON'
{"version":1,"apps":{"scale":1.0},"power":{"idleDpmsTimeoutSeconds":900}}
JSON
EOF
fi
sed -i '/^\[ \$switch = 1 \]/r '"$work/ird/inspect-root" "$work/ird/usr/bin/fetch-rootfs"
grep -Fq 'cp /bin/busybox' "$work/ird/usr/bin/fetch-rootfs" || die "guest instrumentation missing"
cat >"$work/ird/init" <<'EOF'
#!/bin/sh
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev
mkdir -p /run; mount -t tmpfs -o mode=0755 tmpfs /run
ip link set lo up; ip link set eth0 up; ip addr add 10.0.2.15/24 dev eth0
mode=$(sed -n 's/.*fetchtest=\([a-z]*\).*/\1/p' /proc/cmdline)
echo "TEST mem_before $(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)"
if [ "$mode" = phone ]; then
	exec fetch-rootfs http://10.0.2.100:8080
else
	fetch-rootfs http://10.0.2.100:8080 --no-switch
	echo "TEST rc $?"
	echo "TEST mounts dl=$(grep -c ' /run/rootfs-dl ' /proc/mounts) new=$(grep -c ' /run/rootfs-new ' /proc/mounts)"
	echo "TEST mem_after $(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)"
fi
poweroff -f
EOF
chmod 0755 "$work/ird/init"
python3 -I "$t/mkcpio.py" "$work/ird" "$work/initrd.gz"

port=$((20000 + RANDOM % 20000))
serve() { # DIR [faults...]
	stop_server
	python3 -I "$t/serve.py" "$1" 127.0.0.1 "$port" "${@:2}" 2>"$work/serve.log" &
	srv=$!
	sleep 1
	kill -0 "$srv" || die "server startup failed"
}
if [[ ${PHASE7_ONLY:-all} == graphics ]]; then
	"$t/make-image.sh" "$OUT_DIR/phase7-emu/root" "$work/img-emu" >"$logs/emu-manifest"
	serve "$work/img-emu"
	python3 -I emulation/run-graphical-test.py "$kernel" "$work/initrd.gz" "$logs" "$port" | tee "$logs/results.txt"
	cp "$work/serve.log" "$logs/graphics-server.log"
	exit 0
fi

boot() { # MODE MEMORY TIMEOUT
	timeout -k 10 "$3" qemu-system-aarch64 -M virt -cpu max -smp 4 -m "$2" -nographic -no-reboot \
		-kernel "$kernel" -initrd "$work/initrd.gz" \
		-append "console=ttyAMA0 rdinit=/init fetchtest=$1 panic=-1" \
		-netdev "user,id=n0,restrict=on,guestfwd=tcp:10.0.2.100:8080-cmd:socat - TCP:127.0.0.1:$port" \
		-device virtio-net-pci,netdev=n0 >"$logs/console-$1.log" 2>&1 &
	local vm=$! rc=0
	if [[ $1 == phone ]]; then
		while kill -0 "$vm" 2>/dev/null; do
			if grep -Eq "TRANSFER services (ready|failed)" "$logs/console-$1.log"; then
				kill "$vm" 2>/dev/null || true
				break
			fi
			sleep 1
		done
	fi
	wait "$vm" || rc=$?
	stop_server
	cp "$work/serve.log" "$logs/$1-server.log"
	[[ $rc == 0 || ($1 == phone && $rc == 143) ]] || die "$1: QEMU status $rc"
	tr -d '\r' <"$logs/console-$1.log" >"$work/$1.log"
}
# fetch-rootfs also logs to /dev/kmsg, which shares the console: strip any
# kernel log text spliced onto a TEST line.
val() { sed -E 's/\[ *[0-9]+\.[0-9]+\].*//' "$work/$1.log" | sed -n "s/^TEST $2 //p" | tail -1 | sed 's/ *$//'; }

check_failure() {
	local a b
	[[ $(val "$1" rc) == "$2" && $(val "$1" mounts) == "dl=0 new=0" ]] ||
		die "$1: wrong status or leaked mount"
	grep -Fq "FAILED ($2): $3" "$work/$1.log" || die "$1: unexpected failure"
	a=$(val "$1" mem_before)
	b=$(val "$1" mem_after)
	[[ $a =~ ^[0-9]+$ && $b =~ ^[0-9]+$ ]] && (( a > 0 && b > a - 16384 )) ||
		die "$1: missing readings or memory not returned ($a -> $b KiB)"
	echo "PASS $1: $3 (rc $2), both mounts gone, MemAvailable $a -> $b KiB"
}

if [[ ${PHASE7_ONLY:-all} == all ]]; then
	# Synthetic root: what fetch-rootfs checks, and 48 MiB of random data.
	mkdir -p "$work/syn/usr/lib/systemd" "$work/syn/etc" "$work/syn/usr/bin"
	echo '#!/bin/true' >"$work/syn/usr/lib/systemd/systemd"
	echo 'NAME="synthetic"' >"$work/syn/etc/os-release"
	echo '#!/bin/true' >"$work/syn/usr/bin/deniald"
	head -c 50331648 /dev/urandom >"$work/syn/payload"
	"$t/make-image.sh" "$work/syn" "$work/img-syn" >/dev/null

	cp "$work/img-syn/rootfs.manifest" "$logs/synthetic-manifest"
	if [[ ${PHASE7_SKIP_OK:-0} != 1 ]]; then
		serve "$work/img-syn"
		boot ok 2048 600
		[[ $(val ok rc) == 0 && $(val ok mounts) == "dl=0 new=1" ]] || { tail -20 "$work/ok.log"; die "ok: rc $(val ok rc)"; }
		grep -q 'fetch-rootfs: SHA-256 verified' "$work/ok.log" || die "ok: not verified"
		echo "PASS ok: 48 MiB root downloaded, SHA-256 verified, extracted, archive tmpfs released; $(grep -m1 -o 'root ready.*' "$work/ok.log")"
	fi
	bytes=$(sed -n 's/^bytes=//p' "$work/img-syn/rootfs.manifest")
	serve "$work/img-syn" --cut-after $((bytes * 4 / 10))
	boot resume 2048 600
	[[ $(val resume rc) == 0 && $(val resume mounts) == "dl=0 new=1" ]] || { tail -20 "$work/resume.log"; die "resume: rc $(val resume rc)"; }
	grep -q 'fetch-rootfs: resuming at' "$work/resume.log" || die "resume: no resumed download"
	grep -q 'fetch-rootfs: SHA-256 verified' "$work/resume.log" || die "resume: not verified"
	grep -q 'GET /rootfs.tar.gz .*" 206 ' "$logs/resume-server.log" || die "resume: no ranged request"
	echo "PASS resume: cut at 40%, resumed with a Range request, verified ($(grep -m1 -o 'downloaded in [0-9]* attempt(s)' "$work/resume.log"))"

	serve "$work/img-syn" --corrupt-at $((bytes / 2))
	boot corrupt 2048 600
	check_failure corrupt 5 "SHA-256"
	sed -i 's/^installed_bytes=.*/installed_bytes=2147483648/' "$work/img-syn/rootfs.manifest"
	serve "$work/img-syn"
	boot memory 512 300
	check_failure memory 3 "not enough memory"
	if grep -q 'rootfs.tar.gz' "$work/serve.log"; then die "memory: the image was requested"; fi
	echo "PASS memory: 512 MiB guest refused a 2 GiB root before any image request"

fi

if [[ ${PHASE7_ONLY:-all} != phone ]]; then
	# Small independent fixtures. Leave out deniald so the final test fails
	# after extraction, with the new root already populated.
	mkdir -p "$work/bad/usr/lib/systemd" "$work/bad/etc"
	echo stub >"$work/bad/usr/lib/systemd/systemd"
	echo synthetic >"$work/bad/etc/os-release"
	"$t/make-image.sh" "$work/bad" "$work/errors" >"$logs/errors-manifest"
	manifest="$work/errors/rootfs.manifest"
	archive="$work/errors/rootfs.tar.gz"
	sed -i '/^installed_bytes=/d' "$manifest"
	serve "$work/errors"
	boot manifest 2048 120
	check_failure manifest 2 "bad sizes"
	! grep -q 'rootfs.tar.gz' "$logs/manifest-server.log" || die "manifest: image requested"

	cp "$logs/errors-manifest" "$manifest"
	truncate -s 0 "$archive"
	serve "$work/errors"
	boot retry 2048 120
	check_failure retry 4 "download incomplete after 5 attempts"
	[[ $(grep -c 'GET /rootfs.tar.gz ' "$logs/retry-server.log") == 5 ]] || die "retry count"

	head -c 1024 /dev/zero | tr '\0' x | gzip -n >"$archive"
	sed -i -e "s/^bytes=.*/bytes=$(stat -c %s "$archive")/" \
		-e "s/^sha256=.*/sha256=$(sha256sum "$archive" | cut -d' ' -f1)/" "$manifest"
	serve "$work/errors"
	boot extract 2048 120
	check_failure extract 6 "extraction"

	"$t/make-image.sh" "$work/bad" "$work/errors" >/dev/null
	serve "$work/errors"
	boot incomplete 2048 120
	check_failure incomplete 7 "root lacks /usr/bin/deniald"
fi

if [[ ${PHASE7_ONLY:-all} == errors || ${PHASE7_SKIP_PHONE:-0} == 1 ]]; then
	echo "SKIP phone root"
else
	[[ -d $phone_root ]] || die "build the phone root first (scripts/host/build-rootfs.sh)"
	SECONDS=0
	"$t/make-image.sh" "$phone_root" "$work/img-phone" >"$logs/phone-manifest"
	pack=$SECONDS
	serve "$work/img-phone"
	SECONDS=0
	boot phone 4096 600
	grep -q "TRANSFER services ready" "$work/phone.log" || die "phone: services failed"
	grep -q 'fetch-rootfs: SHA-256 verified' "$work/phone.log" || { tail -30 "$work/phone.log"; die "phone: not verified"; }
	grep -qE 'systemd\[1\]: systemd [0-9]+' "$work/phone.log" ||
		{ tail -30 "$work/phone.log"; die "phone: no switch to systemd"; }
	echo "PASS phone: $(sed -n 's/^bytes=//p' "$work/img-phone/rootfs.manifest") bytes (packed in ${pack}s)," \
		"verified, extracted and switched to its systemd in ${SECONDS}s (TCG); $(grep -m1 -o 'root ready.*' "$work/phone.log")"
fi
echo "PASS RAM root filesystem transfer (emulation)"
