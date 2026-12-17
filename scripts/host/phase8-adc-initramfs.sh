#!/usr/bin/env bash
# Host only. Repack the preserved r4 with a one-shot KMS interlock.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
[[ $# == 1 || ( $# == 2 && $2 == --gpio2 ) || ( $# == 4 && $2 == --adsp ) || ( $# == 5 && $2 == --glink ) ||
	( $# == 6 && $2 == --gpu ) ]] ||
	die "usage: $0 OUTPUT [--gpio2 | --adsp RELEASE PRIVATE_ADSP_DIR | --glink RELEASE PRIVATE_ADSP_DIR TOUCH_FW_CPIO" \
		"| --gpu RELEASE PRIVATE_ADSP_DIR TOUCH_FW_CPIO PRIVATE_GPU_FW_DIR]"
out=$(realpath -m "${1:?new external output directory}")
# P8-G2: --gpu is --glink plus the GPU layer (tools/g2), below.
gpu=0
if [[ ${2:-} == --gpu ]]; then
	gpu=1
	gpufw=$(realpath "$6")
	[[ $gpufw != "$REPO_ROOT" && $gpufw != "$REPO_ROOT/"* ]] || die "GPU firmware must stay outside the repository"
	python3 -I -B "$REPO_ROOT/scripts/host/gpu-firmware.py" zap "$gpufw"
	python3 -I -B "$REPO_ROOT/scripts/host/gpu-firmware.py" microcode "$gpufw"
	set -- "$1" --glink "$3" "$4" "$5"
fi
if [[ ${2:-} == --adsp || ${2:-} == --glink ]]; then
	# P8-1T-ADSP: the stock split image, verified against its pins first.
	release=$3
	fw=$(realpath "$4")
	[[ $fw != "$REPO_ROOT" && $fw != "$REPO_ROOT/"* ]] || die "firmware must stay outside the repository"
	python3 -I -B "$REPO_ROOT/scripts/host/adsp-firmware.py" check --release "$release" "$fw"
	pins=$REPO_ROOT/tests/fixtures/adsp-$release.sha256
fi
if [[ ${2:-} == --glink ]]; then
	touchfw=$(realpath "$5")
	[[ $touchfw != "$REPO_ROOT/"* ]] || die "touch firmware must stay outside the repository"
	python3 -I -B "$REPO_ROOT/scripts/host/touch-firmware-pack.py" verify "$touchfw"
fi
[[ $out != "$REPO_ROOT" && $out != "$REPO_ROOT/"* && ! -e $out ]] || die "need a new external directory"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
archive=initramfs-berlna-phase8.cpio.gz
r4="$OUT_DIR/phase8-initramfs/display-r4/$archive"
printf '%s  %s\n' 0d7dc285f9d9a847479ec6e95a3dcf8f942bf5380d9cac573e0ef980635ea2c7 "$r4" | sha256sum --quiet -c -
mkdir "$work/root"
cd "$work/root"
# The emulation packer recreates the console device node without host mknod.
zcat "$r4" | cpio --quiet -id --no-absolute-filenames --nonmatching dev/console
mv usr/bin/berlna-kms-test usr/lib/berlna/kms-render
printf '%s  %s\n' 9f6516faa135fddb291db5293bdeda878a52c4c5f267c7cc1fdaf84ee9663e52 usr/lib/berlna/kms-render | sha256sum --quiet -c -
if [[ ${2:-} == --glink ]]; then
	install -m 0755 "$REPO_ROOT/tools/g1/admit-glink" usr/bin/berlna-kms-test
else
	install -m 0755 "$REPO_ROOT/tools/kms-test/admit-adc" usr/bin/berlna-kms-test
fi
if [[ ${2:-} == --gpio2 ]]; then
	echo "c8eba50f31ddb63867eaf6c8935263d1b7b32bde8e27176a3aa83a718beef6a8  usr/bin/berlna-kms-test" | sha256sum -c --quiet -
	patch -s --batch --fuzz=0 usr/bin/berlna-kms-test <"$REPO_ROOT/tools/kms-test/admit-gpio.patch"
fi
if [[ ${2:-} == --adsp ]]; then
	# admit-adc is unchanged: its full-history rule refuses KMS in a boot whose
	# early THERM rows exceed 40960, so this image is evidence-only.
	patch -s --batch --fuzz=0 usr/lib/berlna/boot-watch <"$REPO_ROOT/tools/boot-watch/boot-watch-adsp.patch"
	install -m 0755 "$REPO_ROOT/tools/adsp/berlna-adsp-start" usr/bin/berlna-adsp-start
	install -d -m 0755 usr/lib/berlna/adsp
	# The manifest is the release pin file itself, so the staged set is exactly the pinned set.
	cp "$pins" usr/lib/berlna/adsp/MANIFEST
	chmod 0444 usr/lib/berlna/adsp/MANIFEST
	while read -r _ name; do install -m 0444 "$fw/$name" "usr/lib/berlna/adsp/$name"; done <usr/lib/berlna/adsp/MANIFEST
	(cd usr/lib/berlna/adsp && sha256sum --quiet -c MANIFEST)
	[[ ! -e lib/firmware ]] || die "nothing may sit at the auto-boot firmware path"
fi
if [[ ${2:-} == --glink ]]; then
	# P8-G1: the stock ADSP boots by itself (upstream PAS auto-boot) from the
	# DTB firmware-name path; pmic-glink, battmgr and the G1 admission follow.
	patch -s --batch --fuzz=0 usr/lib/berlna/boot-watch <"$REPO_ROOT/tools/boot-watch/boot-watch-adsp.patch"
	install -m 0644 "$REPO_ROOT/tools/g1/g1-admission" usr/lib/berlna/g1-admission
	echo "d1070b6650ac48c451149666385da3c1758429fb845a99d0550bec4f9ab190b7  usr/lib/berlna/rootfs-step" | sha256sum -c --quiet -
	patch -s --batch --fuzz=0 usr/lib/berlna/rootfs-step <"$REPO_ROOT/tools/g1/rootfs-step-g1.patch"
	guard=$REPO_ROOT/denial/berlna-display-only/usr/lib/berlna/session-guard
	echo "83734086d868f53507962363fa46aa0ce9c9a9ccfb385a4d948462a3771c8d08  $guard" | sha256sum -c --quiet -
	install -m 0755 "$guard" usr/lib/berlna/session-guard-g1
	patch -s --batch --fuzz=0 usr/lib/berlna/session-guard-g1 <"$REPO_ROOT/tools/g1/session-guard-g1.patch"
	[[ ! -e lib/firmware ]] || die "the r4 base already has firmware"
	adspdir=lib/firmware/qcom/sm7325/motorola/berlna
	install -d -m 0755 "$adspdir"
	while read -r _ name; do install -m 0444 "$fw/$name" "$adspdir/$name"; done <"$pins"
	(cd "$adspdir" && sha256sum --quiet -c "$pins")
	[[ $(ls "$adspdir" | wc -l) == $(wc -l <"$pins") ]] || die "unexpected ADSP firmware files"
	cpio -idm --quiet --no-absolute-filenames <"$touchfw"
	[[ $(find lib/firmware -type f | wc -l) == $(( $(wc -l <"$pins") + 1 )) ]] || die "unexpected firmware files"
	[[ ! -e usr/bin/berlna-adsp-start ]] || die "no manual ADSP helper in G1"
fi
if ((gpu)); then
	patch -s --batch --fuzz=0 usr/lib/berlna/g1-admission <"$REPO_ROOT/tools/g2/g1-admission-g2.patch"
	patch -s --batch --fuzz=0 usr/lib/berlna/rootfs-step <"$REPO_ROOT/tools/g2/rootfs-step-g2.patch"
	patch -s --batch --fuzz=0 usr/lib/berlna/session-guard-g1 <"$REPO_ROOT/tools/g2/session-guard-g2.patch"
	# r4: the kernel-record collector writes a gap record when kmsg overwrote records unread.
	patch -s --batch --fuzz=0 usr/lib/berlna/boot-watch <"$REPO_ROOT/tools/g2/boot-watch-g2.patch"
	install -m 0644 "$REPO_ROOT/tools/g2/g2-gpu-probe" usr/lib/berlna/g2-gpu-probe
	install -m 0644 "$REPO_ROOT/tools/g2/session-g2.conf" usr/lib/berlna/session-g2.conf
	# msm-gpu-diag (Phase 6F), static aarch64, against the pinned Perpetua UAPI.
	mkdir -p "$work/inc/drm"
	for f in drm.h drm_mode.h msm_drm.h; do
		git -C "$KERNEL_SRC" show "0c4e7e76fc3d54fdea38b6994f89443a24aa73b8:include/uapi/drm/$f" |
			sed -E 's/\b(__user|__force|__iomem)\b//g' >"$work/inc/drm/$f"
	done
	aarch64-linux-gnu-gcc -std=gnu11 -O2 -Wall -Wextra -Werror -I"$work/inc" -static \
		"$REPO_ROOT/tools/gpu-diag/msm-gpu-diag.c" -o usr/bin/msm-gpu-diag
	file usr/bin/msm-gpu-diag | grep -q 'ARM aarch64.*statically linked' || die "msm-gpu-diag is not static aarch64"
	# The device's own signed ZAP next to the ADSP (DTB firmware-name), and the
	# stock SQE and GMU at the paths the Perpetua catalog asks for.
	for name in a660_zap.mdt a660_zap.b00 a660_zap.b01 a660_zap.b02; do
		install -m 0444 "$gpufw/$name" "lib/firmware/qcom/sm7325/motorola/berlna/$name"
	done
	for name in a660_sqe.fw a660_gmu.bin; do install -m 0444 "$gpufw/$name" "lib/firmware/qcom/$name"; done
	python3 -I -B "$REPO_ROOT/scripts/host/gpu-firmware.py" zap lib/firmware/qcom/sm7325/motorola/berlna >/dev/null
	python3 -I -B "$REPO_ROOT/scripts/host/gpu-firmware.py" microcode lib/firmware/qcom >/dev/null
	[[ $(find lib/firmware -type f | wc -l) == $(( $(wc -l <"$pins") + 1 + 6 )) ]] || die "unexpected firmware files (G2)"
fi
mkdir -m 700 "$out"
python3 -I "$REPO_ROOT/tools/rootfs-transfer/mkcpio.py" . "$out/$archive"
sha256sum init usr/bin/berlna-kms-test usr/lib/berlna/{kms-render,boot-watch} sbin/poweroff >"$out/MANIFEST"
if [[ ${2:-} == --adsp ]]; then
	sha256sum usr/bin/berlna-adsp-start usr/lib/berlna/adsp/MANIFEST >>"$out/MANIFEST"
fi
if [[ ${2:-} == --glink ]]; then
	sha256sum usr/lib/berlna/{g1-admission,rootfs-step,session-guard-g1} usr/bin/fetch-rootfs \
		$(find lib/firmware -type f | LC_ALL=C sort) >>"$out/MANIFEST"
fi
if ((gpu)); then
	sha256sum usr/lib/berlna/{g2-gpu-probe,session-g2.conf} usr/bin/msm-gpu-diag >>"$out/MANIFEST"
fi
cd "$out"
sha256sum "$archive" MANIFEST >SHA256SUMS
cat SHA256SUMS
