#!/usr/bin/env bash
# Phase 8: the display-first initramfs VARIANT. HOST ONLY; private output.
# Not a boot image and not packaged: a gated candidate needs review first.
#
#   phase8-initramfs.sh OUTDIR [TOUCH_FIRMWARE_CPIO]
#
# Starts from the preserved, hash-checked 5H initramfs (same BusyBox, same
# init) and adds exactly:
#   /usr/bin/berlna-kms-test        static aarch64 display test (tools/kms-test)
#   /usr/bin/fetch-rootfs           verified RAM root transfer (Phase 7)
#   /usr/lib/berlna/rootfs-step     PID-1 switch to the RAM root, berlna.rootfs=1 only
#   one line in /init, after DIAG-SUMMARY, that sources rootfs-step
#   /usr/lib/berlna/boot-watch      early kernel/thermal/display watch (tools/boot-watch)
#   one line in /init, after pseudo-fs-mounted, that starts it
#   /sbin/poweroff                  replaces the BusyBox link: records a kernel
#                                   (orderly_poweroff) request, then powers off;
#                                   any other caller gets BusyBox poweroff
#   /lib/firmware/novatek/...       only if TOUCH_FIRMWARE_CPIO is given: the
#                                   private archive from touch-firmware-pack.py,
#                                   verified against its pinned digest
# Output: OUTDIR/initramfs-berlna-phase8.cpio.gz, OUTDIR/MANIFEST, SHA256SUMS.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need aarch64-linux-gnu-gcc cpio gzip git python3 sha256sum
out=$(realpath -m "${1:?OUTDIR}")
fw=${2:+$(realpath -e "$2")}
[[ $out != "$(realpath "$REPO_ROOT")"/* ]] || die "OUTDIR inside the repository"
base="$OUT_DIR/preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz"
printf '%s  %s\n' 1caeab919bd4fde5cffcf1b70df8287408938ab02ab6d4ea5ff6f7845b1da1ef "$base" | sha256sum -c --quiet - ||
	die "the preserved 5H initramfs does not match its recorded SHA-256"
work=$(mktemp -d "${TMPDIR:-/tmp}/p8ird.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8

# The display test, against the pinned UAPI.
mkdir -p "$work/include/drm"
for f in drm.h drm_mode.h; do
	git -C "$KERNEL_SRC" show "$pinned:include/uapi/drm/$f" |
		sed -E 's/\b(__user|__force|__iomem)\b//g' >"$work/include/drm/$f"
done
aarch64-linux-gnu-gcc -std=gnu11 -O2 -Wall -Wextra -Werror -I"$work/include" -static \
	"$REPO_ROOT/tools/kms-test/berlna-kms-test.c" -o "$work/berlna-kms-test"

r="$work/root"
mkdir "$r"
(cd "$r" && zcat "$base" | cpio -id --quiet --no-absolute-filenames 2>/dev/null || true)
[[ -x $r/bin/busybox && -f $r/init ]] || die "5H initramfs did not unpack"
cmp -s "$r/init" "$REPO_ROOT/initramfs/init" || die "5H init differs from initramfs/init"
install -D -m 0755 "$work/berlna-kms-test" "$r/usr/bin/berlna-kms-test"
install -D -m 0755 "$REPO_ROOT/tools/rootfs-transfer/fetch-rootfs" "$r/usr/bin/fetch-rootfs"
install -D -m 0644 "$REPO_ROOT/tools/rootfs-transfer/rootfs-step" "$r/usr/lib/berlna/rootfs-step"
install -D -m 0644 "$REPO_ROOT/tools/boot-watch/boot-watch" "$r/usr/lib/berlna/boot-watch"
[[ $(readlink "$r/sbin/poweroff") == /bin/busybox ]] || die "5H /sbin/poweroff is not the BusyBox link"
rm -- "$r/sbin/poweroff"
install -m 0755 "$REPO_ROOT/tools/boot-watch/poweroff" "$r/sbin/poweroff"
anchor='[ "${nerr:-0}" -gt 0 ] && while read -r e; do marker "  error: $e"; done < /run/diag-errors'
hook='[ -r /usr/lib/berlna/rootfs-step ] && . /usr/lib/berlna/rootfs-step'
wanchor='marker "pseudo-fs-mounted"'
whook='[ -r /usr/lib/berlna/boot-watch ] && . /usr/lib/berlna/boot-watch && boot_watch_start'
[[ $(grep -cxF "$anchor" "$r/init") == 1 ]] || die "init anchor not found exactly once"
[[ $(grep -cxF "$wanchor" "$r/init") == 1 ]] || die "init watch anchor not found exactly once"
python3 -I - "$r/init" "$anchor" "$hook" "$wanchor" "$whook" <<'PY'
import sys
path, anchor, hook, wanchor, whook = sys.argv[1:]
s = open(path).read()
s = s.replace(anchor + "\n", anchor + "\n" + hook + "\n", 1)
s = s.replace(wanchor + "\n", wanchor + "\n" + whook + "\n", 1)
open(path, "w").write(s)
PY
if [[ -n $fw ]]; then
	python3 -I -B "$REPO_ROOT/scripts/host/touch-firmware-pack.py" verify "$fw" || die "touch firmware archive"
	(cd "$r" && cpio -idm --quiet --no-absolute-filenames <"$fw")
fi
mkdir -p -m 700 "$out"
python3 -I "$REPO_ROOT/tools/rootfs-transfer/mkcpio.py" "$r" "$out/initramfs-berlna-phase8.cpio.gz"
{
	echo "# Phase 8 initramfs variant (UNREVIEWED; not a boot image)"
	echo "base_5h_sha256=1caeab919bd4fde5cffcf1b70df8287408938ab02ab6d4ea5ff6f7845b1da1ef"
	echo "repo_head=$(git -C "$REPO_ROOT" rev-parse HEAD)"
	echo "touch_firmware=$([[ -n $fw ]] && echo included || echo absent)"
	(cd "$r" && sha256sum usr/bin/berlna-kms-test usr/bin/fetch-rootfs usr/lib/berlna/rootfs-step \
		usr/lib/berlna/boot-watch sbin/poweroff init)
} >"$out/MANIFEST"
(cd "$out" && sha256sum initramfs-berlna-phase8.cpio.gz MANIFEST >SHA256SUMS)
chmod -R go-rwx "$out"
cat "$out/SHA256SUMS"
