#!/usr/bin/env bash
# Host only. P8-G2 userspace (tools/g2) on top of P8-G1: the admission
# library with the two GPU TSENS zones, the G2 session guard, the GPU probe and
# its place in the rootfs step. With a G2 initramfs directory, also checks the
# archive against the sources and the pinned GPU firmware.
#   tests/check-phase8-g2.sh [G2_INITRAMFS_DIR]
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
pass=0
ok() { pass=$((pass + 1)); }
die2() { echo "FAIL $*"; exit 1; }

# --- 1. Static -----------------------------------------------------------
cp tools/g1/g1-admission "$work/adm"
patch -s --batch --fuzz=0 "$work/adm" <tools/g2/g1-admission-g2.patch
cp tools/rootfs-transfer/rootfs-step "$work/rootfs-step"
patch -s --batch --fuzz=0 "$work/rootfs-step" <tools/g1/rootfs-step-g1.patch
patch -s --batch --fuzz=0 "$work/rootfs-step" <tools/g2/rootfs-step-g2.patch
cp denial/berlna-display-only/usr/lib/berlna/session-guard "$work/guard-src"
patch -s --batch --fuzz=0 "$work/guard-src" <tools/g1/session-guard-g1.patch
patch -s --batch --fuzz=0 "$work/guard-src" <tools/g2/session-guard-g2.patch
sh -n "$work/adm"; sh -n "$work/rootfs-step"; sh -n tools/g2/g2-gpu-probe; bash -n "$work/guard-src"
bash -n tools/g2/session-g2.conf
for f in "$work/adm" tools/g2/g2-gpu-probe; do
	! grep -vE '^[[:space:]]*#' "$f" | grep -nE '>[[:space:]]*/(sys|proc|dev)|devmem|spmi|debugfs|scaling_|cur_state' ||
		die2 "$f writes the system"
done
# The probe touches only /run and the new root, and runs only msm-gpu-diag.
grep -E '^[^#]*\b(echo|cp|mv|rm|mkdir|install|timeout)\b' tools/g2/g2-gpu-probe | grep -vE '(marker|g2_software) "' |
	grep -vE '/run/gpu-|"\$1/|\$conf|msm-gpu-diag "\$1"|lib/firmware/qcom/a660_(sqe|gmu)' && die2 "probe side effect"
# The G2 session keeps no software override; G1's root config did set them.
! grep -E '^[^#]*(LIBGL_ALWAYS_SOFTWARE|MESA_LOADER_DRIVER_OVERRIDE|GBM_ALWAYS_SOFTWARE|LP_NUM_THREADS)' tools/g2/session-g2.conf
grep -qx 'DENIAL_DRM_DEVICE=/dev/dri/by-path/platform-ae01000.display-controller-card' tools/g2/session-g2.conf
# The probe runs after verification and cancellation, before the final admission and the switch.
awk '/rootfs-cancel/ && !c {c = NR} /g2_gpu_probe "\$new"/ {p = NR} /if ! g1_admit; then/ {a = NR} /exec switch_root/ {s = NR}
	END {exit !(c && p > c && a > p && s > a)}' "$work/rootfs-step" || die2 "probe order in the rootfs step"
echo "PASS static: patches apply on G1, parse, read-only library and probe, probe before the final admission"

# --- 2. Admission library (8 zones) --------------------------------------
busybox=
g2dir=${1:+$(realpath -e "$1")}
if [[ -n $g2dir ]]; then
	mkdir "$work/initrd"
	(cd "$work/initrd" && zcat "$g2dir/initramfs-berlna-phase8.cpio.gz" | cpio --quiet -id --no-absolute-filenames bin/busybox)
	busybox=$work/initrd/bin/busybox
