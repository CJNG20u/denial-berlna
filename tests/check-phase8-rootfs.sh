#!/usr/bin/env bash
# Phase 8D: the berlna display-only RAM root. HOST ONLY; nothing is executed
# from the root except the namespace's own pacman -Q during its build.
#
#   OVERLAY  denial/berlna-rootfs + denial/berlna-display-only carry no
#            emulation setting, virtual input, autologin on a VM console, test
#            probe or GPU render device; session.conf exports the software
#            GBM/EGL selection; the guard script parses
#   ROOT     (when $OUT_DIR/phase8-rootfs/root exists) packages equal the
#            display lock; cmp, pidof, kms_swrast and the overlays are present;
#            no emulation file is present
#   BUDGET   (with PHASE8_IMAGE=1) packs the root like make-image.sh and checks
#            fetch-rootfs's own memory rule against the phone's MemTotal
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
hw=(denial/berlna-rootfs denial/berlna-display-only)
emul='ttyAMA0|Virtual-1|QEMU|bochs|virtio|emu-settings|transfer-probe|EMULATION'
if grep -rnE "$emul" "${hw[@]}"; then die "an emulation setting is in a hardware overlay"; fi
if grep -rn 'DENIAL_RENDER_DEVICE' denial/berlna-display-only; then die "display-only names a render device"; fi
for v in LIBGL_ALWAYS_SOFTWARE=1 MESA_LOADER_DRIVER_OVERRIDE=kms_swrast DENIAL_NO_VULKAN=1 LP_NUM_THREADS=4; do
	env -i bash -c 'set -e; source "$1"; env' sh denial/berlna-display-only/etc/denial/session.conf |
		grep -qx "$v" || die "session.conf does not export $v"
done
tests/check-phase8-guard.sh
bash -n denial/berlna-display-only/usr/lib/berlna/session-guard
[[ -x denial/berlna-display-only/usr/lib/berlna/session-guard ]] || die "guard not executable"
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["power"]["idleDpmsTimeoutSeconds"] >= 900' \
	denial/berlna-display-only/usr/share/berlna/display-settings.json
echo "PASS overlays: no emulation settings; software GBM/EGL exported; guard parses; DPMS held off for the session"

root="${PHASE8_ROOT_DIR:-$OUT_DIR/phase8-rootfs/root}"
log="$OUT_DIR/phase8-rootfs/log"
[[ -f $log/installed.txt ]] || { echo "SKIP root checks: build it with scripts/host/build-rootfs.sh"; exit 0; }
diff <(grep -v '^#' userspace/denial-display-swrast.lock | awk '{print $2, $3}' | sort) \
	<(sort "$log/installed.txt") || die "installed packages differ from the display lock"
echo "PASS root: $(wc -l <"$log/installed.txt") packages equal userspace/denial-display-swrast.lock"
# The root's files belong to subordinate IDs: inspect them inside the namespace.
unshare --map-auto --map-root-user bash -s "$root" <<'EOF' || die "root contents"
set -e
r=$1
for f in usr/lib/berlna/session-guard etc/systemd/system/berlna-session-guard.service \
	etc/systemd/system/denial.service.d/thermal.conf; do
	cmp "denial/berlna-display-only/$f" "$r/$f" || { echo "stale guard overlay: $f"; exit 1; }
done
for f in usr/bin/systemd-notify usr/bin/cmp usr/bin/pidof usr/bin/awk usr/bin/denial-session usr/bin/deniald \
	usr/lib/dri/kms_swrast_dri.so usr/lib/berlna/session-guard etc/denial/session.conf \
	etc/systemd/system/multi-user.target.wants/berlna-session-guard.service \
	usr/lib/tmpfiles.d/berlna-display-seed.conf usr/lib/udev/rules.d/60-berlna-touch.rules; do
	[ -e "$r/$f" ] || { echo "missing /$f"; exit 1; }
done
grep -qx 'export MESA_LOADER_DRIVER_OVERRIDE=kms_swrast' "$r/etc/denial/session.conf" ||
	{ echo "session.conf is not the display-only one"; exit 1; }
if find "$r/etc" "$r/usr/lib/udev" "$r/usr/share" -name '*emulation*' -o -name '*ttyAMA0*' | grep .; then
	echo "emulation file present"; exit 1
fi
[ "$(stat -c %u "$r/usr/lib/berlna/session-guard")" = 0 ] || { echo "guard not owned by root"; exit 1; }
EOF
echo "PASS root: cmp, pidof, kms_swrast, guard and seed present; no emulation file; overlay owned by root"
if [[ ${PHASE8_IMAGE:-0} == 1 ]]; then
	img="${PHASE8_ROOT_IMAGE:-$OUT_DIR/phase8-rootfs/image}"
	tools/rootfs-transfer/make-image.sh "$root" "$img" >/dev/null
	python3 -I - "$img/rootfs.manifest" <<'PY'
import sys
m = dict(l.split("=", 1) for l in open(sys.argv[1]).read().split())
b, i = int(m["bytes"]), int(m["installed_bytes"])
memtotal = 7458660            # KiB, the phone under the 5H kernel (Verified, 5H capture)
reserve = 786432              # fetch-rootfs default reserve, KiB
need = (b + i) // 1024 + reserve
after = memtotal - i // 1024  # the root stays in RAM after the download is freed
print(f"BUDGET image {b / 2**20:.0f} MiB, root {i / 2**20:.0f} MiB; fetch needs {need / 1024:.0f} MiB "
      f"of MemTotal {memtotal / 1024:.0f} MiB; {after / 1024:.0f} MiB remain beside the root")
assert need < memtotal * 0.6, "the transfer would need more than 60% of MemTotal"
PY
	cat "$img/rootfs.manifest"
fi
