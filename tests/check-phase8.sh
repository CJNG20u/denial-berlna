#!/usr/bin/env bash
# Phase 8B/8C host checks: the integrated display-first kernel. HOST ONLY: no
# device, boot image, FIT, flashing or firmware. The 5H snapshot is only read
# and hash-checked, before and after. Builds go to a fresh private scratch tree.
#
#   DT      two candidate DTBs from the unchanged 5H board:
#             display        5H + 6D (MSM DPU/DSI/DSC, Tianma panel)
#             display-touch  5H + 6D + 6E (NT36675 on SPI13)
#           base equals the 5H control DTB; 6D/6E delta and mutation checks;
#           GPU, UFS and eFuse nodes stay disabled (GMU only via GPU); schema
#   CONFIG  5H + 6D display.config + 6E.1 touch-builtin.config + phase8
#           display.config resolves to an exact, recorded delta. The storage
#           gate passes with no exception. USB gadget options equal 5H.
#   BUILD   one full ARM64 Image from a private archive of pinned Perpetua with
#           the 5H patches, the 6D MDSS patch, the 6D panel driver built in and
#           the 6E/6E.1 touch patches. Panel, MSM KMS, touch and simpledrm are
#           built in; no KUnit hook; no firmware embedded.
#
#   THERMAL PHASE8_THERMAL=1 adds the Phase 8 thermal layer (packet §5 T1):
#           DTBs display-thermal and display-touch-thermal (scripts/host/
#           phase8-thermal.py), kernel/phase8/thermal.config in the merge, the
#           recorded delta config-delta-thermal.expected, and ADC7/ADC-TM5
#           built in. It also applies kernel/phase8/refgen.config (the DSI
#           refgen regulator built in; sixth-boot finding) and the ADC7
#           conversion-timeout patch (seventh-boot finding). The run directory
#           gets a "-thermal" suffix. Without it, the run is exactly the
#           display-only P8-1 build that was booted the sixth time.
#   SUPPLY  scripts/host/phase8-supplier-gate.py: every supplier of an enabled
#           display node has a built-in driver. P8-1 must reproduce exactly
#           the known refgen defect; P8-1T must have none.
#
# EVIDENCE: $OUT_DIR/phase8-runs/<UTC>-<commit>/ keeps transcripts, configs,
# the Image and both DTBs (private, UNREVIEWED host outputs: not a boot
# image, not authorized for any device). PHASE8_SKIP_BUILD=1 skips the Image.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
unset KCONFIG_CONFIG KBUILD_OUTPUT KCONFIG_ALLCONFIG
export PATH="$TOOLS_PREFIX/usr/bin:${DTSCHEMA_VENV:-$SRC_DIR/.venv}/bin:$PATH"
need python3 git cpp dtc dt-validate make clang ld.lld nm patch sha256sum fdtget
# PHASE8_ADC_DIAG=1 requires the thermal variant. Keep r2 reproducible.
diag=${PHASE8_ADC_DIAG:-0}
[[ $diag == 0 || $diag == 1 ]] || die "PHASE8_ADC_DIAG must be 0 or 1"
thermal=${PHASE8_THERMAL:-0}
[[ $thermal == 0 || $thermal == 1 ]] || die "PHASE8_THERMAL must be 0 or 1"
(( !diag || thermal )) || die "ADC diagnostics require PHASE8_THERMAL=1"
gpio=${PHASE8_GPIO2:-0}
[[ $gpio == 0 || $gpio == 1 ]] || die "PHASE8_GPIO2 must be 0 or 1"
(( !gpio || diag )) || die "GPIO2 requires ADC diagnostics"
# PHASE8_ADSP=1: P8-1T-ADSP. The refused GPIO2 write (tenth boot) is replaced
# by a read-only watch, and the stock ADSP remote processor becomes available.
adsp=${PHASE8_ADSP:-0}
[[ $adsp == 0 || $adsp == 1 ]] || die "PHASE8_ADSP must be 0 or 1"
(( !adsp || diag )) || die "ADSP requires ADC diagnostics"
(( !adsp || !gpio )) || die "ADSP excludes the refused GPIO2 write"
# PHASE8_GLINK=1: P8-G1, the first graphical candidate. The ADSP as mainline
# SM7325 ports run it: upstream PAS auto-boot and recovery (no 0005), the
# pmic-glink node and the built-in battery manager, on the display-touch DTB.
glink=${PHASE8_GLINK:-0}
[[ $glink == 0 || $glink == 1 ]] || die "PHASE8_GLINK must be 0 or 1"
(( !glink || adsp )) || die "GLINK requires PHASE8_ADSP=1"
# PHASE8_TOUCHDIAG=1: P8-T1, G1 plus the NT36675 download diagnostics (boot #14
# touch finding, 0006). Kernel Image only: DTBs, config and initramfs stay G1's.
touchdiag=${PHASE8_TOUCHDIAG:-0}
[[ $touchdiag == 0 || $touchdiag == 1 ]] || die "PHASE8_TOUCHDIAG must be 0 or 1"
(( !touchdiag || glink )) || die "TOUCHDIAG requires PHASE8_GLINK=1"
# PHASE8_TOUCHCRC=1: P8-T2, P8-T1 plus 0009 (boot #15 root cause: the NT36675
# golden CRCs come from the image header). Kernel Image only, as P8-T1.
touchcrc=${PHASE8_TOUCHCRC:-0}
[[ $touchcrc == 0 || $touchcrc == 1 ]] || die "PHASE8_TOUCHCRC must be 0 or 1"
(( !touchcrc || touchdiag )) || die "TOUCHCRC requires PHASE8_TOUCHDIAG=1"
# PHASE8_GPU=1: P8-G2, P8-T2 plus the Adreno 642L (Phase 6F candidate:
# 315/450 MHz, no speed-bin fuse, the berlna ZAP) and GPU thermal protection
# (gpu.config: GPUCC, TSENS and, for TSENS's Kconfig dependency only, the
# QFPROM driver with efuse@784000 still disabled; 6F F6 option A). Only the two
# GPU TSENS zones stay enabled (berlna-gpu-g2.dtsi).
gpu=${PHASE8_GPU:-0}
[[ $gpu == 0 || $gpu == 1 ]] || die "PHASE8_GPU must be 0 or 1"
(( !gpu || touchcrc )) || die "GPU requires PHASE8_TOUCHCRC=1"
variant= thermal_syms= thermal_note=
if ((thermal)); then
	variant=-thermal thermal_syms="adc5_driver adc_tm5_driver qcom_refgen_driver"
	thermal_note=", PMK8350 ADC7 and ADC-TM5, refgen regulator"