fi
lib=$work/lib
sed "s|/run/|$work/f/run/|g;s|/proc/uptime|$work/f/uptime|g;s|/sys/class/thermal|$work/f/thermal|g" "$work/adm" >"$lib"
kw_good() {
	# The G1 fixture evidence (tests/check-phase8-g1.sh), unchanged.
	sed -n '/^kw_good() {/,/^}/p' tests/check-phase8-g1.sh | sed '1,2d;$d' | sed '$d'
}
row() { # UP CHG BAT [GPU0] [GPU1]
	echo "BERLNA-DIAG: THERM up=$1 xo-thermal=32000 quiet-thermal=30000 sdm-skin-thermal=33000 chg-skin-thermal=$2 pm7325-thermal=37000 qcom-battmgr-bat=$3 gpuss0-thermal=${4:-41000} gpuss1-thermal=${5:-41200} cdev=0,0,0,0,0"
}
markers_good() {
	row 1.00 59000 ERR; row 2.00 59100 ERR; row 5.00 59200 0; row 6.50 59000 28000
	row 9.10 31000 28100; row 10.10 31100 28200; row 20.00 31200 28300
}
live() { # CHG BAT GPU0 GPU1 [EXTRA]
	rm -rf "$work/f/thermal"
	local i=0 n v
	for n in xo-thermal:32000 quiet-thermal:30000 sdm-skin-thermal:33000 chg-skin-thermal:$1 \
		pm7325-thermal:37000 qcom-battmgr-bat:$2 gpuss0-thermal:$3 gpuss1-thermal:$4 ${5:-}; do
		mkdir -p "$work/f/thermal/thermal_zone$i"
		echo "${n%%:*}" >"$work/f/thermal/thermal_zone$i/type"
		echo enabled >"$work/f/thermal/thermal_zone$i/mode"
		v=${n#*:}
		[[ $v == ERR ]] || echo "$v" >"$work/f/thermal/thermal_zone$i/temp"
		i=$((i + 1))
	done
}
setup() {
	rm -rf "$work/f"; mkdir -p "$work/f/run"
	kw_good >"$work/f/run/kwatch"
	markers_good >"$work/f/run/markers"
	echo "25.00 40.00" >"$work/f/uptime"
	live 31000 28300 41000 41200
}
grep -q 'after-change raw=7200' <(kw_good) || die2 "G1 kwatch fixture not found"
run() { # NAME WANT(0 admit, 1 refuse) MUTATION [CALL]
	local sh rc
	for sh in /bin/sh ${busybox:+"$busybox sh"}; do
		setup; eval "$3"; rc=0
		$sh -c ". '$lib'; ${4:-g1_admit}" >/dev/null 2>&1 || rc=$?
		[[ $rc == 0 ]] || rc=1
		[[ $rc == "$2" ]] || die2 "admission $1 under $sh: rc=$rc want $2"
	done
	ok
}
mk() { sed -i "$1" "$work/f/run/markers"; }
run good 0 ':'
run g1-rows-6-zones 1 'mk "s/ gpuss0-thermal=[0-9]* gpuss1-thermal=[0-9]*//"'
run row-gpu-hot-entry 1 'mk "\$s/gpuss0-thermal=41000/gpuss0-thermal=55001/"'
run row-gpu-entry-edge 0 'mk "\$s/gpuss1-thermal=41200/gpuss1-thermal=55000/"'
run row-gpu-err 1 'mk "3s/gpuss0-thermal=41000/gpuss0-thermal=ERR/"'
run row-gpu-cold 1 'mk "3s/gpuss1-thermal=41200/gpuss1-thermal=9999/"'
run row-gpu-duplicate 1 'mk "3s/gpuss1-thermal=/gpuss0-thermal=/"'
run row-cpu-zone 1 'mk "3s/gpuss1-thermal=/cpu0-thermal=/"'
run row-extra-zone 1 'mk "3s/ cdev=/ cpu0-thermal=40000 cdev=/"'
run live-gpu-hot 1 'live 31000 28300 55001 41200'
run live-gpu-edge 0 'live 31000 28300 41000 55000'
run live-gpu-missing 1 'rm -r "$work/f/thermal/thermal_zone7"'
run live-cpu-zone 1 'live 31000 28300 41000 41200 cpu0-thermal:40000'
run live-gpu-err 1 'live 31000 28300 ERR 41200'
# admit-glink's running checks pass two limits; the GPU default is the 80 C running limit.
run running-default-ok 0 'live 31000 28300 79999 41200' 'g1_history 44999 44000 && g1_thermal 44999 44000'
run running-default-hot 1 'live 31000 28300 80001 41200' 'g1_history 44999 44000 && g1_thermal 44999 44000'
run running-row-hot 1 'mk "\$s/gpuss0-thermal=41000/gpuss0-thermal=80001/"' 'g1_history 44999 44000'
echo "PASS admission: $pass cases${busybox:+ (host sh and initramfs BusyBox)}"

# --- 3. G2 session guard ----------------------------------------------------
g=$work/g
mkdir -p "$g/proc" "$g/bin"
sed "s|/sys/|$g/sys/|g;s|/dev/kmsg|$g/kmsg|g;s|/proc/|$g/proc/|g" "$work/guard-src" >"$g/guard"
cat >"$g/bin/systemd-notify" <<'SH'
#!/bin/bash
echo "$1" >>"$G/notifications"
if [[ $1 == --ready ]]; then
	case "$fault" in
		gpu-hot) echo 80000 >"$G/sys/class/thermal/thermal_zone6/temp" ;;
		gpu-warm) echo 79999 >"$G/sys/class/thermal/thermal_zone7/temp" ;;
	esac
