#!/usr/bin/env bash
# Validate the berlna DTB and build artifacts on the host.
#  1. dtc warnings for the berlna DTB (W=1)
#  2. dt-schema validation (make CHECK_DTBS=y) if dt-validate is available
#  3. DTB content assertions (tests/check-dtb.sh)
#  4. Static safety checks of the initramfs (tests/check-initramfs-safety.sh)
#  5. Generic QEMU boot of kernel + initramfs (tests/qemu-initramfs.sh)
# Writes a summary to $OUT_DIR/logs/validation-summary.txt
source "$(dirname "$0")/lib.sh"
assert_no_device_ops

KO="$OUT_DIR/kbuild"; ART="$OUT_DIR/artifacts"; LOGS="$OUT_DIR/logs"
SUM="$LOGS/validation-summary.txt"
mkdir -p "$LOGS"
: > "$SUM"
result() { printf '%-34s %s\n' "$1" "$2" | tee -a "$SUM" >&2; }

if [[ -n "${DTSCHEMA_VENV:-}" ]]; then export PATH="$DTSCHEMA_VENV/bin:$PATH"; fi
MAKE=(make -C "$KERNEL_SRC" O="$KO" ARCH=arm64 LLVM=1 -j"${JOBS:-$(nproc)}")

# 1. dtc W=1
"${MAKE[@]}" W=1 "qcom/$DTB_NAME.dtb" > "$LOGS/dtc-w1.log" 2>&1 || die "dtb build with W=1 failed"
awk -v board="$DTB_NAME" '($0 ~ board || /sm7325|kodiak|pm7325|pmk8350/) && tolower($0) ~ /warning/' \
	"$LOGS/dtc-w1.log" > "$LOGS/dtc-w1-warnings.txt"
result "dtc W=1 warnings (berlna-related)" "$(wc -l < "$LOGS/dtc-w1-warnings.txt")"

# 2. dt-schema
if command -v dt-validate >/dev/null 2>&1; then
	touch "$KERNEL_SRC/arch/arm64/boot/dts/qcom/$DTB_NAME.dts"
	"${MAKE[@]}" CHECK_DTBS=y "qcom/$DTB_NAME.dtb" > "$LOGS/dtbs-check.log" 2>&1 \
		|| die "dtbs_check run failed (see $LOGS/dtbs-check.log)"
	awk -v dtb="$DTB_NAME.dtb: " 'index($0, dtb)' "$LOGS/dtbs-check.log" > "$LOGS/dtbs-check-findings.txt"
	result "dt-schema findings" "$(wc -l < "$LOGS/dtbs-check-findings.txt")"
else
	result "dt-schema findings" "SKIPPED (dt-validate not installed)"
fi

# 3. DTB assertions: the packaged DTB must be the one just rebuilt.
"$REPO_ROOT/tests/check-kernel-storage.sh" "$ART/config-berlna-stage1"
cmp -s "$KO/arch/arm64/boot/dts/qcom/$DTB_NAME.dtb" "$ART/$DTB_NAME.dtb" \
	|| die "built DTB differs from the artifact"
if "$REPO_ROOT/tests/check-dtb.sh" "$ART/$DTB_NAME.dtb" > "$LOGS/check-dtb.log" 2>&1; then
	result "DTB content assertions" "PASS"
	"$REPO_ROOT/tests/check-dtb-regressions.sh" "$ART/$DTB_NAME.dtb" > "$LOGS/check-dtb-regressions.log" 2>&1 \
		|| { cat "$LOGS/check-dtb-regressions.log" >&2; die "DTB negative regressions failed"; }
	result "DTB negative regressions" "PASS"
else
	result "DTB content assertions" "FAIL (see $LOGS/check-dtb.log)"; cat "$LOGS/check-dtb.log" >&2; exit 1
fi

# Cross-check the actual compiled tree, driver closure and compressed/expanded limits.
python3 -I -B "$REPO_ROOT/tests/test-phase6a.py" "$ART"
result "Phase 6A dependency regressions" "PASS"

# 4. initramfs safety
if "$REPO_ROOT/tests/check-initramfs-safety.sh" "$ART/initramfs-berlna-stage1.cpio.gz" > "$LOGS/check-initramfs.log" 2>&1; then
	result "initramfs safety checks" "PASS"
else
	result "initramfs safety checks" "FAIL (see $LOGS/check-initramfs.log)"; cat "$LOGS/check-initramfs.log" >&2; exit 1
fi

# 5. QEMU (generic arm64 'virt' machine, NOT the phone)
if command -v qemu-system-aarch64 >/dev/null 2>&1; then
	if "$REPO_ROOT/tests/qemu-initramfs.sh" "$ART/Image" "$ART/initramfs-berlna-stage1.cpio.gz" > "$LOGS/qemu.log" 2>&1; then
		result "QEMU virt boot (generic)" "PASS"
	else
		result "QEMU virt boot (generic)" "FAIL (see $LOGS/qemu.log)"; tail -30 "$LOGS/qemu.log" >&2; exit 1
	fi
else
	result "QEMU virt boot (generic)" "SKIPPED (qemu-system-aarch64 not installed)"
fi

# 6. Phase 5H Linux framebuffer breadcrumbs on QEMU virt (kernel patch 0003):
#    sequence, panic colour, opt-in, refusals, simpledrm/fbcon handover.
if command -v qemu-system-aarch64 >/dev/null 2>&1; then
	if QEMU_BREADCRUMB_LOGDIR="$LOGS" python3 -I -B "$REPO_ROOT/tests/qemu-breadcrumb.py" "$ART/Image" \
		"$ART/initramfs-berlna-stage1.cpio.gz" > "$LOGS/qemu-breadcrumb.log" 2>&1; then
		result "QEMU breadcrumbs (generic)" "PASS ($(grep -c '^PASS' "$LOGS/qemu-breadcrumb.log") checks)"
	else
		result "QEMU breadcrumbs (generic)" "FAIL (see $LOGS/qemu-breadcrumb.log)"; cat "$LOGS/qemu-breadcrumb.log" >&2; exit 1
	fi
else
	result "QEMU breadcrumbs (generic)" "SKIPPED (qemu-system-aarch64 not installed)"
fi

result "Hardware (berlna) boot" "UNTESTED, not authorized"
log "summary written to $SUM"
