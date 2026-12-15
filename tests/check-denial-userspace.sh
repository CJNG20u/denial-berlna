#!/usr/bin/env bash
# Phase 6G/6H: the official Denial Mobile userspace for berlna. HOST ONLY:
# reads signed metadata and packages; runs no package code; no device.
#
#   SOURCES    the reference clones are at userspace/SOURCES commits
#   SIGNATURES [denial] and [denial-phone] databases, and the inspected
#              packages, carry the pinned Denial key's signatures
#   LOCKS      each userspace/*.lock re-resolves exactly from its recorded
#              database snapshot (private copy, digests in the lock)
#   STATIC     mesa-denial and deniald (signed packages, never executed):
#              A635-family GPU tables, no software rasterizer, explicit sync,
#              dma-buf, presentation, text input, input method, atomic fences
#   DEVICE     denial/phonewave/devices/berlna follows phonewave's schema and
#              agrees with the DT, the 6F candidate and the pinned firmware
#   INPUT      touch axes equal the panel mode: identity transform
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need python3 git gpg grep aarch64-linux-gnu-readelf
cd "$REPO_ROOT"
ref="$SRC_DIR/ref-denial"
priv="$OUT_DIR/phase6h-userspace"
key=AE4108FA5E91E26BE0EE331E0F5B3AD16E023091
pw="$ref/phonewave"