fi
if ((diag)); then
	variant=-thermal-adc
	thermal_note+=", early GPIO2 and ADC snapshots"
fi
if ((gpio)); then
	variant=-thermal-gpio
	thermal_note+=", guarded GPIO2 pull change"
fi
if ((adsp)); then
	variant=-thermal-adsp
	thermal_note+=", read-only GPIO2 watch, stock ADSP remoteproc (manual start)"
fi
if ((glink)); then
	variant=-thermal-glink
	thermal_note=", PMK8350 ADC7 and ADC-TM5, refgen regulator, early GPIO2 and ADC snapshots, read-only GPIO2 watch, stock ADSP (upstream auto-boot), PMIC GLINK battery manager and charge-current cooling"
fi
if ((touchdiag)); then
	variant=-thermal-glink-touchdiag
	thermal_note+=", NT36675 SRAM readback and download attempt schedule, SPI mode log"
fi
if ((touchcrc)); then
	variant=-thermal-glink-touchcrc
	thermal_note+=", NT36675 golden CRCs from the image header"
fi
if ((gpu)); then
	variant=-thermal-glink-gpu
	thermal_note+=", Adreno 642L (315/450 MHz, berlna ZAP), GPUCC, TSENS gpuss0/1"
fi
if [[ ${PHASE8_GATE_ONLY:-0} == 1 ]]; then
	echo "variant=${variant:-display}"
	exit 0
