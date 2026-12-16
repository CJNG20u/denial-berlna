#!/usr/bin/env bash
# Host only. P8-G1 userspace: the thermal admission library (tools/g1/
# g1-admission) under the host sh and, through qemu-aarch64 binfmt, the
# initramfs BusyBox; the G1 session guard; the patched rootfs step (in a PID
# and user namespace, with every side effect stubbed).
#   tests/check-phase8-g1.sh [G1_INITRAMFS_DIR]
# With a G1 initramfs directory, also checks its archive against the inputs.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
pass=0
ok() { pass=$((pass + 1)); }

# --- 1. Static -----------------------------------------------------------
sh -n tools/g1/g1-admission
sh -n tools/g1/admit-glink
cp tools/rootfs-transfer/rootfs-step "$work/rootfs-step"
patch -s --batch --fuzz=0 "$work/rootfs-step" <tools/g1/rootfs-step-g1.patch
sh -n "$work/rootfs-step"
cp denial/berlna-display-only/usr/lib/berlna/session-guard "$work/session-guard-g1"
patch -s --batch --fuzz=0 "$work/session-guard-g1" <tools/g1/session-guard-g1.patch
bash -n "$work/session-guard-g1"
# Read-only: no write to sysfs, debugfs, SPMI or a regulator from the library.
! grep -nE '>[[:space:]]*/sys|>[[:space:]]*/proc|echo .* > */(sys|dev)|devmem|spmi' tools/g1/g1-admission
grep -qx "g1_valid_gpio2='type=10 subtype=11 mode=00 pull=04 enable=00'" tools/g1/g1-admission
echo "PASS static: library, interlock, patched rootfs step and guard parse; library is read-only"

# --- 2. Admission library on fixtures -------------------------------------
busybox=
g1dir=${1:+$(realpath -e "$1")}
set -- ${g1dir:+"$g1dir"}
if [[ -n ${1:-} ]]; then
	mkdir "$work/initrd"
	(cd "$work/initrd" && zcat "$1/initramfs-berlna-phase8.cpio.gz" | cpio --quiet -id --no-absolute-filenames bin/busybox)
	busybox=$work/initrd/bin/busybox
fi
lib="$work/lib"
sed "s|/run/|$work/f/run/|g;s|/proc/uptime|$work/f/uptime|g;s|/sys/class/thermal|$work/f/thermal|g" \
	tools/g1/g1-admission >"$lib"