# SOURCES
while read -r name url branch commit; do
	[[ $name == \#* || -z $name || $name == mesa || $name == linux-firmware || $name == denial-repo-key ]] && continue
	[[ $(git -C "$ref/$name" rev-parse HEAD) == "$commit" ]] || die "$name is not at $commit"
done <userspace/SOURCES
gpg --show-keys --with-colons "$pw/image/rootfs/usr/share/phonewave-system/denial-repo-key.asc" 2>/dev/null |
	grep -q "^fpr:::::::::$key:" || die "phonewave's repository key is not $key"
grep -q "^denial_key=$key\$" "$pw/image/build" || die "image/build key"
echo "PASS sources: denial, phonewave, droidloom, denial-apps, website at their pinned commits; key $key"

if [[ ! -d $priv/db ]]; then
	echo "SKIP signatures, locks, packages: no private snapshot at \$OUT_DIR/phase6h-userspace"
else
	gnupg=$(mktemp -d)
	trap 'rm -rf -- "$gnupg"' EXIT
	gpg --homedir "$gnupg" -q --import "$pw/image/rootfs/usr/share/phonewave-system/denial-repo-key.asc" 2>/dev/null
	valid() { gpg --homedir "$gnupg" --status-fd 1 --verify "$1.sig" "$1" 2>/dev/null | grep -q "VALIDSIG .* $key\$"; }
	for db in denial denial-phone; do valid "$priv/db/$db.db" || die "$db.db signature"; done
	echo "PASS signatures: [denial] and [denial-phone] databases signed by the Denial key"

	# LOCKS: same snapshot, same resolution.
	for lock in userspace/*.lock; do
		while read -r _ tag repo digest; do
			[[ $tag == db ]] || continue
			[[ $(sha256sum "$priv/db/$repo.db" | cut -d' ' -f1) == "$digest" ]] ||
				die "$lock: the private $repo.db is not the recorded snapshot"
		done < <(grep '^# db ' "$lock")
		case $lock in
		*droidloom*) flags=(--droidloom) ;; *minimal*) flags=(--minimal) ;;
		*emulation*) flags=(--emulation) ;; *display*) flags=(--display) ;; *) flags=() ;;
		esac
		python3 -I -B scripts/host/denial-userspace.py resolve "$priv/db" "$pw/image/packages" \
			"${flags[@]}" --lock "$gnupg/lock" >"$gnupg/out" || { cat "$gnupg/out"; die "unresolved: $lock"; }
		cmp -s "$gnupg/lock" "$lock" || die "$lock does not re-resolve"
		echo "PASS lock $(basename "$lock"): $(sed -n 2,3p "$gnupg/out" | tr '\n' ' ')"
	done

	# STATIC: the signed packages, as downloaded.
	for pkg in "$priv"/pkg/*.pkg.tar.zst; do
		valid "$pkg" || die "$(basename "$pkg") signature"
		grep -q " $(sha256sum "$pkg" | cut -d' ' -f1)\$" userspace/denial-mobile.lock ||
			die "$(basename "$pkg") is not the locked package"
	done
	root="$priv/root"
	gallium=$(ls "$root"/usr/lib/libgallium-*.so)
	turnip="$root/usr/lib/libvulkan_freedreno.so"
	for name in 'Adreno 7c+ Gen 3' 'FD643' 'Adreno 8c Gen 3'; do
		grep -qaF "$name" "$gallium" && grep -qaF "$name" "$turnip" || die "A635 family: $name"
	done
	for sw in llvmpipe softpipe lavapipe; do
		if grep -qaF "$sw" "$gallium"; then die "software rasterizer $sw in mesa-denial"; fi
	done
	[[ -f $root/usr/lib/dri/msm_dri.so && -f $root/usr/share/vulkan/icd.d/freedreno_icd.json ]] ||
		die "msm DRI driver or Turnip ICD missing"
	d="$root/usr/bin/deniald"
	aarch64-linux-gnu-readelf -h "$d" | grep -q 'Machine:.*AArch64' || die "deniald arch"
	for p in wp_linux_drm_syncobj_manager_v1 wp_linux_drm_syncobj_timeline_v1 zwp_linux_dmabuf_v1 \
		wp_presentation wp_fractional_scale_manager_v1 zwp_text_input_manager_v3 zwp_input_method IN_FENCE_FD; do
		grep -qaF "$p" "$d" || die "deniald lacks $p"
	done
	for lib in libgbm.so.1 libseat.so.1 libinput.so.10 libudev.so.1; do
		aarch64-linux-gnu-readelf -d "$d" | grep -qF "[$lib]" || die "deniald does not link $lib"
	done
	echo "PASS static (signed, never executed): Mesa 98a55f45 freedreno+Turnip carry the A635 family," \
		"no software rasterizer; deniald aarch64 with drm-syncobj, dma-buf, presentation, fractional scale," \
		"text-input v3, input-method, atomic in-fences, over gbm/libseat/libinput"
fi

# DEVICE: the phonewave-format definition.
dev=denial/phonewave/devices/berlna
python3 -I - "$dev/device.toml" "$pw/devices/roadstr/device.toml" device/berlna/sm7325-motorola-berlna.dts <<'PY' || die "device.toml"
import re, sys, tomllib
ours, ref = (tomllib.load(open(p, "rb")) for p in sys.argv[1:3])
dts = open(sys.argv[3]).read()
assert set(ours) == set(ref), (set(ours) ^ set(ref))
for k in ("display", "touch"):
    assert set(ours[k]) == set(ref[k]), k
assert set(ours["haptics"]) <= set(ref["haptics"])
first = re.search(r'compatible = "([^",]+),([^"]+)"', dts)
assert first and first[2] == ours["codename"] == "berlna", "codename is the DT's first compatible"
assert ours["dtb"] == "qcom/sm7325-motorola-berlna.dtb" and ours["soc"] == "sm7325"
assert ours["display"]["resolution"] == [1080, 2460]
print("PASS device.toml: phonewave schema, codename = DT compatible, 1080x2460")
PY
conf="$dev/boot/tail/stock-firmware.conf"
[[ $(grep -oE '^[a-z]+=' "$conf" | sort | tr -d '\n') == \
	$(grep -oE '^[a-z]+=' "$pw/devices/roadstr/boot/tail/stock-firmware.conf" | sort | tr -d '\n') ]] ||
	die "stock-firmware.conf keys differ from phonewave's"
target=$(sed -n 's/^target=//p' "$conf")
required=$(sed -n 's/^required=//p' "$conf")
grep -q "firmware-name = \"$target/$required\";" kernel/phase6f/berlna-gpu.dtsi ||
	die "the 6F candidate does not load $target/$required"
cmp -s "$dev/boot/tail/stock-firmware.sha256" <(python3 -I -B scripts/host/gpu-firmware.py sha256) ||
	die "stock-firmware.sha256 differs from the pinned ZAP"
if [[ -d $OUT_DIR/phase6f-firmware/image ]]; then
	(cd "$OUT_DIR/phase6f-firmware/image" && sha256sum --quiet -c) <"$dev/boot/tail/stock-firmware.sha256"
fi
grep -qx 'DSI-1=0,0' "$dev/rootfs/usr/share/berlna/outputs.conf" || die "outputs.conf"
echo "PASS stock firmware: phonewave keys; $target/$required is what the 6F DT loads; digests pinned"

# INPUT: touch axes equal the panel mode, no swap or inversion.
grep -qE 'touchscreen-size-x = <1080>;' kernel/phase6e/berlna-touch.dtsi &&
	grep -qE 'touchscreen-size-y = <2460>;' kernel/phase6e/berlna-touch.dtsi || die "touch size"
if grep -qE 'touchscreen-(swapped-x-y|inverted-x|inverted-y)' kernel/phase6e/berlna-touch.dtsi; then
	die "touch axes transformed"
fi
grep -qE 'TM_W = 1080,' kernel/phase6d/tianma.h && grep -qE 'TM_H = 2460,' kernel/phase6d/tianma.h &&
	grep -q '.hdisplay = TM_W,' kernel/phase6d/panel-motorola-berlna-tianma.c &&
	grep -q '.vdisplay = TM_H,' kernel/phase6d/panel-motorola-berlna-tianma.c ||
	die "panel mode"
echo "PASS input: touch 1080x2460 on panel 1080x2460, no swap/inversion: identity transform"
echo "PASS Denial userspace host checks"
