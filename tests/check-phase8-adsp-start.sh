#!/usr/bin/env bash
# Host fixture test of tools/adsp/berlna-adsp-start (P8-1T-ADSP r2). No device,
# no firmware: 38 dummy files stand in for the private split image, and a
# fake kernel stands in for the remoteproc sysfs attributes.
#
# Every case runs twice: with the host sh, and with the initramfs's own
# busybox (display-r4 bin/busybox, run through qemu-user binfmt with a PATH of
# busybox applets only) when it is present. The fake kernel logs each sysfs
# write, so "no retry" is checked by counting start writes.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
tool=$REPO_ROOT/tools/adsp/berlna-adsp-start
sh -n "$tool"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
bash_bin=$(command -v bash)

# Fake kernel: BERLNA_TEST_KERNEL FILE VALUE. Logs the write, then applies the
# scenario in $ROOT/scenario to "start" (ok, fail, crash, stay, odd, block,
# real) and to "recovery" (ok, refuse, revert).
cat >"$work/kernel" <<EOF
#!$bash_bin
set -u
f=\$1 v=\$2 root=\${BERLNA_ROOT:?}
echo "\${f##*/}=\$v" >>"\$root/writes"
case \${f##*/}:\$v:\$(cat "\$root/scenario") in
recovery:disabled:*recovery-refuse*) echo "Permission denied" >&2; exit 1 ;;
recovery:disabled:*recovery-revert*) echo enabled >"\$f" ;;
recovery:*) echo "\$v" >"\$f" ;;
state:start:*start-ok*) sleep 1; echo running >"\$f" ;;
state:start:*start-fail*) sleep 1; echo offline >"\$f"; echo "Boot failed: -110" >&2; exit 1 ;;
state:start:*start-crash*) echo crashed >"\$f"; sleep 3 ;;
state:start:*start-stay*) : ;;
state:start:*start-odd*) echo suspended >"\$f"; sleep 3 ;;
state:start:*start-block*) sleep 30 ;;
*) echo "unexpected write \$f=\$v" >&2; exit 1 ;;
esac
EOF
chmod +x "$work/kernel"

fixture() {
	local r rp p
	r=$(mktemp -d "$work/root.XXXXXX")
	mkdir -p "$r"/{run,proc,usr/lib/berlna/adsp,sys/class/remoteproc}
	echo "12.34 5.00" >"$r/proc/uptime"
	(cd "$r/usr/lib/berlna/adsp" &&
		for f in adsp.mdt $(seq -f 'adsp.b%02g' 0 36); do echo "$f" >"$f"; done &&
		sha256sum adsp.mdt adsp.b* >MANIFEST)
	mkdir -p "$r/sys/bus/platform/drivers/qcom_q6v5_pas" "$r/sys/bus/platform/drivers/other"
	rproc "$r" remoteproc0 adsp 3700000.remoteproc
	echo start-ok >"$r/scenario"
	: >"$r/writes"
	echo "$r"
}
rproc() { # ROOT INDEX NAME PARENT [DRIVER COMPATIBLE]
	local r=$1 p="$1/sys/devices/platform/soc@0/$4"
	local c="$p/remoteproc/$2"
	mkdir -p "$c" "$p/of_node"
	ln -sfn "../../../../bus/platform/drivers/${5:-qcom_q6v5_pas}" "$p/driver"
	printf '%s\0' "${6:-qcom,sc7280-adsp-pas}" >"$p/of_node/compatible"
	ln -sfn ../.. "$c/device"
	echo "$3" >"$c/name"
	echo offline >"$c/state"
	echo qcom/sm7325/motorola/berlna/adsp.mdt >"$c/firmware"
	echo disabled >"$c/recovery"
	ln -sfn "../../devices/platform/soc@0/$4/remoteproc/$2" "$r/sys/class/remoteproc/$2"
}
attr() { echo "$1/sys/class/remoteproc/remoteproc0/$2"; }
fwd() { echo "$1/lib/firmware/qcom/sm7325/motorola/berlna"; }

# The busybox applet directory: only what the initramfs offers.
bb=$OUT_DIR/busybox-1.37.0/busybox
shells=(host)
if [[ -x $bb && $(sha256sum "$bb" | cut -d' ' -f1) == 63884c8e109f97f59d7ccd9ceeabf178c932df3015d8789cc0a9490d44a689fc ]] &&
	"$bb" true 2>/dev/null; then
	mkdir "$work/bb"
	for a in sh cat cut cp mv mkdir readlink tr wc grep sort sha256sum sleep seq echo timeout; do ln -s "$bb" "$work/bb/$a"; done
	shells+=(busybox)