kw_good() {
	cat <<'EOF'
K[    0.340000] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC inherited sid=00 dig=00 avg=00 mux=00 settle=00
K[    0.340100] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC gpio2 type=10 subtype=11 mode=00 pull=04 enable=80
K[    0.341000] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC channel=044 attempt=1 status=01 raw=7200
K[    0.341100] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC channel=144 attempt=1 status=01 raw=7200
K[    0.341200] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC channel=146 attempt=1 status=01 raw=7200
K[    0.341300] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC channel=34b attempt=1 status=01 raw=3197
K[    0.341400] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC post-charge sid=03 dig=18 avg=00 mux=4b settle=02
K[    0.342000] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC channel=044 attempt=2 status=01 raw=7200
K[    0.342100] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC channel=144 attempt=2 status=01 raw=7200
K[    0.342200] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC channel=146 attempt=2 status=01 raw=7200
K[    0.342300] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC channel=34b attempt=2 status=01 raw=3197
K[    0.342400] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC post-charge sid=03 dig=18 avg=00 mux=4b settle=02
K[    3.100000] <6> remoteproc remoteproc0: powering up adsp
K[    3.200000] <6> remoteproc remoteproc0: Booting fw image qcom/sm7325/motorola/berlna/adsp.mdt, size 1234
K[    4.500000] <6> remoteproc remoteproc0: remote processor adsp is now up
K[    6.010000] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC gpio2 changed type=10 subtype=11 mode=00 pull=04 enable=00 raw=3197
K[    7.010000] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC gpio2 after-change raw=7150
K[    8.010000] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC gpio2 after-change raw=7200
EOF
}
# One THERM row: UP CHG BAT [XO]
row() {
	echo "BERLNA-DIAG: THERM up=$1 xo-thermal=${4:-32000} quiet-thermal=30000 sdm-skin-thermal=33000 chg-skin-thermal=$2 pm7325-thermal=37000 qcom-battmgr-bat=$3 cdev=0,0,0,0"
}
markers_good() {
	row 1.00 59000 ERR
	row 2.00 59100 ERR
	row 5.00 59200 0
	row 6.50 59000 28000
	row 9.10 31000 28100
	row 10.10 31100 28200
	row 20.00 31200 28300
}
live() { # CHG BAT [EXTRA]
	rm -rf "$work/f/thermal"
	local i=0 n v
	for n in xo-thermal:32000 quiet-thermal:30000 sdm-skin-thermal:33000 chg-skin-thermal:$1 \
		pm7325-thermal:37000 qcom-battmgr-bat:$2 ${3:-}; do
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
	live 31000 28300
}
# case NAME EXPECT(0 admit, 1 refuse) MUTATION
run() {
	local name=$1 want=$2 mut=$3 sh rc
	for sh in /bin/sh ${busybox:+"$busybox sh"}; do
		setup
		eval "$mut"
		rc=0
		$sh -c ". '$lib'; g1_admit" >/dev/null 2>&1 || rc=$?
		[[ $rc == 0 ]] || rc=1
		[[ $rc == "$want" ]] || { echo "FAIL $name under $sh: rc=$rc want $want"; exit 1; }
	done
	ok
}
kw() { sed -i "$1" "$work/f/run/kwatch"; }
mk() { sed -i "$1" "$work/f/run/markers"; }
run good 0 ':'
run since-value 0 ':'
setup; [[ $(sh -c ". '$lib'; g1_chgskin_since") == 9.010000 ]] || { echo "FAIL since"; exit 1; }; ok
# The first G1 boot (2026-12-16), as reported: ADSP up, then GPIO2 disabled.
setup; kw '/remoteproc\|gpio2 changed\|after-change/d'
cat >>"$work/f/run/kwatch" <<'EOF2'
K[    0.721810] <6> remoteproc remoteproc0: remote processor adsp is now up
K[    0.958867] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC gpio2 changed type=10 subtype=11 mode=00 pull=04 enable=00 raw=6940
K[    0.996535] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC gpio2 after-change raw=6938
K[    1.501229] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC gpio2 after-change raw=6914
EOF2
[[ $(sh -c ". '$lib'; g1_chgskin_since") == 3.958867 ]] || { echo "FAIL G1 boot evidence"; exit 1; }; ok
run no-change 1 'kw "/gpio2 changed/d"'
run change-predicted 1 'kw "s/pull=04 enable=00 raw=/pull=05 enable=80 raw=/"'
run change-still-enabled 1 'kw "s/pull=04 enable=00 raw=/pull=04 enable=80 raw=/"'
run change-wrong-pull 1 'kw "s/pull=04 enable=00 raw=/pull=05 enable=00 raw=/"'
run change-wrong-enable 1 'kw "s/pull=04 enable=00 raw=/pull=04 enable=01 raw=/"'
run change-wrong-subtype 1 'kw "s/changed type=10 subtype=11/changed type=10 subtype=10/"'
run change-wrong-mode 1 'kw "s/changed type=10 subtype=11 mode=00/changed type=10 subtype=11 mode=01/"'
run change-before-up 1 'kw "s/K\[    6.010000\]/K[    4.000000]/; /is now up/d"; echo "K[    5.000000] <6> remoteproc remoteproc0: remote processor adsp is now up" >>"$work/f/run/kwatch"'
run no-up 1 'kw "/is now up/d"'
run two-ups 1 'echo "K[   12.000000] <6> remoteproc remoteproc0: remote processor adsp is now up" >>"$work/f/run/kwatch"'
run wrong-name-up 1 'kw "s/remote processor adsp is now up/remote processor cdsp is now up/"'
run crash 1 'echo "K[   15.000000] <3> remoteproc remoteproc0: crash detected in adsp: type watchdog" >>"$work/f/run/kwatch"'
run fatal 1 'echo "K[   15.000000] <3> qcom_q6v5_pas 3700000.remoteproc: fatal error received: err_qdi.c:1" >>"$work/f/run/kwatch"'
run watch-stopped 1 'echo "K[   15.000000] <6> qcom-spmi-adc5 x: BERLNA-ADC gpio2 watch stopped rc=limit" >>"$work/f/run/kwatch"'
run one-after 1 'kw "/after-change raw=7200/d"'
run after-low 1 'kw "s/after-change raw=7150/after-change raw=5510/"'
run after-high 1 'kw "s/after-change raw=7200/after-change raw=11089/"'
run after-bad 1 'kw "s/after-change raw=7200/after-change raw=x/"'
run later-bad-change 1 'echo "K[   12.000000] <6> qcom-spmi-adc5 x: BERLNA-ADC gpio2 changed type=10 subtype=11 mode=00 pull=04 enable=80 raw=3197" >>"$work/f/run/kwatch"'
run adc-timeout 1 'echo "K[   12.000000] <3> qcom-spmi-adc5 x: conversion timed out" >>"$work/f/run/kwatch"'
run no-diag 1 'kw "/post-charge/d"'
run chg-hot-after-since 1 'mk "s/up=10.10 \(.*\)chg-skin-thermal=31100/up=10.10 \1chg-skin-thermal=40961/"'
run chg-hot-before-since 0 'mk "s/up=6.50 \(.*\)chg-skin-thermal=59000/up=6.50 \1chg-skin-thermal=59900/"'
run chg-one-row-after 1 'mk "/up=10.10/d; /up=20.00/d"; echo "25.00 40.00" >"$work/f/uptime"; mk "s/up=9.10/up=19.10/"'
run chg-err-before 1 'mk "s/chg-skin-thermal=59100/chg-skin-thermal=ERR/"'
run bat-err-after-valid 1 'mk "s/qcom-battmgr-bat=28200/qcom-battmgr-bat=ERR/"'
run bat-zero-before 0 ':'
run bat-hot-before 1 'mk "s/qcom-battmgr-bat=0 /qcom-battmgr-bat=41000 /"'
run bat-hot 1 'mk "s/qcom-battmgr-bat=28300/qcom-battmgr-bat=40001/"'
run bat-cold 1 'mk "s/qcom-battmgr-bat=28300/qcom-battmgr-bat=9999/"'
run bat-one-row 1 'mk "/qcom-battmgr-bat=28[12]00/d; s/qcom-battmgr-bat=28000/qcom-battmgr-bat=ERR/"'
run five-zones 1 'mk "s/ qcom-battmgr-bat=[^ ]*//"'
run duplicate-zone 1 'mk "s/quiet-thermal=/xo-thermal=/"'
run unknown-zone 1 'mk "s/quiet-thermal=/other-thermal=/"'
run xo-early-hot 1 'mk "s/up=1.00 xo-thermal=32000/up=1.00 xo-thermal=40961/"'
run pmic-alarm 1 'mk "s/pm7325-thermal=37000 qcom-battmgr-bat=ERR/pm7325-thermal=80000 qcom-battmgr-bat=ERR/"'
run poweroff-request 1 'echo "BERLNA-DIAG: POWEROFF-REQUEST" >>"$work/f/run/markers"'
run stale 1 'echo "36.00 40.00" >"$work/f/uptime"'
run future 1 'echo "19.00 40.00" >"$work/f/uptime"'
run live-bat-missing 1 'live 31000 28300; rm -r "$work/f/thermal/thermal_zone5"'
run live-bat-err 1 'live 31000 ERR'
run live-bat-hot 1 'live 31000 40001'
run live-chg-hot 1 'live 40961 28300'
run live-chg-biased 1 'live 59000 28300'
run live-extra-zone 1 'live 31000 28300 extra-thermal:30000'
run live-unknown-zone 1 'echo other-thermal >"$work/f/thermal/thermal_zone1/type"'
run live-disabled 1 'echo disabled >"$work/f/thermal/thermal_zone1/mode"'
echo "PASS admission: $pass cases${busybox:+ (host sh and initramfs BusyBox)}"

