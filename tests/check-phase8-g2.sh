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
for f in "$work/adm" tools/g2/g2-gpu-probe; do  # (the probe's one /dev write is its kmsg sentinel, checked below)
	! grep -vE '^[[:space:]]*#' "$f" | grep -vF 'echo "<4>BERLNA-G2: probe-$1 $2" >/dev/kmsg' |
		sed 's#2>/dev/null##g' | grep -nE '>[[:space:]]*/(sys|proc|dev)|devmem|spmi|debugfs|scaling_|cur_state' ||
		die2 "$f writes the system"
done
# The probe touches only /run and the new root, and runs only msm-gpu-diag.
grep -E '^[^#]*\b(echo|cp|mv|rm|mkdir|install|timeout)\b' tools/g2/g2-gpu-probe | grep -vE '(marker|g2_software) "' |
	grep -vE '/run/gpu-|"\$1/|\$conf|msm-gpu-diag "\$1"|lib/firmware/qcom/a660_(sqe|gmu)|echo "devcoredump |echo "(end sentinel|no devcoredump class)|echo "<4>BERLNA-G2: probe-\$1 \$2" >/dev/kmsg' && die2 "probe side effect"
# The G2 session keeps no software override; G1's root config did set them.
! grep -E '^[^#]*(LIBGL_ALWAYS_SOFTWARE|MESA_LOADER_DRIVER_OVERRIDE|GBM_ALWAYS_SOFTWARE|LP_NUM_THREADS)' tools/g2/session-g2.conf
grep -qx 'DENIAL_DRM_DEVICE=/dev/dri/by-path/platform-ae01000.display-controller-card' tools/g2/session-g2.conf
# Order (r2, review B2/B3): cancel check, probe (refusal returns), cancel check,
# final admission, ..., cancel check, switch.
awk '/-e \/run\/rootfs-cancel/ {c[++nc] = NR} /if ! g2_gpu_probe "\$new"; then/ {p = NR}
	/if ! g1_admit; then/ {a = NR} /exec switch_root/ {s = NR}
	END {
		before = after = last = 0
		for (i = 1; i <= nc; i++) { if (c[i] < p) before = 1; if (c[i] > p && c[i] < a) after = 1; if (c[i] > a && c[i] < s) last = 1 }
		exit !(p && a > p && s > a && before && after && last)
	}' "$work/rootfs-step" || die2 "probe and cancellation order in the rootfs step"
echo "PASS static: patches apply on G1, parse, read-only library and probe; cancel, probe, cancel, admission, cancel, switch"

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
run running-default-hot 1 'live 31000 28300 80000 41200' 'g1_history 44999 44000 && g1_thermal 44999 44000'
run running-row-ok 0 'mk "\$s/gpuss0-thermal=41000/gpuss0-thermal=79999/"' 'g1_history 44999 44000'
run running-row-hot 1 'mk "\$s/gpuss0-thermal=41000/gpuss0-thermal=80000/"' 'g1_history 44999 44000'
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

