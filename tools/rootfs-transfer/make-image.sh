#!/usr/bin/env bash
# make-image.sh ROOTDIR OUTDIR: pack a built root filesystem for fetch-rootfs.
# HOST ONLY. Runs tar in the same unprivileged user namespace that owns
# ROOTDIR (scripts/host/build-rootfs.sh), so ownership inside is root's and
# the packages' own users'. Output: OUTDIR/rootfs.tar.gz (sorted, numeric
# owners, no gzip name or timestamp) and OUTDIR/rootfs.manifest.
set -euo pipefail
root=$(realpath "${1:?ROOTDIR}") out=$(realpath -m "${2:?OUTDIR}")
mkdir -p "$out"
rm -f "$out/rootfs.tar.gz" "$out/rootfs.manifest"
unshare --map-auto --map-root-user bash -o pipefail -c '
	set -e
	cd "$1"
	installed=$(du -sb --apparent-size . | cut -f1)
	tar --sort=name --numeric-owner --xattrs --acls -cf - . | gzip -n -6 >"$2/rootfs.tar.gz"
	echo "$installed" >"$2/.installed"
' sh "$root" "$out"
bytes=$(stat -c %s "$out/rootfs.tar.gz")
{
	echo "image=rootfs.tar.gz"
	echo "bytes=$bytes"
	echo "sha256=$(sha256sum "$out/rootfs.tar.gz" | cut -d' ' -f1)"
	echo "installed_bytes=$(cat "$out/.installed")"
} >"$out/rootfs.manifest"
rm -f "$out/.installed"
cat "$out/rootfs.manifest"