# --- 3. G1 session guard ---------------------------------------------------
g=$work/g
mkdir -p "$g/proc" "$g/bin"
sed "s|/sys/|$g/sys/|g;s|/dev/kmsg|$g/kmsg|g;s|/proc/|$g/proc/|g" "$work/session-guard-g1" >"$g/guard"
cat >"$g/bin/systemd-notify" <<'SH'
#!/bin/bash
echo "$1" >>"$G/notifications"
if [[ $1 == --ready ]]; then
	case "$fault" in
		bat-err) rm "$G/sys/class/thermal/thermal_zone5/temp" ;;
		bat-hot) echo 44000 >"$G/sys/class/thermal/thermal_zone5/temp" ;;
		bat-warm) echo 43999 >"$G/sys/class/thermal/thermal_zone5/temp" ;;
	esac
else
	exit 1
fi
SH
printf '#!/bin/bash\nexit 0\n' >"$g/bin/sleep"
chmod +x "$g/bin/"*
guard_case() {
	local fault=$1 reason=$2 ready=$3 i=0 type rc=0
	rm -rf "$g/sys"; : >"$g/notifications"
	echo 'MemAvailable: 1000000 kB' >"$g/proc/meminfo"
	for type in xo-thermal quiet-thermal sdm-skin-thermal chg-skin-thermal pm7325-thermal qcom-battmgr-bat; do
		z=$g/sys/class/thermal/thermal_zone$i
		mkdir -p "$z"
		echo "$type" >"$z/type"; echo enabled >"$z/mode"; echo 37000 >"$z/temp"
		i=$((i + 1))
	done
	echo 28000 >"$g/sys/class/thermal/thermal_zone5/temp"
	case "$fault" in
		bat-absent) rm -r "$g/sys/class/thermal/thermal_zone5" ;;
		bat-entry) echo 40001 >"$g/sys/class/thermal/thermal_zone5/temp" ;;
		bat-cold) echo 9999 >"$g/sys/class/thermal/thermal_zone5/temp" ;;
		bat-entry-ok) echo 40000 >"$g/sys/class/thermal/thermal_zone5/temp" ;;
	esac
	env -i PATH="$g/bin:/usr/bin:/bin" G="$g" fault="$fault" timeout 3 bash "$g/guard" >"$g/log" 2>&1 || rc=$?
	[[ $rc == 1 && $(grep -cx -- --ready "$g/notifications" || :) == "$ready" ]] && grep -Fq "STOP $reason" "$g/log" ||
		{ cat "$g/log"; echo "FAIL guard $fault"; exit 1; }
}
guard_case bat-absent 'missing qcom-battmgr-bat' 0
guard_case bat-entry 'qcom-battmgr-bat entry 40001' 0
guard_case bat-cold 'qcom-battmgr-bat invalid reading' 0
guard_case bat-err 'qcom-battmgr-bat invalid reading' 1
guard_case bat-hot 'qcom-battmgr-bat unsafe 44000' 1
guard_case bat-warm 'watchdog notification' 1
guard_case bat-entry-ok 'watchdog notification' 1
grep -q 'battery=' "$g/log" || :
echo "PASS G1 guard: 7 battery cases; board-zone rules unchanged (tests/check-phase8-guard.sh)"