# --- 4. GPU probe (r4), with the real G2 collector ---------------------------
# A fake kernel keeps raw /dev/kmsg records ("pri,seq,us,-;message") in
# $p/klog; the probe's sentinel writes land in $p/sink and get sequence
# numbers when the kernel "drains" them; `kernel skip N` loses N records (an
# overwrite the reader never saw). The REAL kwatch_filter of the patched
# boot-watch (G1 + ADSP + G2 gap patch) turns the raw log into /run/kwatch
# each time the probe sleeps; the stub diag runs $p/inject (kernel events
# during the GPU work).
cp tools/boot-watch/boot-watch "$work/bw"
patch -s --batch --fuzz=0 "$work/bw" <tools/boot-watch/boot-watch-adsp.patch
patch -s --batch --fuzz=0 "$work/bw" <tools/g2/boot-watch-g2.patch
sh -n "$work/bw"
p=$work/p
# probe_case NAME INFO_RC SUBMIT_RC WANT_RC WANT_MARKER [SETUP]
probe_case() {
	local rc=0
	rm -rf "$p"; mkdir -p "$p/bin" "$p/run" "$p/fw/qcom" "$p/new/etc/denial" "$p/lib" "$p/dcd"
	echo sqe >"$p/fw/qcom/a660_sqe.fw"; echo gmu >"$p/fw/qcom/a660_gmu.bin"
	echo 'export LIBGL_ALWAYS_SOFTWARE=1' >"$p/new/etc/denial/session.conf"
	cp tools/g2/session-g2.conf "$p/lib/session-g2.conf"
	echo "30.00 50.00" >"$p/uptime"
	: >"$p/klog"; : >"$p/sink"; : >"$p/inject"; echo 100 >"$p/seq"
	sed "s|/run/kwatch|$p/run/kwatch|g" "$work/bw" >"$p/bw"
	cat >"$p/bin/kernel" <<SH
#!/bin/bash
# kernel append LVL MSG | drain | skip N | replay N | collect
seq=\$(cat "$p/seq")
case \$1 in
	append) echo "\$2,\$seq,\$((seq * 1000)),-;\$3" >>"$p/klog"; echo \$((seq + 1)) >"$p/seq" ;;
	drain) while IFS= read -r l; do
			lvl=\${l:1:1}; seq=\$(cat "$p/seq")
			echo "\$((8 + lvl)),\$seq,\$((seq * 1000)),-;\${l:3}" >>"$p/klog"; echo \$((seq + 1)) >"$p/seq"
		done <"$p/sink"; : >"$p/sink" ;;
	skip) echo \$((seq + \$2)) >"$p/seq" ;;
	replay) tail -n "\$2" "$p/klog" >>"$p/klog" ;; # a restarted cat re-reads records
	collect) rm -f "$p/run/kwatch"; sh -c ". '$p/bw'; kwatch_filter" <"$p/klog" ;;
esac
SH
	cat >"$p/bin/msm-gpu-diag" <<SH
