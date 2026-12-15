#!/usr/bin/env bash
# EMULATION ONLY (Phase 7): builds the QEMU virt guest kernel used by the
# graphical-userspace and USB-transfer tests, from a pristine archive of the
# pinned Perpetua commit: defconfig + virt.config + emulation/qemu-virt.config.
# Output: $OUT_DIR/phase7-emu-kernel/{Image,config,Image.sha256}. Never berlna.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
unset KCONFIG_CONFIG KBUILD_OUTPUT KCONFIG_ALLCONFIG
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need git make clang ld.lld
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
out="$OUT_DIR/phase7-emu-kernel"
[[ $out != "$OUT_DIR/kbuild"* && $out != "$OUT_DIR/preserved-"* ]] || die "refusing a 5H path"
rm -rf "$out/src" "$out/obj"
mkdir -p "$out/src" "$out/obj"
git -C "$KERNEL_SRC" archive "$pinned" | tar -x -C "$out/src"
cd "$out/src"
ARCH=arm64 scripts/kconfig/merge_config.sh -m -O "$out/obj" arch/arm64/configs/defconfig \
	arch/arm64/configs/virt.config "$REPO_ROOT/emulation/qemu-virt.config" >"$out/merge.log" 2>&1
make -s O="$out/obj" ARCH=arm64 LLVM=1 olddefconfig
missing=$(grep -E '^CONFIG_[A-Z0-9_]+=y' "$REPO_ROOT/emulation/qemu-virt.config" |
	while read -r l; do grep -qx "$l" "$out/obj/.config" || echo "$l"; done)
[[ -z $missing ]] || die "emulation options dropped: $missing"
make -s O="$out/obj" ARCH=arm64 LLVM=1 -j"$(nproc)" Image >"$out/build.log" 2>&1 ||
	{ tail -40 "$out/build.log"; die "emulation kernel build failed"; }
cp "$out/obj/arch/arm64/boot/Image" "$out/Image"
cp "$out/obj/.config" "$out/config"
(cd "$out" && sha256sum Image >Image.sha256)
rm -rf "$out/src" "$out/obj"
echo "PASS emulation kernel: $(du -h "$out/Image" | cut -f1), $(cut -c1-16 "$out/Image.sha256")"