else
	exit 1
fi
SH
printf '#!/bin/bash\nexit 0\n' >"$g/bin/sleep"
chmod +x "$g/bin/"*
guard_case() { # FAULT REASON READY
	local i=0 type rc=0 t
	rm -rf "$g/sys"; : >"$g/notifications"
	echo 'MemAvailable: 1000000 kB' >"$g/proc/meminfo"
	for type in xo-thermal:37000 quiet-thermal:37000 sdm-skin-thermal:37000 chg-skin-thermal:37000 \
		pm7325-thermal:37000 qcom-battmgr-bat:28000 gpuss0-thermal:45000 gpuss1-thermal:45100; do
		z=$g/sys/class/thermal/thermal_zone$i
		mkdir -p "$z"
		echo "${type%%:*}" >"$z/type"; echo enabled >"$z/mode"; echo "${type#*:}" >"$z/temp"
		i=$((i + 1))
	done
	case "$1" in
		gpu-absent) rm -r "$g/sys/class/thermal/thermal_zone7" ;;
		gpu-entry) echo 55001 >"$g/sys/class/thermal/thermal_zone6/temp" ;;
		gpu-entry-ok) echo 55000 >"$g/sys/class/thermal/thermal_zone6/temp" ;;
		cpu-zone) mkdir -p "$g/sys/class/thermal/thermal_zone8"; echo cpu0-thermal >"$g/sys/class/thermal/thermal_zone8/type"
			echo enabled >"$g/sys/class/thermal/thermal_zone8/mode"; echo 40000 >"$g/sys/class/thermal/thermal_zone8/temp" ;;
	esac
	env -i PATH="$g/bin:/usr/bin:/bin" G="$g" fault="$1" timeout 3 bash "$g/guard" >"$g/log" 2>&1 || rc=$?
	[[ $rc == 1 && $(grep -cx -- --ready "$g/notifications" || :) == "$3" ]] && grep -Fq "STOP $2" "$g/log" ||
		{ cat "$g/log"; die2 "guard $1"; }
	ok
}
pass=0
guard_case gpu-absent 'missing gpuss1-thermal' 0
guard_case gpu-entry 'gpuss0-thermal entry 55001' 0
guard_case gpu-entry-ok 'watchdog notification' 1
guard_case gpu-hot 'gpuss0-thermal unsafe 80000' 1
guard_case gpu-warm 'watchdog notification' 1
guard_case cpu-zone 'unexpected zone cpu0-thermal' 0
echo "PASS G2 guard: $pass GPU-zone cases; board and battery rules are G1's (tests/check-phase8-g1.sh)"