#!/bin/sh
echo "\$1" >>"$p/ran"
kernel drain
. "$p/inject"
echo "mode=\$1"
if [ "\$1" = info ]; then echo "result=info"; exit $2; fi
echo "result=submit"; exit $3
SH
	printf '#!/bin/sh\nkernel drain; kernel collect\n' >"$p/bin/sleep"
	chmod +x "$p/bin/"*
	PATH="$p/bin:$PATH" kernel append 3 "adreno 3d00000.gpu: old fault before the probe"
	eval "${6:-:}"
	sed "s| /lib/firmware/qcom/a660| $p/fw/qcom/a660|g;s|/usr/lib/berlna/session-g2.conf|$p/lib/session-g2.conf|;s|/run/|$p/run/|g;s|/proc/uptime|$p/uptime|;s|/sys/class/devcoredump|$p/dcd|g;s|>/dev/kmsg|>>$p/sink|" \
		tools/g2/g2-gpu-probe >"$p/probe"
	env -i PATH="$p/bin:${bbdir:+$bbdir:}/usr/bin:/bin" ${bbdir:+$bbdir/}sh -c "marker() { echo \"\$*\" >>'$p/log'; }; . '$p/probe'; g2_gpu_probe '$p/new'" || rc=$?
	[[ $rc == "$4" ]] || { cat "$p/log"; cat "$p/run/kwatch" 2>/dev/null; die2 "probe $1: rc=$rc want $4"; }
	grep -q -- "$5" "$p/log" || { cat "$p/log"; cat "$p/run/kwatch" 2>/dev/null; die2 "probe $1: no '$5'"; }
	if [[ $4 == 0 ]]; then
		cmp -s "$p/new/etc/denial/session.conf" tools/g2/session-g2.conf || die2 "probe $1: GPU session not installed"
	elif [[ -e $p/new/etc/denial/session.conf ]]; then
		grep -qx 'export LIBGL_ALWAYS_SOFTWARE=1' "$p/new/etc/denial/session.conf" || die2 "probe $1: session changed on refusal"
	fi
	[[ ! -e $p/new/etc/denial/session.conf.g2 ]] || die2 "probe $1: temporary left"
	ok
}
inj() { printf '%s\n' "$1" >>"$p/inject"; }
probe_cases() {
probe_case pass 0 0 0 'GPU-PROBE PASS info and submit, kernel records collected and clean'
probe_case benign 0 0 0 'GPU-PROBE PASS' 'inj "kernel append 4 \"adreno 3d00000.gpu: supply vdd not found, using dummy regulator\""
	inj "kernel append 6 \"[drm] Initialized msm 1.12.0 for 3d00000.gpu on minor 1\""'
probe_case old-fault-ignored 0 0 0 'GPU-PROBE PASS'
probe_case gap-before-probe 0 0 0 'GPU-PROBE PASS' 'PATH="$p/bin:$PATH" kernel skip 7; PATH="$p/bin:$PATH" kernel append 6 "msm_dpu ae01000.display-controller: [drm] after a gap"'
probe_case replay-no-loss 0 0 0 'GPU-PROBE PASS' 'inj "kernel append 6 \"[drm] one\""; inj "kernel append 6 \"[drm] two\""; inj "kernel replay 2"'
probe_case gap-in-probe 0 0 1 'GPU-FAULT K\[ *[0-9.]*\] <0> BERLNA-KWATCH gap lost=5' 'inj "kernel skip 5"; inj "kernel append 6 \"[drm] after the overwrite\""'
probe_case gap-hides-watchdog 0 0 1 'GPU-PROBE REFUSE evidence unavailable (scan=2)' 'inj "kernel skip 1"; inj "kernel append 6 \"[drm] after the lost watchdog\""'
probe_case info-skip 2 0 1 'GPU-PROBE REFUSE info rc=2 submit rc=skipped'
probe_case info-fail 1 0 1 'GPU-PROBE REFUSE info rc=1 submit rc=skipped'
probe_case info-timeout 143 0 1 'GPU-PROBE REFUSE info rc=143'
probe_case submit-fail 0 1 1 'GPU-PROBE REFUSE info rc=0 submit rc=1'
probe_case submit-timeout 0 143 1 'GPU-PROBE REFUSE info rc=0 submit rc=143'
probe_case no-firmware 0 0 1 'GPU-PROBE REFUSE firmware copy failed' 'rm "$p/fw/qcom/a660_gmu.bin"'
probe_case gmu-watchdog 0 0 1 'GPU-FAULT K\[ *[0-9.]*\] <3> adreno 3d6a000.gmu: GMU watchdog expired' \
	'inj "kernel append 3 \"adreno 3d6a000.gmu: GMU watchdog expired\""'
probe_case did-not-recover 0 0 1 'GPU-PROBE REFUSE fault evidence' \
	'inj "kernel append 3 \"adreno 3d00000.gpu: [drm:recover_worker] *ERROR* a660: GPU did not recover, dropping pending submits\""'
probe_case error-level 0 0 1 'GPU-PROBE REFUSE fault evidence' 'inj "kernel append 3 \"adreno 3d00000.gpu: unexpected state 0x5\""'
probe_case smmu-fault 0 0 1 'GPU-PROBE REFUSE fault evidence' 'inj "kernel append 4 \"arm-smmu 3da0000.iommu: Unhandled context fault: fsr=0x402\""'
probe_case hangcheck 0 0 1 'GPU-PROBE REFUSE fault evidence' 'inj "kernel append 3 \"adreno 3d00000.gpu: [drm:hangcheck_handler] *ERROR* a660: hangcheck detected gpu lockup rb 0!\""'
probe_case devcoredump 0 0 1 'GPU-FAULT devcoredump devcd1' 'mkdir "$p/dcd/devcd1"'
probe_case no-devcoredump-class 0 0 1 'GPU-PROBE REFUSE evidence unavailable (scan=2)' 'rmdir "$p/dcd"'
probe_case collector-dead 0 0 1 'GPU-PROBE REFUSE evidence unavailable (scan=2)' 'printf "#!/bin/sh\nexit 0\n" >"$p/bin/sleep"'
probe_case start-lost 0 0 1 'GPU-PROBE REFUSE evidence unavailable (scan=2)' 'sed -i "s|^kernel drain\$|: >\"$p/sink\"|" "$p/bin/msm-gpu-diag"'
probe_case start-repeated 0 0 1 'GPU-PROBE REFUSE evidence unavailable (scan=2)' 'inj "kernel drain"; inj "tail -n 1 \"$p/klog\" | sed \"s/^12,[0-9]*,/12,\$(cat $p/seq),/\" >>\"$p/klog\"; kernel skip 1"'
probe_case pass-no-session 0 0 1 'GPU-PROBE REFUSE GPU session not installed' 'rm "$p/new/etc/denial/session.conf"'
probe_case cancel-between 0 0 1 'GPU-PROBE REFUSE info rc=0 submit rc=cancelled' 'touch "$p/run/rootfs-cancel"'
[[ $(cat "$p/ran") == info ]] || die2 "submit ran after cancel"
probe_case diag-lines 0 0 0 'GPU-DIAG submit result=submit'
[[ -f $p/new/usr/lib/firmware/qcom/a660_sqe.fw && -f $p/new/usr/lib/firmware/qcom/a660_gmu.bin ]] || die2 "microcode not copied"
grep -qE '^K\[ *[0-9]+\.[0-9]+\] <4> BERLNA-G2: probe-start 30.00-[0-9]+$' "$p/run/kwatch" &&
	grep -qE '^K\[ *[0-9]+\.[0-9]+\] <4> BERLNA-G2: probe-end 30.00-[0-9]+$' "$p/run/kwatch" ||
	die2 "sentinels are not kept by the collector as warning-level records"
}
pass=0
probe_cases
# Every case again under the initramfs BusyBox (sh, awk, grep, ...), when given.
if [[ -n $busybox ]]; then
	bbdir=$work/bb; mkdir -p "$bbdir"
	for a in sh awk grep cat cp mv rm mkdir printf timeout sed tail; do ln -sf "$busybox" "$bbdir/$a"; done
	probe_cases
	unset bbdir