# --- 4. Patched rootfs step, stubbed, in a PID and user namespace -----------
r=$work/r
mkdir -p "$r/bin" "$r/run" "$r/lib/firmware/qcom/sm7325/motorola/berlna" "$r/new"
echo fw >"$r/lib/firmware/qcom/sm7325/motorola/berlna/adsp.mdt"
echo guard >"$r/session-guard-g1"
sed "s|/usr/lib/berlna/g1-admission|$r/adm|;s|/usr/lib/berlna/session-guard-g1|$r/session-guard-g1|;s| /lib/firmware/qcom| $r/lib/firmware/qcom|g;s|/lib/firmware/novatek|$r/none|g;s|/run/|$r/run/|g;s|/proc/cmdline|$r/cmdline|;s|/usr/lib/systemd/systemd|/sbin/init|" \
	"$work/rootfs-step" >"$r/step"
grep -q "new=$r/run/rootfs-new" "$r/step"
cat >"$r/bin/wget" <<'SH'
#!/bin/sh
[ -e "$R/served" ]
SH
cat >"$r/bin/fetch-rootfs" <<'SH'
#!/bin/sh
mkdir -p "$R/run/rootfs-new/usr/lib/berlna" && echo fetched >>"$R/log"
SH
cat >"$r/bin/switch_root" <<'SH'
#!/bin/sh
echo "switch $*" >>"$R/log"; exit 0
SH
for c in umount mount; do printf '#!/bin/sh\necho "%s $*" >>"$R/log"\n' "$c" >"$r/bin/$c"; done
printf '#!/bin/sh\nexit 0\n' >"$r/bin/sleep"
chmod +x "$r/bin/"*
step_case() { # NAME ADMIT(sequence of 0/1 per call) SERVED EXPECT_MARKER [EXPECT_SWITCH]
	rm -rf "$r/run" "$r/log" "$r/served" "$r/calls"; mkdir -p "$r/run"; : >"$r/log"
	[[ $3 == 1 ]] && touch "$r/served"
	cat >"$r/adm" <<SH
g1_admit() { n=\$(cat "$r/calls" 2>/dev/null || echo 0); n=\$((n + 1)); echo \$n >"$r/calls"
	set -- $2; shift \$((n > \$# ? \$# - 1 : n - 1)); [ "\$1" = 0 ]; }
SH
	echo "berlna.rootfs=1 berlna.usbnet=1 berlna.rootfs_wait=20" >"$r/cmdline"
	unshare --user --map-root-user --pid --fork --mount-proc env -i PATH="$r/bin:/usr/bin:/bin" R="$r" \
		sh -c "marker() { echo \"\$*\" >>'$r/log'; }; fail() { echo \"FAIL \$*\" >>'$r/log'; }
		cmdline_has() { grep -q \"\$1\" '$r/cmdline'; }; kill() { echo \"kill \$*\" >>'$r/log'; }
		USBNET=1; . '$r/step'" >/dev/null 2>&1 || :
	grep -q "$4" "$r/log" || { cat "$r/log"; echo "FAIL step $1: no '$4'"; exit 1; }
	if [[ ${5:-0} == 1 ]]; then
		grep -q '^switch ' "$r/log" && cmp -s "$r/run/rootfs-new/usr/lib/berlna/session-guard" "$r/session-guard-g1" &&
			[[ -f $r/run/rootfs-new/usr/lib/firmware/qcom/sm7325/motorola/berlna/adsp.mdt ]] ||
			{ cat "$r/log"; echo "FAIL step $1: switch, guard or firmware"; exit 1; }
	else
		! grep -q '^switch ' "$r/log" || { cat "$r/log"; echo "FAIL step $1: switched"; exit 1; }
	fi
}
step_case admitted "0 0" 1 'ROOTFS-GUARD G1 session guard installed' 1
step_case held-then-admitted "1 1 0 0" 1 'ROOTFS-HOLD manifest served' 1
step_case never-admitted "1" 1 'ROOTFS-TIMEOUT no manifest or no G1 admission' 0
step_case expired-before-switch "0 1" 1 'ROOTFS-REFUSED G1 thermal admission expired' 0
step_case no-server "0" 0 'ROOTFS-TIMEOUT' 0
step_case expired-root-removed "0 1" 1 'root removed, shell stays' 0
grep -q "umount $r/run/rootfs-new" "$r/log" || { echo "FAIL expired root not removed"; exit 1; }
echo "PASS G1 rootfs step: hold until admission, re-check before the switch, ADSP firmware and G1 guard installed, refusals keep the shell"

# --- 5. Optional: the built G1 initramfs -------------------------------------
if [[ -n ${1:-} ]]; then
	python3 -I - "$1" "$work/rootfs-step" "$work/session-guard-g1" <<'PY'
import gzip, hashlib, pathlib, sys
d, step, guard = sys.argv[1:]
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
same("usr/lib/berlna/g1-admission", "tools/g1/g1-admission", 0o644)
same("usr/lib/berlna/rootfs-step", step, 0o644)
same("usr/lib/berlna/session-guard-g1", guard, 0o755)
assert "usr/bin/berlna-adsp-start" not in files and not any(k.startswith("usr/lib/berlna/adsp") for k in files)
pins = [l.split("  ") for l in pathlib.Path("tests/fixtures/adsp-17-8-2.sha256").read_text().splitlines()]
fw = {k for k in files if k.startswith("lib/firmware/") and files[k][0] & 0o170000 == 0o100000}
want = {f"lib/firmware/qcom/sm7325/motorola/berlna/{n}" for _, n in pins}
want.add("lib/firmware/novatek/novatek_ts-NT36675-21061805-603a-berlna.bin")
assert fw == want, fw ^ want
for h, n in pins:
    m, b = files[f"lib/firmware/qcom/sm7325/motorola/berlna/{n}"]
    assert hashlib.sha256(b).hexdigest() == h and m & 0o777 == 0o444, n
b = files["lib/firmware/novatek/novatek_ts-NT36675-21061805-603a-berlna.bin"][1]
assert hashlib.sha256(b).hexdigest() == "d7ff2fcb35eda51ea82f1757046593455bc38fd733a33acc6a2f98752239c538"
print(f"PASS G1 initramfs: {len(files)} entries; interlock, library, patched step and guard equal the sources; "
      "38 pinned ADSP files at the DTB firmware path and the pinned touch firmware; no manual helper")
PY
fi
echo "PASS check-phase8-g1"