else
	echo "SKIP busybox run: initramfs busybox (63884c8e) not runnable on this host"
fi

run() { # ROOT [extra env...]
	local r=$1
	shift
	if [[ $shell == busybox ]]; then
		env -i PATH="$work/bb" BERLNA_ROOT="$r" BERLNA_TEST_KERNEL="$work/kernel" BERLNA_TEST_DEADLINE=6 "$@" \
			timeout 60 "$work/bb/sh" "$tool" >"$r/out" 2>&1
	else
		env BERLNA_ROOT="$r" BERLNA_TEST_KERNEL="$work/kernel" BERLNA_TEST_DEADLINE=6 "$@" \
			timeout 60 sh "$tool" >"$r/out" 2>&1
	fi
}
starts() { grep -c '^state=start$' "$1/writes" || true; }
expect() { # NAME RC TEXT ROOT
	local name=$1 want=$2 text=$3 r=$4 rc=0
	sleep 0.02; touch "$r/stamp"; sleep 0.02
	run "$r" || rc=$?
	[[ $rc == "$want" ]] || { cat "$r/out"; die "[$shell] $name: rc $rc, expected $want"; }
	grep -qF -- "$text" "$r/out" || { cat "$r/out"; die "[$shell] $name: missing '$text'"; }
	cases=$((cases + 1))
}
# Refusal: nothing written at all; no claim, no firmware, no sysfs write.
refuse() { # NAME TEXT ROOT
	local r=$3
	expect "$1" 1 "$2" "$r"
	[[ $(grep -c '^BERLNA-ADSP: REFUSED: ' "$r/out") == 1 && $(wc -l <"$r/out") == 1 ]] ||
		{ cat "$r/out"; die "[$shell] $1: not a single refusal line"; }
	[[ ! -s $r/writes ]] || die "[$shell] $1: sysfs written: $(cat "$r/writes")"
	[[ $(find "$r/run" "$r/lib" "$r/sys" -newer "$r/stamp" 2>/dev/null | wc -l) == 0 ]] ||
		die "[$shell] $1: files changed: $(find "$r/run" "$r/lib" "$r/sys" -newer "$r/stamp")"
	[[ $1 == present* || $1 == earlier* ]] && return
	[[ ! -e $r/run/berlna-adsp-attempt ]] || die "[$shell] $1: attempt claimed"
	[[ ! -e $r/lib ]] || die "[$shell] $1: firmware tree created"
}
# Terminal: the claim stays and a later call is refused without any write.
again_refused() { # NAME ROOT
	local r=$2 before
	before=$(cat "$r/writes")
	expect "$1 (repeat)" 1 "REFUSED: already attempted in this boot" "$r"
	[[ $(cat "$r/writes") == "$before" ]] || die "[$shell] $1: repeat wrote sysfs"
	[[ $(starts "$r") -le 1 ]] || die "[$shell] $1: more than one start"
}