fi
# timeout bounds a hung diag (BusyBox timeout in the initramfs exits 143, coreutils here 124).
# A diag blocked uninterruptibly in the kernel is not bounded by any signal (packet, residual risk).
rm -rf "$p"; mkdir -p "$p/bin" "$p/run"
printf '#!/bin/sh\nexec sleep 30\n' >"$p/bin/msm-gpu-diag"; chmod +x "$p/bin/msm-gpu-diag"
SECONDS=0
sed "s/timeout 20 /timeout 1 /;s|/run/|$p/run/|g" tools/g2/g2-gpu-probe >"$p/probe"
grep -q 'timeout 20 msm-gpu-diag' tools/g2/g2-gpu-probe || die2 "probe time limit"
env -i PATH="$p/bin:/usr/bin:/bin" sh -c "marker() { :; }; . '$p/probe'; g2_gpu_run info; [ \$rc -ne 0 ]" || die2 "hung diag passed"
(( SECONDS < 5 )) || die2 "hung diag not bounded"
echo "PASS GPU probe: $pass cases${busybox:+ (host and initramfs BusyBox)} through the real G2 collector; GPU session only after info and submit pass with the sentinel interval collected gap-free and clean; every failure, fault record, gap, missing evidence or cancel refuses the switch; hung diag bounded"

