#!/usr/bin/env bash
# Host fixture test of tools/adsp/berlna-adsp-start. No device, no firmware:
# 38 dummy files stand in for the private split image.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
tool=$REPO_ROOT/tools/adsp/berlna-adsp-start
sh -n "$tool"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
fixture() {
	local r
	r=$(mktemp -d "$work/root.XXXXXX")
	mkdir -p "$r"/{run,proc,usr/lib/berlna/adsp,sys/class/remoteproc/remoteproc0}
	echo "12.34 5.00" >"$r/proc/uptime"
	(cd "$r/usr/lib/berlna/adsp" &&
		for f in adsp.mdt $(seq -f 'adsp.b%02g' 0 36); do echo "$f" >"$f"; done &&
		sha256sum adsp.mdt adsp.b* >MANIFEST)
	echo 3700000.remoteproc >"$r/sys/class/remoteproc/remoteproc0/name"
	echo offline >"$r/sys/class/remoteproc/remoteproc0/state"
	echo qcom/sm7325/motorola/berlna/adsp.mdt >"$r/sys/class/remoteproc/remoteproc0/firmware"
	echo enabled >"$r/sys/class/remoteproc/remoteproc0/recovery"
	echo "$r"
}
# A fake kernel: "start" becomes "running".
run() {
	local r=$1 st=$1/sys/class/remoteproc/remoteproc0/state
	( for _ in $(seq 50); do grep -qx start "$st" 2>/dev/null && { echo running >"$st"; exit; }; sleep 0.1; done ) &
	BERLNA_ROOT=$r timeout 40 sh "$tool" >"$r/out" 2>&1
	local rc=$?
	wait
	return $rc
}
r=$(fixture); run "$r" || die "valid start refused: $(cat "$r/out")"
grep -q "running at 12.34 s" "$r/out" && [[ -f $r/lib/firmware/qcom/sm7325/motorola/berlna/adsp.b36 ]] ||
	die "no running record or firmware copy"
grep -qx disabled "$r/sys/class/remoteproc/remoteproc0/recovery" || die "recovery left enabled"
run "$r" && die "second attempt in the same boot accepted"
grep -q "already attempted" "$r/out" || die "second attempt reason"
refuse() {
	local why=$1 r=$2
	run "$r" && die "accepted: $why"
	grep -q REFUSED "$r/out" || die "no refusal line: $why"
	[[ ! -e $r/lib/firmware/qcom/sm7325/motorola/berlna/adsp.mdt || $why == present ]] || die "copied firmware: $why"
	grep -qx offline "$r/sys/class/remoteproc/remoteproc0/state" || die "state written: $why"
	grep -qx enabled "$r/sys/class/remoteproc/remoteproc0/recovery" || die "recovery written: $why"
}
r=$(fixture); echo x >>"$r/usr/lib/berlna/adsp/adsp.b20"; refuse "corrupt segment" "$r"
r=$(fixture); sed -i '1s/  adsp.mdt/ adsp.mdt/' "$r/usr/lib/berlna/adsp/MANIFEST"; refuse "malformed manifest" "$r"
r=$(fixture); sed -i '/adsp.mdt$/d' "$r/usr/lib/berlna/adsp/MANIFEST"; refuse "manifest without adsp.mdt" "$r"
r=$(fixture); (cd "$r/usr/lib/berlna/adsp" && echo x >evil.so && sha256sum evil.so >>MANIFEST); refuse "foreign name" "$r"
r=$(fixture); head -2 "$r/usr/lib/berlna/adsp/MANIFEST" >"$r/m" && mv "$r/m" "$r/usr/lib/berlna/adsp/MANIFEST"
	refuse "two-line manifest" "$r"
r=$(fixture); rm "$r/usr/lib/berlna/adsp/MANIFEST"; refuse "no manifest" "$r"
r=$(fixture); echo running >"$r/sys/class/remoteproc/remoteproc0/state"
	run "$r" && die "accepted a running ADSP"; grep -q "not offline" "$r/out" || die "running reason"
r=$(fixture); echo 4080000.remoteproc >"$r/sys/class/remoteproc/remoteproc0/name"; refuse "only MPSS" "$r"
r=$(fixture); cp -r "$r/sys/class/remoteproc/remoteproc0" "$r/sys/class/remoteproc/remoteproc1"; refuse "two ADSPs" "$r"
r=$(fixture); echo other.mdt >"$r/sys/class/remoteproc/remoteproc0/firmware"; refuse "firmware name" "$r"
r=$(fixture); mkdir -p "$r/lib/firmware/qcom/sm7325/motorola/berlna"; : >"$r/lib/firmware/qcom/sm7325/motorola/berlna/adsp.mdt"
	refuse present "$r"
r=$(fixture); rm "$r/sys/class/remoteproc/remoteproc0/recovery"; run "$r" && die "accepted without recovery control"
	grep -q "no recovery control" "$r/out" || die "recovery reason"
echo "PASS ADSP start helper: 1 start, 1 repeat and 12 refusal fixtures (no state or recovery write on refusal; recovery disabled before start)"