# --- 4. GPU probe, stubbed -------------------------------------------------
p=$work/p
probe_case() { # NAME DIAG_INFO_RC DIAG_SUBMIT_RC WANT_MARKER WANT_CONF(g1|g2) [SETUP]
	rm -rf "$p"; mkdir -p "$p/bin" "$p/run" "$p/fw/qcom" "$p/new/etc/denial" "$p/lib"
	echo sqe >"$p/fw/qcom/a660_sqe.fw"; echo gmu >"$p/fw/qcom/a660_gmu.bin"
	echo 'export LIBGL_ALWAYS_SOFTWARE=1' >"$p/new/etc/denial/session.conf"
	cp tools/g2/session-g2.conf "$p/lib/session-g2.conf"
	cat >"$p/bin/msm-gpu-diag" <<SH
#!/bin/sh
echo "mode=\$1"; echo "result=\$1"
[ "\$1" = info ] && exit $2
exit $3
SH
	chmod +x "$p/bin/msm-gpu-diag"
	eval "${6:-:}"
	sed "s| /lib/firmware/qcom/a660| $p/fw/qcom/a660|g;s|/usr/lib/berlna/session-g2.conf|$p/lib/session-g2.conf|;s|/run/|$p/run/|g" \
		tools/g2/g2-gpu-probe >"$p/probe"
	env -i PATH="$p/bin:/usr/bin:/bin" sh -c "marker() { echo \"\$*\" >>'$p/log'; }; . '$p/probe'; g2_gpu_probe '$p/new'" ||
		die2 "probe $1 returned non-zero"
	grep -q "$4" "$p/log" || { cat "$p/log"; die2 "probe $1: no '$4'"; }
	if [[ $5 == g2 ]]; then
		cmp -s "$p/new/etc/denial/session.conf" tools/g2/session-g2.conf || die2 "probe $1: GPU session not installed"
	else
		if [[ -e $p/new/etc/denial/session.conf ]]; then
			# The G1 software session plus exactly the KMS-card render-device pin.
			printf '%s\n' 'export LIBGL_ALWAYS_SOFTWARE=1' \
				'DENIAL_RENDER_DEVICE=/dev/dri/by-path/platform-ae01000.display-controller-card' |
				cmp -s - "$p/new/etc/denial/session.conf" || die2 "probe $1: software session not G1 + pin"
		else
			grep -q 'render device not pinned' "$p/log" || die2 "probe $1: no pin warning"
		fi
	fi
	[[ ! -e $p/new/etc/denial/session.conf.g2 ]] || die2 "probe $1: temporary left"
	ok
}
pass=0
probe_case pass 0 0 'GPU-PROBE PASS info and submit' g2
probe_case info-fail 1 0 'GPU-PROBE FAIL info rc=1' g1
probe_case info-skip 2 0 'GPU-PROBE FAIL info rc=2' g1
probe_case submit-fail 0 1 'GPU-PROBE FAIL submit rc=1' g1
probe_case timeout 143 0 'GPU-PROBE FAIL info rc=143' g1
probe_case no-firmware 0 0 'GPU-PROBE SKIP firmware copy failed' g1 'rm "$p/fw/qcom/a660_gmu.bin"'
probe_case no-session 0 0 'GPU-PROBE FAIL session install' g1 'rm "$p/new/etc/denial/session.conf"'
probe_case diag-lines 0 0 'GPU-DIAG submit result=submit' g2
[[ -f $p/new/usr/lib/firmware/qcom/a660_sqe.fw && -f $p/new/usr/lib/firmware/qcom/a660_gmu.bin ]] || die2 "microcode not copied"
# timeout bounds a hung diag (BusyBox timeout in the initramfs exits 143, coreutils here 124).
# A diag blocked uninterruptibly in the kernel is not bounded by any signal (packet, residual risk).
rm -rf "$p"; mkdir -p "$p/bin"
printf '#!/bin/sh\nexec sleep 30\n' >"$p/bin/msm-gpu-diag"; chmod +x "$p/bin/msm-gpu-diag"
SECONDS=0
mkdir -p "$p/run"; sed "s/timeout 20 /timeout 1 /;s|/run/|$p/run/|g" tools/g2/g2-gpu-probe >"$p/probe"
grep -q 'timeout 20 msm-gpu-diag' tools/g2/g2-gpu-probe || die2 "probe time limit"
env -i PATH="$p/bin:/usr/bin:/bin" sh -c "marker() { :; }; . '$p/probe'; g2_gpu_run info; [ \$rc -ne 0 ]" || die2 "hung diag passed"
(( SECONDS < 5 )) || die2 "hung diag not bounded"
echo "PASS GPU probe: $pass cases; GPU session only after info and submit pass; every failure keeps the G1 software session, render device pinned to the KMS card; hung diag bounded"