# --- 4b. Patched rootfs step (G1 + G2), stubbed, in a PID and user namespace --
r=$work/r
mkdir -p "$r/bin" "$r/lib/firmware/qcom/sm7325/motorola/berlna"
echo fw >"$r/lib/firmware/qcom/sm7325/motorola/berlna/adsp.mdt"
echo guard >"$r/session-guard-g1"
printf 'g1_admit() { return 0; }\n' >"$r/adm"
sed "s|/usr/lib/berlna/g1-admission|$r/adm|;s|/usr/lib/berlna/g2-gpu-probe|$r/probe|g;s|/usr/lib/berlna/session-guard-g1|$r/session-guard-g1|;s| /lib/firmware/qcom| $r/lib/firmware/qcom|g;s|/lib/firmware/novatek|$r/none|g;s|/run/|$r/run/|g;s|/proc/cmdline|$r/cmdline|;s|/usr/lib/systemd/systemd|/sbin/init|" \
	"$work/rootfs-step" >"$r/step"
cat >"$r/bin/wget" <<'SH'
#!/bin/sh
exit 0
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
step_case() { # NAME PROBE_BODY WANT_MARKER SWITCH(0|1)
	rm -rf "$r/run" "$r/log"; mkdir -p "$r/run"; : >"$r/log"
	if [[ $2 == none ]]; then rm -f "$r/probe"; else printf 'g2_gpu_probe() { %s; }\n' "$2" >"$r/probe"; fi
	echo "berlna.rootfs=1 berlna.usbnet=1 berlna.rootfs_wait=20" >"$r/cmdline"
	unshare --user --map-root-user --pid --fork --mount-proc env -i PATH="$r/bin:/usr/bin:/bin" R="$r" \
		sh -c "marker() { echo \"\$*\" >>'$r/log'; }; fail() { echo \"FAIL \$*\" >>'$r/log'; }
		cmdline_has() { grep -q \"\$1\" '$r/cmdline'; }; kill() { echo \"kill \$*\" >>'$r/log'; }
		USBNET=1; . '$r/step'" >/dev/null 2>&1 || :
	grep -q "$3" "$r/log" || { cat "$r/log"; die2 "step $1: no '$3'"; }
	if [[ $4 == 1 ]]; then
		grep -q '^switch ' "$r/log" || { cat "$r/log"; die2 "step $1: did not switch"; }
	else
		! grep -q '^switch ' "$r/log" && grep -q "umount $r/run/rootfs-new" "$r/log" ||
			{ cat "$r/log"; die2 "step $1: switched or root kept"; }
	fi
	ok
}
pass=0
step_case probe-pass 'return 0' 'ROOTFS-SWITCH' 1
step_case probe-refuses 'return 1' 'ROOTFS-REFUSED GPU probe; root removed, shell stays' 0
step_case no-library none 'ROOTFS-REFUSED no G2 GPU probe library' 0
step_case cancel-during-probe "touch '$r/run/rootfs-cancel'; return 0" 'ROOTFS-CANCELLED after the GPU probe' 0
step_case cancel-before-switch "echo 'g1_admit() { touch $r/run/rootfs-cancel; return 0; }' >'$r/adm2'; . '$r/adm2'; return 0" \
	'ROOTFS-CANCELLED before the switch' 0
echo "PASS G2 rootfs step: $pass cases; probe refusal, a missing probe and cancellation during or after the probe all keep the shell and remove the root"

# --- 5. Optional: the built G2 initramfs ------------------------------------
if [[ -n $g2dir ]]; then
	python3 -I - "$g2dir" "$work/adm" "$work/rootfs-step" "$work/guard-src" "$work/bw" <<'PY'
import gzip, hashlib, pathlib, sys
d, adm, step, guard, bw = sys.argv[1:]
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
same("usr/lib/berlna/boot-watch", bw, files["usr/lib/berlna/boot-watch"][0] & 0o777)  # G1 + ADSP + G2 gap patch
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