for shell in "${shells[@]}"; do
	cases=0
	# ---- valid start, fake kernel ----
	r=$(fixture)
	expect "valid start" 0 "running at 12.34 s" "$r"
	[[ $(cat "$r/writes") == $'recovery=disabled\nstate=start' ]] || die "[$shell] write order: $(cat "$r/writes")"
	(cd "$(fwd "$r")" && sha256sum --quiet -c "$r/usr/lib/berlna/adsp/MANIFEST") || die "[$shell] published image"
	[[ $(ls -A "$(fwd "$r")" | wc -l) == 38 ]] || die "[$shell] published extra files"
	[[ ! -e $r/lib/firmware/qcom/sm7325/motorola/.berlna-adsp.partial ]] || die "[$shell] staging left"
	grep -q "attempt claimed" "$r/out" || die "[$shell] claim line"
	again_refused "valid start" "$r"
	# ---- the plain write branch (no fake writer) ----
	# A regular file shows "start" until the background kernel replaces it,
	# which sysfs never does; the helper may report that as an unexpected state.
	# Checked here: both writes reach their files through the plain branch.
	r=$(fixture)
	st=$(attr "$r" state)
	touch -d @1 "$(attr "$r" recovery)"
	( for _ in $(seq 100); do grep -qx start "$st" 2>/dev/null && { echo seen >"$r/seen"; echo running >"$st"; exit; }; sleep 0.05; done ) &
	if [[ $shell == busybox ]]; then
		env -i PATH="$work/bb" BERLNA_ROOT="$r" BERLNA_TEST_DEADLINE=6 timeout 60 "$work/bb/sh" "$tool" >"$r/out" 2>&1 || true
	else
		BERLNA_ROOT=$r BERLNA_TEST_DEADLINE=6 timeout 60 sh "$tool" >"$r/out" 2>&1 || true
	fi
	wait
	[[ -f $r/seen && $(stat -c %Y "$(attr "$r" recovery)") != 1 ]] && grep -qx disabled "$(attr "$r" recovery)" &&
		grep -qE "running at|unexpected ADSP state 'start'" "$r/out" || { cat "$r/out"; die "[$shell] plain write branch"; }
	cases=$((cases + 1))
	# ---- concurrent calls: exactly one claim and one start ----
	r=$(fixture)
	for k in 1 2 3 4; do
		if [[ $shell == busybox ]]; then
			env -i PATH="$work/bb" BERLNA_ROOT="$r" BERLNA_TEST_KERNEL="$work/kernel" BERLNA_TEST_DEADLINE=6 \
				timeout 60 "$work/bb/sh" "$tool" >"$r/out$k" 2>&1 &
		else
			BERLNA_ROOT=$r BERLNA_TEST_KERNEL=$work/kernel BERLNA_TEST_DEADLINE=6 timeout 60 sh "$tool" >"$r/out$k" 2>&1 &
		fi
	done
	wait
	[[ $(cat "$r"/out? | grep -c 'attempt claimed') == 1 && $(cat "$r"/out? | grep -c '^BERLNA-ADSP: running at') == 1 &&
		$(cat "$r"/out? | grep -c 'REFUSED: already attempted') == 3 && $(starts "$r") == 1 ]] ||
		{ cat "$r"/out? "$r/writes"; die "[$shell] concurrent calls"; }
	cases=$((cases + 1))
	# ---- failed and abnormal starts: terminal, one start, never retried ----
	for sc in "start-fail:3:start write failed (rc=1" "start-crash:3:ADSP crashed" "start-stay:3:start write returned but state is 'offline'" \
		"start-odd:3:unexpected ADSP state 'suspended'" "start-block:4:start write still blocked after 6 s"; do
		r=$(fixture)
		echo "${sc%%:*}" >"$r/scenario"
		rest=${sc#*:}
		expect "${sc%%:*}" "${rest%%:*}" "TERMINAL: ${rest#*:}" "$r"
		[[ $(starts "$r") == 1 ]] || die "[$shell] ${sc%%:*}: start writes $(starts "$r")"
		grep -q "No retry" "$r/out" || die "[$shell] ${sc%%:*}: no-retry notice"
		again_refused "${sc%%:*}" "$r"
	done
	# ---- recovery-setting failures: terminal before any firmware or start ----
	for sc in "recovery-refuse:could not write recovery" "recovery-revert:recovery reads 'enabled', not disabled"; do
		r=$(fixture)
		echo "${sc%%:*}" >"$r/scenario"
		expect "${sc%%:*}" 2 "TERMINAL: ${sc#*:}" "$r"
		[[ ! -e $(fwd "$r") && $(starts "$r") == 0 ]] || die "[$shell] ${sc%%:*}: firmware published or started"
		grep -qx offline "$(attr "$r" state)" || die "[$shell] ${sc%%:*}: state written"
		again_refused "${sc%%:*}" "$r"
	done
	# ---- refusals: nothing written ----
	r=$(fixture); echo enabled >"$(attr "$r" recovery)"; refuse "recovery enabled at probe" "recovery is not disabled at probe" "$r"
	r=$(fixture); rm "$(attr "$r" recovery)"; refuse "no recovery control" "no recovery control" "$r"
	for s in running crashed attached detached suspended invalid ""; do
		r=$(fixture); echo "$s" >"$(attr "$r" state)"; refuse "state '$s'" "ADSP state is '$s', not offline" "$r"
	done
	r=$(fixture); echo 3700000.remoteproc >"$(attr "$r" name)"; refuse "r1 name assumption" "registered as '3700000.remoteproc', not adsp" "$r"
	r=$(fixture); rm "$r/sys/class/remoteproc/remoteproc0"; rproc "$r" remoteproc0 adsp 4080000.remoteproc
		refuse "adsp on the MPSS parent" "parent '4080000.remoteproc', not 3700000.remoteproc" "$r"
	r=$(fixture); rm "$(attr "$r" device)"; refuse "no parent link" "parent '', not 3700000.remoteproc" "$r"
	r=$(fixture); rproc "$r" remoteproc1 adsp 3700000.remoteproc; refuse "two adsp, one parent" "more than one remoteproc claims" "$r"
	r=$(fixture); rproc "$r" remoteproc1 adsp 3a00000.remoteproc; refuse "second adsp elsewhere" "more than one remoteproc claims" "$r"
	r=$(fixture); rproc "$r" remoteproc1 cdsp 3700000.remoteproc; refuse "second rproc on the ADSP parent" "more than one remoteproc claims" "$r"
	r=$(fixture); rm "$r/sys/class/remoteproc/remoteproc0"; rproc "$r" remoteproc0 cdsp 8300000.remoteproc
		refuse "only CDSP" "no remoteproc named adsp" "$r"
	r=$(fixture); rm "$r/sys/class/remoteproc/remoteproc0"; rproc "$r" remoteproc0 adsp 3700000.remoteproc other
		refuse "other driver" "not bound to qcom_q6v5_pas" "$r"
	r=$(fixture); rm "$r/sys/class/remoteproc/remoteproc0"; rproc "$r" remoteproc0 adsp 3700000.remoteproc qcom_q6v5_pas qcom,sm8350-adsp-pas
		refuse "other compatible" "not compatible qcom,sc7280-adsp-pas" "$r"
	r=$(fixture); echo other.mdt >"$(attr "$r" firmware)"; refuse "firmware name" "unexpected firmware name" "$r"
	r=$(fixture); echo x >>"$r/usr/lib/berlna/adsp/adsp.b20"; refuse "corrupt segment" "does not match its manifest" "$r"
	r=$(fixture); sed -i '1s/  adsp.mdt/ adsp.mdt/' "$r/usr/lib/berlna/adsp/MANIFEST"; refuse "malformed manifest" "malformed manifest" "$r"
	r=$(fixture); sed -i '/adsp.mdt$/d' "$r/usr/lib/berlna/adsp/MANIFEST"; refuse "manifest without adsp.mdt" "adsp.mdt once" "$r"
	r=$(fixture); sed -n '/adsp.b05$/p' "$r/usr/lib/berlna/adsp/MANIFEST" >>"$r/usr/lib/berlna/adsp/MANIFEST"
		refuse "repeated name" "repeats a name" "$r"
	r=$(fixture); (cd "$r/usr/lib/berlna/adsp" && echo x >evil.so && sha256sum evil.so >>MANIFEST); refuse "foreign name" "malformed manifest" "$r"
	r=$(fixture); head -2 "$r/usr/lib/berlna/adsp/MANIFEST" >"$r/m" && mv "$r/m" "$r/usr/lib/berlna/adsp/MANIFEST"
		refuse "two-line manifest" "3-99 files" "$r"
	r=$(fixture); rm "$r/usr/lib/berlna/adsp/MANIFEST"; refuse "no manifest" "no staged manifest" "$r"
	r=$(fixture); mkdir -p "$(fwd "$r")"; : >"$(fwd "$r")/adsp.mdt"; refuse "present firmware" "already exists" "$r"
	r=$(fixture); mkdir -p "$(fwd "$r")"; refuse "present empty directory" "already exists" "$r"
	r=$(fixture); mkdir -p "$r/lib/firmware/qcom/sm7325/motorola/.berlna-adsp.partial"; refuse "present staging" "already exists" "$r"
	r=$(fixture); mkdir "$r/run/berlna-adsp-attempt"; refuse "earlier claim" "already attempted" "$r"
	echo "PASS [$shell] ADSP start helper: $cases cases (1 start, plain write branch, 4 concurrent calls," \
		"5 failed or abnormal starts, 2 recovery failures, each terminal with one start at most and refused on repeat;" \
		"refusals write nothing)"
done
echo "PASS ADSP start helper on: ${shells[*]}"