fi
work=$(mktemp -d "${TMPDIR:-/tmp}/phase8.XXXXXXXX")
work=$(realpath "$work")
cd "$REPO_ROOT"
head=$(git rev-parse HEAD)
dirty=$(git status --porcelain -- kernel tests scripts device | wc -l)
runs=$(realpath -m "$OUT_DIR/phase8-runs")
[[ $runs != "$(realpath "$REPO_ROOT")"/* ]] || die "evidence directory inside the repository"
evidence="$runs/$(date -u +%Y%m%dT%H%M%SZ)-${head:0:12}$variant$(dirty_suffix $((dirty)))"
mkdir -p -m 700 "$runs"
mkdir -m 700 "$evidence"
keep_evidence() {
	local rc=$?
	# A broken log pipe can end the run with status 0 before its last check
	# (P8-1T-ADSP host run: linker SIGBUS on a full tmpfs recorded PASS).
	((rc || completed)) || rc=1
	trap - EXIT
	set +e
	exec >&3 2>&4
	wait "$teepid" 2>/dev/null
	cp -p "$work"/logs/* "$evidence"/ 2>/dev/null
	printf 'rc=%s\nverdict=%s\nfinished=%s\n' "$rc" \
		"$( ((rc)) && echo FAIL || echo PASS)" "$(date -u +%FT%TZ)" >"$evidence/RESULT"
	(cd "$evidence" && find . -maxdepth 1 -type f ! -name SHA256SUMS -printf '%P\n' |
		LC_ALL=C sort | xargs -r sha256sum >SHA256SUMS)
	chmod -R go-rwx "$evidence"
	echo "Evidence: $evidence (rc=$rc, SHA256SUMS $(sha256sum "$evidence/SHA256SUMS" | cut -c1-16))"
	rm -rf -- "$work"
	exit "$rc"
}
exec 3>&1 4>&2
mkdir "$work/logs"
logs="$work/logs"
exec > >(tee "$logs/runner.log") 2>&1
teepid=$!
completed=0
trap keep_evidence EXIT
trap 'exit 1' HUP INT TERM

pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
snapshot="$OUT_DIR/preserved-phase5h"
art="$snapshot/artifacts"
image="$snapshot/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img"
stock="$OUT_DIR/firmware/effective/berlna-effective.dtb"
d6d=kernel/phase6d d6e=kernel/phase6e d6e1=kernel/phase6e1 d6f=kernel/phase6f d=kernel/phase8
drv=drivers/input/touchscreen/nt36536
baseline() {
	(cd "$snapshot" && printf '%s  SHA256SUMS.baseline\n' \
		ce6b14ddaa0b2bc73ec394daf16956edf034517465ab7ab4df5b7bc43dde2cbd | sha256sum -c --quiet -)
	(cd "$snapshot" && sha256sum --quiet -c SHA256SUMS.baseline)
	printf '%s  %s\n' f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1 "$image" |
		sha256sum -c --quiet -
	echo "PASS 5H manifest, all regular files and image SHA-256"
}
{
	echo "repo_head=$head"
	echo "repo_changes=$dirty"
	echo "perpetua_pinned=$pinned"
	echo "variant=${variant:-display}"
	for x in "$d"/* "$d6d"/{display.config,berlna-display.dtsi,candidate.dts,panel-motorola-berlna-tianma.c,tianma.h,0001-*.patch} \
		"$d6e"/{berlna-touch.dtsi,candidate.dts,0001-*.patch} "$d6e1"/{touch-builtin.config,0002-*.patch} \
		"$d6f"/berlna-gpu.dtsi scripts/host/phase8-gpu-dtb.py \
		device/berlna/sm7325-motorola-berlna.dts scripts/host/phase8-supplier-gate.py "$0"; do
		echo "sha256 $(sha256sum "$x" | cut -d' ' -f1) $x"
	done
	echo "sha256 $(sha256sum "$art/config-berlna-stage1" | cut -d' ' -f1) 5H config-berlna-stage1"
	for tool in clang ld.lld make dtc dt-validate python3; do
		echo "tool $tool: $("$tool" --version 2>&1 | head -1)"
	done
} >"$logs/INPUTS"
baseline
[[ $(git -C "$KERNEL_SRC" rev-parse HEAD) == "$pinned" ]] || die "expected the pinned Perpetua tree"
for protected in "$OUT_DIR" "$KERNEL_SRC" "$REPO_ROOT"; do
	[[ $work != "$(realpath "$protected")/"* ]] || die "use a separate TMPDIR for scratch builds"
done
[[ -f $stock ]] || die "the private stock DTB is required"
if grep -rlnE 'phase8|phase6d|berlna-display|berlna-touch' device scripts/*.sh kernel/patches kernel/configs; then
	die "a candidate leaked into a bootable path"
fi

if ((gpio)); then
	# This build changes a driver only. Reuse the exact ninth-boot DTB.
	prior="$runs/20261216T042925Z-9242142f6242-thermal-adc"
	dtbs=display-thermal
	cp "$prior/UNREVIEWED-$dtbs.dtb" "$work/$dtbs.dtb"
	echo "daf2c522500bdf55ca864ba936b8ac84147dafca975e7df074a862b917a144ab  $work/$dtbs.dtb" | sha256sum -c -
	cp "$work/$dtbs.dtb" "$logs/UNREVIEWED-$dtbs.dtb"
else
# 1. DT. Both candidates come from the unchanged board.
dts() {
	cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp -I "$KERNEL_SRC/include" \
		-I "$KERNEL_SRC/arch/arm64/boot/dts/qcom" -I device/berlna -I "$d6d" -I "$d6e" -I "$d6f" -I "$d" "$1" -o "$work/$2.pp"
	dtc -q -I dts -O dtb -o "$work/$2.dtb" "$work/$2.pp"
}
dts device/berlna/sm7325-motorola-berlna.dts base
dts "$d6d/candidate.dts" display
dts "$d6e/candidate.dts" display-touch
cmp "$work/base.dtb" "$art/sm7325-motorola-berlna.dtb"
echo "PASS scratch base equals the 5H control DTB"
python3 -I -B scripts/host/phase6d.py "$work/base.dtb" "$work/display.dtb"
python3 -I -B scripts/host/phase6e.py "$work/display.dtb" "$work/display-touch.dtb"
dtbs="display display-touch"
if ((thermal)); then
	dts "$d/display-thermal.dts" display-thermal
	dts "$d/display-touch-thermal.dts" display-touch-thermal
	python3 -I -B scripts/host/phase8-thermal.py "$work/display.dtb" "$work/display-thermal.dtb" "$stock"
	python3 -I -B scripts/host/phase8-thermal.py "$work/display-touch.dtb" "$work/display-touch-thermal.dtb" "$stock"
	dtbs="$dtbs display-thermal display-touch-thermal"
fi
if ((glink)); then
	# The P8-2/P8-3 display-touch-thermal DTB plus the ADSP and pmic-glink.
	# dtc resolves every &label against one numbering; the layer must not
	# carry a literal phandle (phase8-glink-dtb.py relies on this).
	! grep -nE 'phandle|<0x' "$d/berlna-glink.dtsi" || die "literal phandle in berlna-glink.dtsi"
	dts "$d/display-touch-thermal-glink.dts" display-touch-thermal-glink
	python3 -I -B scripts/host/phase8-glink-dtb.py "$work/display-touch-thermal.dtb" \
		"$work/display-touch-thermal-glink.dtb" | tee "$logs/dtb-glink.check" || die "the G1 DTB delta"
	dtbs="$dtbs display-touch-thermal-glink"
	if ((gpu)); then
		dts "$d/display-touch-thermal-glink-gpu.dts" display-touch-thermal-glink-gpu
		# r2: literal comparison of the symbolic sources, each proven to compile to its DTB.
		python3 -I -B scripts/host/phase8-gpu-dtb.py "$work/display-touch-thermal-glink.pp" \
			"$work/display-touch-thermal-glink.dtb" "$work/display-touch-thermal-glink-gpu.pp" \
			"$work/display-touch-thermal-glink-gpu.dtb" | tee "$logs/dtb-gpu.check" || die "the G2 DTB delta"
		dtbs="$dtbs display-touch-thermal-glink-gpu"
	fi
elif ((adsp)); then
	# Same display-thermal DTB as the ninth and tenth boots, plus the ADSP.
	echo "daf2c522500bdf55ca864ba936b8ac84147dafca975e7df074a862b917a144ab  $work/display-thermal.dtb" | sha256sum -c -
	dts "$d/display-thermal-adsp.dts" display-thermal-adsp
	for x in display-thermal display-thermal-adsp; do dtc -q -I dtb -O dts -o "$work/$x.rt" "$work/$x.dtb"; done
	diff "$work/display-thermal.rt" "$work/display-thermal-adsp.rt" >"$logs/dtb-adsp.diff" && die "the ADSP DTB is unchanged"
	[[ $? == 1 ]] || die "dtb diff failed"
	python3 -I - "$logs/dtb-adsp.diff" <<'PYADSP' || die "the ADSP DTB changes more than remoteproc_adsp"
import re, sys
lines = [l.rstrip("\n") for l in open(sys.argv[1])]
changed = sorted(l for l in lines if l[:2] in ("< ", "> "))
want = sorted(['< \t\t\tstatus = "disabled";', '> \t\t\tstatus = "okay";',
               '> \t\t\tfirmware-name = "qcom/sm7325/motorola/berlna/adsp.mdt";'])
if changed != want:
    sys.exit(f"unexpected DTB delta: {changed}")
PYADSP
	adspnode=/soc@0/remoteproc@3700000
	[[ $(fdtget -t s "$work/display-thermal-adsp.dtb" $adspnode status) == okay &&
		$(fdtget -t s "$work/display-thermal-adsp.dtb" $adspnode compatible) == qcom,sc7280-adsp-pas ]] ||
		die "ADSP node"
	for node in /soc@0/remoteproc@4080000 /soc@0/remoteproc@8a00000 /soc@0/remoteproc@a300000; do
		[[ $(fdtget -t s "$work/display-thermal-adsp.dtb" "$node" status 2>/dev/null) == disabled ]] ||
			die "$node is not disabled"
	done
	[[ $(fdtget -l "$work/display-thermal-adsp.dtb" / | grep -c '^pmic-glink$') == 0 ]] || die "pmic-glink enabled"
	echo "PASS ADSP DTB: display-thermal plus remoteproc@3700000 status and firmware-name only; MPSS, CDSP, WPSS off; no pmic-glink"
	dtbs="$dtbs display-thermal-adsp"
fi
# What stays off in both. fdtget prints nothing for a node without status.
status() { fdtget -t s "$1" "$2" status 2>/dev/null || echo okay; }
for dtb in $dtbs; do
	for node in /soc@0/gpu@3d00000 /soc@0/ufshc@1d84000 /soc@0/efuse@784000; do
		# The G2 DTB enables the GPU (checked above by phase8-gpu-dtb.py), nothing else.
		[[ $dtb == *-gpu && $node == /soc@0/gpu@3d00000 ]] && continue
		[[ $(status "$work/$dtb.dtb" "$node") == disabled ]] || die "$dtb: $node is not disabled"
	done
	for node in /soc@0/display-subsystem@ae00000 /soc@0/display-subsystem@ae00000/display-controller@ae01000 \
		/soc@0/display-subsystem@ae00000/dsi@ae94000 /soc@0/display-subsystem@ae00000/phy@ae94400; do
		[[ $(status "$work/$dtb.dtb" "$node") == okay ]] || die "$dtb: $node is not enabled"
	done
	[[ $(fdtget -t s "$work/$dtb.dtb" /soc@0/display-subsystem@ae00000/dsi@ae94000/panel@0 compatible) == \
		motorola,berlna-tianma-nt36672e ]] || die "$dtb: panel"
done
for dtb in $dtbs; do
	want=disabled
	[[ $dtb == display-touch* ]] && want=okay
	[[ $(status "$work/$dtb.dtb" /soc@0/geniqup@ac0000/spi@a94000) == "$want" ]] || die "$dtb: SPI13 is not $want"
done

# The GMU node keeps its 5H status. msm adds it to the KMS match only through an
# available GPU node, and its own probe only registers a component.
git -C "$KERNEL_SRC" show "$pinned:drivers/gpu/drm/msm/msm_drv.c" >"$work/msm_drv.c"
grep -q 'if (!np || !of_device_is_available(np) || !adreno_has_gpu(np))' "$work/msm_drv.c" ||
	die "msm no longer gates the GMU on an available GPU"
echo "PASS GPU (except in the G2 DTB), UFS and eFuse disabled in all (GMU reachable only through the GPU); MDSS/DPU/DSI/PHY and panel enabled; touch only in display-touch"
schema="$OUT_DIR/kbuild/Documentation/devicetree/bindings/processed-schema.json"
mkdir "$work/bindings"
cp "$schema" "$work/bindings/"
for dtb in base $dtbs; do
	dt-validate -s "$schema" "$work/$dtb.dtb" 2>&1 | sed 's/^[^:]*: //' | sort >"$logs/schema-$dtb"
done
# The panel and touch compatibles are new (6D/6E carry their bindings): only
# "unknown compatible" style diagnostics for exactly those may be added.
for dtb in $dtbs; do
	comm -13 "$logs/schema-base" "$logs/schema-$dtb" >"$logs/schema-delta-$dtb"
	if grep -vE 'motorola,berlna-tianma-nt36672e|novatek,nt36675-spi' "$logs/schema-delta-$dtb"; then
		die "$dtb adds a schema diagnostic outside the new compatibles"
	fi
done
for dtb in $dtbs; do cp "$work/$dtb.dtb" "$logs/UNREVIEWED-$dtb.dtb"; done
echo "PASS upstream schema adds nothing beyond the two new compatibles"

fi

# 2. CONFIG and BUILD.
if [[ ${PHASE8_SKIP_BUILD:-0} == 1 ]]; then
	echo "SKIP ARM64 Image build (PHASE8_SKIP_BUILD=1)"
	baseline
	echo "PASS Phase 8 host checks (no build)"
	completed=1
	exit 0
fi
src="$work/src" obj="$work/kbuild"
mkdir "$src" "$obj"
git -C "$KERNEL_SRC" archive "$pinned" | tar -x -C "$src"
for p in kernel/patches/*.patch; do
	git -C "$src" apply "$REPO_ROOT/$p" || die "5H patch does not apply: $p"
done
cp device/berlna/sm7325-motorola-berlna.dts "$src/arch/arm64/boot/dts/qcom/"
cp bootloader/include/berlna_diag.h bootloader/include/berlna_fb.h "$src/include/linux/"
for p in "$d6d"/0001-*.patch "$d6e"/0001-*.patch "$d6e1"/0002-*.patch; do
	patch -s --batch --fuzz=0 -d "$src" -p1 <"$p" || die "$p does not apply"
done
if ((touchdiag)); then
	for p in "$d/0006-berlna-nt36675-touch-diag.patch" "$d/0007-berlna-spi-geni-mode-log.patch"; do
		patch -s --batch --fuzz=0 -d "$src" -p1 <"$p" || die "$p does not apply"
	done
fi
if ((touchcrc)); then
	patch -s --batch --fuzz=0 -d "$src" -p1 <"$d/0009-berlna-nt36675-header-golden-crc.patch" ||
		die "0009 does not apply"
fi
# Thermal variant only: ADC7 conversions that time out fail instead of
# returning stale data (seventh-boot finding; tests/check-phase8-thermal.sh ADC7).
if ((thermal)); then
	for p in "$d"/0001-iio-adc-qcom-spmi-adc5-*.patch; do
		patch -s --batch --fuzz=0 -d "$src" -p1 <"$p" || die "$p does not apply"
	done
fi
if ((diag)); then
	# Require the exact r2 driver for the zero-context instrumentation patch.
	[[ $(sha256sum "$src/drivers/iio/adc/qcom-spmi-adc5.c" | cut -d' ' -f1) == e2e48b517578d58dbb6c42f65e45f81a5435cba1a4612619e95f6cb82578df85 ]] ||
		die "ADC7 diagnostic base differs from r2"
	patch -s --batch --fuzz=0 -d "$src" -p1 <"$d/0002-berlna-adc-diag.patch" || die "ADC diagnostics patch"
	cp "$d/berlna-adc-diag.h" "$src/drivers/iio/adc/"
	if ((gpio)); then
		echo "286cf64c77792e31135073ef72bff8ded9fcabee348b682e59d427e7f5e646d5  $d/berlna-adc-diag.h" | sha256sum -c -
		patch -s --batch --fuzz=0 -d "$src/drivers/iio/adc" -p1 <"$d/0003-berlna-gpio2.patch"
		cp "$d/berlna-gpio2.h" "$src/drivers/iio/adc/"
	fi
	if ((adsp)); then
		echo "286cf64c77792e31135073ef72bff8ded9fcabee348b682e59d427e7f5e646d5  $d/berlna-adc-diag.h" | sha256sum -c -
		patch -s --batch --fuzz=0 -d "$src/drivers/iio/adc" -p1 <"$d/0004-berlna-gpio2-watch.patch"
		# r2, after the r1 independent review: manual start only (not in G1). The pinned PAS driver
		# auto-boots the ADSP and recovers crashes; this patch clears both for
		# the berlna ADSP before rproc_add(), so nothing is queued at probe.
		echo "69572506aacdd14372128184f06cdef5fa2a958c6c7f83e600ad650214d84295  $src/drivers/remoteproc/qcom_q6v5_pas.c" |
			sha256sum --quiet -c - || die "PAS driver base differs from the pinned Perpetua"
		if ((!glink)); then
			patch -s --batch --fuzz=0 -d "$src" -p1 <"$d/0005-berlna-adsp-manual-start.patch" || die "ADSP manual-start patch"
		fi
	fi
fi
# The panel driver in tree, with its commands generated from the stock streams.
mkdir "$work/gen"
dtc -I dts -O dtb kernel/phase6c/fixture.dts -o "$work/gen/fixture.dtb"
python3 -I -B tests/test-phase6c.py "$stock" "$SRC_DIR/lineage-kernel-sm7325" "$KERNEL_SRC" \
	"$work/gen" generate >"$logs/panel-generate" 2>&1 || { cat "$logs/panel-generate"; die "panel commands"; }
pd="$src/drivers/gpu/drm/panel"
cp "$d6d"/{panel-motorola-berlna-tianma.c,tianma.h} "$pd/"
cp "$work/gen/commands.h" "$pd/commands.h"
sha256sum "$pd/commands.h" | sed "s#$pd/##" >"$logs/commands.h.sha256"
cat "$d/panel.Kconfig" >>"$pd/Kconfig"
echo 'obj-$(CONFIG_DRM_PANEL_MOTOROLA_BERLNA_TIANMA) += panel-motorola-berlna-tianma.o' >>"$pd/Makefile"
fragments=("$d6d/display.config" "$d6e1/touch-builtin.config" "$d/display.config")
((thermal)) && fragments+=("$d/thermal.config" "$d/refgen.config")
((adsp)) && fragments+=("$d/adsp.config")
((glink)) && fragments+=("$d/glink.config")
((gpu)) && fragments+=("$d/gpu.config")
ARCH=arm64 "$src/scripts/kconfig/merge_config.sh" -m -O "$obj" "$art/config-berlna-stage1" \
	"${fragments[@]}" >"$logs/merge" 2>&1 ||
	{ cat "$logs/merge"; die "merge failed"; }
make -s -C "$src" O="$obj" ARCH=arm64 LLVM=1 olddefconfig >"$logs/olddefconfig" 2>&1 ||
	{ cat "$logs/olddefconfig"; die "olddefconfig failed"; }
cp "$obj/.config" "$logs/config-phase8"
P8_GPU=$gpu python3 -I - "$obj/.config" "${fragments[@]}" <<'PYCONFIG' ||
import os, re, sys
def config(path):
    out = {}
    for line in open(path):
        m = re.fullmatch(r"(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set", line.strip())
        if m:
            out[m[1] or m[3]] = m[2] if m[1] else "n"
    return out
have = config(sys.argv[1])
want = {}
for p in sys.argv[2:]:
    want.update(config(p))
want.update({"CONFIG_DRM_SIMPLEDRM": "y", "CONFIG_DRM_FBDEV_EMULATION": "y", "CONFIG_FRAMEBUFFER_CONSOLE": "y",
             "CONFIG_USB_CONFIGFS_ACM": "y", "CONFIG_USB_CONFIGFS_NCM": "y", "CONFIG_MODULES": "y",
             "CONFIG_NVMEM_QCOM_QFPROM": "n", "CONFIG_QCOM_TSENS": "n", "CONFIG_SC_GPUCC_7280": "m",
             "CONFIG_QCOM_SPMI_TEMP_ALARM": "y"})
if os.environ.get("P8_GPU") == "1":
    want.update({"CONFIG_NVMEM_QCOM_QFPROM": "y", "CONFIG_QCOM_TSENS": "y", "CONFIG_SC_GPUCC_7280": "y"})
bad = {k: (v, have.get(k, "n")) for k, v in want.items() if have.get(k, "n") != v}
if bad:
    sys.exit(f"unresolved: {bad}")
PYCONFIG
	die "config did not resolve"
python3 -I -B scripts/host/phase6e1.py production-config "$obj/.config"
if ((gpu)); then
	# 6F F6 option A: the storage gate's only finding is the QFPROM driver, whose
	# node stays disabled (phase8-gpu-dtb.py); anything else fails.
	gate=$(tests/check-kernel-storage.sh "$obj/.config" 2>&1 || true)
	[[ $gate == "FAIL enabled storage or persistent-state option: CONFIG_NVMEM_QCOM_QFPROM=y" ]] ||
		{ echo "$gate"; die "storage gate (G2: only CONFIG_NVMEM_QCOM_QFPROM may be flagged)"; }
	echo "PASS storage gate: only CONFIG_NVMEM_QCOM_QFPROM=y (6F F6 option A; efuse@784000 disabled)"
else
	tests/check-kernel-storage.sh "$obj/.config" || die "storage gate"
fi
python3 -I - "$art/config-berlna-stage1" "$obj/.config" >"$logs/config-delta" <<'PYDELTA' || die "config delta"
import re, sys
def config(path):
    out = {}
    for line in open(path):
        m = re.fullmatch(r"(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set", line.strip())
        if m:
            out[m[1] or m[3]] = m[2] if m[1] else "n"
    return out
a, b = map(config, sys.argv[1:])
for k in sorted(set(a) | set(b)):
    if a.get(k, "n") != b.get(k, "n"):
        print(f"{k} {a.get(k, 'n')} -> {b.get(k, 'n')}")
PYDELTA
# The thermal layer's one THERMAL_ option is the forced power-off delay, and
# the one REGULATOR_ option is the DSI refgen driver (sixth-boot finding). Both
# are exempt by exact line, and only in the thermal variant.
exempt='^$'
((thermal)) && exempt='^(CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS 0 -> 5000|CONFIG_REGULATOR_QCOM_REFGEN m -> y)$'
((gpu)) && exempt='^(CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS 0 -> 5000|CONFIG_REGULATOR_QCOM_REFGEN m -> y|CONFIG_NVMEM_QCOM_QFPROM n -> y|CONFIG_QCOM_TSENS n -> y)$'
if grep -vE "$exempt" "$logs/config-delta" |
	grep -E '^CONFIG_(USB|PHY|TYPEC|EXTCON|SCSI|MMC|MTD|BLK|NVMEM|THERMAL|QCOM_TSENS|ARM_SMMU|CPU_FREQ|REGULATOR)'; then
	die "the delta reaches USB, storage, thermal, SMMU, cpufreq or regulator options"
fi
expected=$d/config-delta.expected
((thermal)) && expected=$d/config-delta-thermal.expected
((adsp)) && expected=$d/config-delta-thermal-adsp.expected
((glink)) && expected=$d/config-delta-thermal-glink.expected
((gpu)) && expected=$d/config-delta-thermal-glink-gpu.expected
if [[ -f $expected ]]; then
	diff "$expected" "$logs/config-delta" || die "config delta differs from the recorded one"
	echo "PASS config: $(wc -l <"$logs/config-delta") resolved changes over 5H, equal to the recorded delta"
else
	echo "NOTE no recorded delta yet: $(wc -l <"$logs/config-delta") changes in config-delta"
fi
if ((gpio)); then cmp "$prior/config-phase8" "$obj/.config"; fi
SECONDS=0
make -C "$src" O="$obj" ARCH=arm64 LLVM=1 -j"$(nproc)" Image >"$logs/build-Image" 2>&1 ||
	{ tail -60 "$logs/build-Image"; die "Image build failed"; }
grep -E 'error:' "$logs/build-Image" && die "build errors"
# The one known upstream warning in dpu_crtc.c is tolerated; nothing else in our paths.
if grep -E '(drivers/gpu/drm/(msm|panel)|nt36536|spi-geni|dma/qcom).*warning:' "$logs/build-Image" |
	grep -v 'dpu_crtc.c:.*add explicit braces'; then
	die "warnings in the display or touch path"
fi
cp "$obj/System.map" "$logs/System.map"
map="$obj/System.map"
for sym in dpu_kms_init msm_dsi_host_init dsi_phy_7nm_7280_cfgs tianma_driver nvt_ts_probe nvt_spi_driver \
	spi_geni_driver gpi_driver simpledrm_platform_driver mdss_platform_driver msm_fbdev_driver_fbdev_probe \
	$thermal_syms; do
	grep -qE " [tTdDbBrR] $sym$" "$map" || die "missing built-in $sym"
done
if ((!thermal)) && grep -qE ' [tTdD] (adc5_driver|adc_tm5_driver|qcom_refgen_driver)$' "$map"; then
	die "ADC or refgen built into the display-only Image (P8-1 must stay the sixth-boot build)"
fi
# Display supplier gate (sixth boot): the RAM-only initramfs loads no modules.
# P8-1 must reproduce exactly the refgen defect it booted with, P8-1T none.
known=()
((thermal)) || known=(--expect-missing qcom,sm8250-refgen-regulator)
for dtb in $dtbs; do
	python3 -I -B scripts/host/phase8-supplier-gate.py "$work/$dtb.dtb" "$src" "$obj/.config" "${known[@]}" \
		>"$logs/supplier-gate-$dtb" 2>&1 || { cat "$logs/supplier-gate-$dtb"; die "supplier gate ($dtb)"; }
	echo "$dtb: $(tail -1 "$logs/supplier-gate-$dtb")"
done
# The linker always emits the KUnit suite markers; the sections must be empty.
for sec in __kunit_suites __kunit_init_suites; do
	[[ $(awk -v s="${sec}_start" '$3 == s {print $1}' "$map") == \
		$(awk -v e="${sec}_end" '$3 == e {print $1}' "$map") ]] || die "KUnit suites in the Image ($sec)"
done
if grep -iE ' [tTdD] [a-z0-9_]*kunit' "$map" | grep -vE ' __kunit_(init_)?suites_(start|end)$'; then
	die "KUnit code in the Image"
fi
grep -q '^CONFIG_KUNIT=y' "$obj/.config" && die "CONFIG_KUNIT enabled"
if ((gpu)); then
	grep -qE ' [tTdD] ufshcd_init$' "$map" && die "UFS built in"
	for sym in adreno_driver a6xx_gpu_funcs gpu_cc_sc7280_driver tsens_driver qfprom_driver qcom_mdt_load; do
		grep -qE " [tTdDbBrR] $sym$" "$map" || die "missing built-in $sym (G2)"
	done
elif grep -qE ' [tTdD] (qfprom_driver|tsens_driver|ufshcd_init)$' "$map"; then
	die "eFuse, TSENS or UFS built in"
fi
adcmsg='channel %#x conversion timed out'
if ((thermal)); then
	grep -qaF "$adcmsg" "$obj/arch/arm64/boot/Image" || die "the ADC7 timeout patch is not in the Image"
else
	grep -qaF "$adcmsg" "$obj/arch/arm64/boot/Image" && die "the ADC7 timeout patch reached the P8-1 Image"
fi
if grep -qaF "BERLNA-ADC gpio2 changed" "$obj/arch/arm64/boot/Image"; then
	((adsp)) || die "GPIO2 watch leaked into another variant"
else
	((!adsp)) || die "GPIO2 watch missing"
fi
if ((adsp)); then
	for sym in qcom_pas_driver qcom_pdm_drv qrtr_proto_init qcom_smd_qrtr_driver sysmon_driver qcom_glink_smem_register; do
		grep -qE " [tTdDbBrR] $sym$" "$map" || die "missing built-in $sym"
	done
	grep -qaF "disallowed SPMI write" "$obj/arch/arm64/boot/Image" || die "SPMI ownership check missing"
fi
if grep -qaF "BERLNA-ADSP manual start only: auto_boot=0 recovery=disabled" "$obj/arch/arm64/boot/Image"; then
	((adsp && !glink)) || die "ADSP manual-start patch leaked into another variant"
else
	((!adsp || glink)) || die "ADSP manual-start patch missing"
fi
if ((glink)); then
	for sym in qcom_battmgr_driver pmic_glink_driver pmic_glink_ucsi_driver pmic_glink_altmode_driver; do
		grep -qE " [tTdDbBrR] $sym$" "$map" || die "missing built-in $sym"
	done
fi
for msg in "BERLNA-TOUCH verify part=" "BERLNA-SPI mode="; do
	if grep -qaF "$msg" "$obj/arch/arm64/boot/Image"; then
		((touchdiag)) || die "touch diagnostics leaked into another variant"
	else
		((!touchdiag)) || die "missing touch diagnostic: $msg"
	fi
done
if grep -qaF "BERLNA-TOUCH golden part=" "$obj/arch/arm64/boot/Image"; then
	((touchcrc)) || die "header golden CRC leaked into another variant"
else
	((!touchcrc)) || die "missing header golden CRC (0009)"
fi
if grep -qaF "BERLNA-ADC gpio2 verified" "$obj/arch/arm64/boot/Image"; then
	((gpio)) || die "GPIO correction leaked into another variant"
else
	((!gpio)) || die "GPIO verification missing"
fi
for msg in "BERLNA-ADC gpio2 type=" "BERLNA-ADC channel=" "BERLNA-ADC %s sid="; do
	if grep -qaF "$msg" "$obj/arch/arm64/boot/Image"; then
		((diag)) || die "ADC diagnostics leaked into another variant"
	else
		((!diag)) || die "missing diagnostic: $msg"
	fi
done
cp "$obj/arch/arm64/boot/Image" "$logs/UNREVIEWED-Image"
(cd "$logs" && sha256sum UNREVIEWED-Image $(for dtb in $dtbs; do echo "UNREVIEWED-$dtb.dtb"; done)) >"$logs/outputs.sha256"
# The kernel's own GNU build-ID varies between builds (it hashes non-loaded
# ELF sections); every loaded byte does not. Compare rebuilds by this digest.
python3 -I -B scripts/host/image-buildid-digest.py "$logs/UNREVIEWED-Image" |
	sed 's#  .*/#  #' >"$logs/image-buildid-masked.sha256"
echo "PASS ARM64 Image ($(du -h "$obj/arch/arm64/boot/Image" | cut -f1), ${SECONDS}s): MSM KMS, Tianma panel," \
	"NT36675 touch and simpledrm built in$thermal_note;" \
	"no GPU node, eFuse, TSENS, UFS or KUnit; not packaged"
cat "$logs/outputs.sha256" "$logs/image-buildid-masked.sha256"
baseline
echo "PASS Phase 8 host checks"
completed=1