# --- 5. Optional: the built G2 initramfs ------------------------------------
if [[ -n $g2dir ]]; then
	python3 -I - "$g2dir" "$work/adm" "$work/rootfs-step" "$work/guard-src" <<'PY'
import gzip, hashlib, pathlib, sys
d, adm, step, guard = sys.argv[1:]
data = gzip.open(pathlib.Path(d, "initramfs-berlna-phase8.cpio.gz")).read()
files, pos = {}, 0
while True:
    h = [int(data[pos + i:pos + i + 8], 16) for i in range(6, 110, 8)]
    pos += 110
    name = data[pos:pos + h[11] - 1].decode()
    if name == "TRAILER!!!":
        break
    pos = (pos + h[11] + 3) & ~3
    files[name] = (h[1], data[pos:pos + h[6]])
    pos = (pos + h[6] + 3) & ~3
def same(name, src, mode):
    m, b = files[name]
    assert b == pathlib.Path(src).read_bytes(), name
    assert m & 0o777 == mode, (name, oct(m))
same("usr/bin/berlna-kms-test", "tools/g1/admit-glink", 0o755)
same("usr/lib/berlna/g1-admission", adm, 0o644)
same("usr/lib/berlna/rootfs-step", step, 0o644)
same("usr/lib/berlna/session-guard-g1", guard, 0o755)
same("usr/lib/berlna/g2-gpu-probe", "tools/g2/g2-gpu-probe", 0o644)
same("usr/lib/berlna/session-g2.conf", "tools/g2/session-g2.conf", 0o644)
m, b = files["usr/bin/msm-gpu-diag"]
assert m & 0o777 == 0o755 and b[:4] == b"\x7fELF" and b[18] == 0xB7, "msm-gpu-diag"
gpu = {  # scripts/host/gpu-firmware.py pins (stock T1RMS33.1-110-17-12)
    "lib/firmware/qcom/sm7325/motorola/berlna/a660_zap.mdt": "48542b4a6ed00ff58dd632e6554abbac10eeee3a07c6677929d39a8c92538fa2",
    "lib/firmware/qcom/sm7325/motorola/berlna/a660_zap.b00": "ce73476cb8cf86abc79885ddc4e178dfa7884fc8f5ed7254b6d756a4244a23bf",
    "lib/firmware/qcom/sm7325/motorola/berlna/a660_zap.b01": "9c5afc4dac9472ef579c8c8fc9dc44eec5f97b49a8a29666806153664ace7e3e",
    "lib/firmware/qcom/sm7325/motorola/berlna/a660_zap.b02": "1a5fdbf458ea547c5459b301ab577a83461797b77bde9501fb48fc62d2d5f185",
    "lib/firmware/qcom/a660_sqe.fw": "f911a4badf7b56719cb130492bc39f9edb85335f54e8b4983b5c67eb9e6204bb",
    "lib/firmware/qcom/a660_gmu.bin": "6bb9360a1601253a86ee3ae1b9b916f5f1832a72d55e9b8573567f1740c94e2b",
}
pins = [l.split("  ") for l in pathlib.Path("tests/fixtures/adsp-17-8-2.sha256").read_text().splitlines()]
want = {f"lib/firmware/qcom/sm7325/motorola/berlna/{n}": h for h, n in pins}
want["lib/firmware/novatek/novatek_ts-NT36675-21061805-603a-berlna.bin"] = \
    "d7ff2fcb35eda51ea82f1757046593455bc38fd733a33acc6a2f98752239c538"
want.update(gpu)
fw = {k for k in files if k.startswith("lib/firmware/") and files[k][0] & 0o170000 == 0o100000}
assert fw == set(want), fw ^ set(want)
for n, h in want.items():
    m, b = files[n]
    assert hashlib.sha256(b).hexdigest() == h and m & 0o777 == 0o444, n
assert "usr/bin/berlna-adsp-start" not in files
print(f"PASS G2 initramfs: {len(files)} entries; G1 layer plus the G2 patches, probe, session and a static "
      f"aarch64 msm-gpu-diag; {len(want)} pinned firmware files (38 ADSP, touch, ZAP x4, SQE, GMU)")
PY
fi
echo "PASS check-phase8-g2"
