#!/usr/bin/env bash
# Host-only FIT for a read-only installed-root trial. No boot.img or device operation.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
mode=${3:-installed}
if [[ $# == 2 && $2 == --rescue-shadow ]]; then mode=shadow; fi
if [[ $# == 4 ]]; then
    [[ $mode == qualtrial ]]
    previous=$(realpath -e "$4")
fi
[[ $mode == installed || $mode == qualtrial || $mode == shadow ]]
root=$(realpath -e "${1:?private standalone root}")
if [[ $mode == shadow ]]; then
    [[ $# == 2 && $2 == --rescue-shadow ]]
elif [[ ${2:-} == --escape && $# == 2 ]]; then
    mode=emergency
else
    template=$(realpath -e "${2:?17-12 Software Fix GPT template}")
fi
fit=("$OUT_DIR"/p9-fit-r6.*)
[[ ${#fit[@]} == 1 ]]
[[ $mode == shadow || ( -f $root/root.img && ! -L $root/root.img ) ]]
(cd "$fit" && sha256sum -c --quiet "$REPO_ROOT/kernel/phase9/discovery-r6.sha256" &&
    echo 'a170a847204c8af63a0e54acb456ae31dedacfb8373d50f7aaffa30319ac9cf9  archive.cpio' | sha256sum -c --quiet - &&
    echo '580ecbb58b759411f2d729cbc70097fd2006d0cd5122412612f39865dcddf6e9  payload.its' | sha256sum -c --quiet -)
declare -A part
while read -r key file hash; do
    case $key in
        uboot|ubootcf|control|ablfdt)
            echo "$hash  $OUT_DIR/$file" | sha256sum -c --quiet -
            part[$key]=$OUT_DIR/$file ;;
    esac
done <"$REPO_ROOT/kernel/phase8/p8-g2.inputs"
w=$(mktemp -d "$OUT_DIR/standalone-fit.XXXXXXXX")
echo "$w"
cd "$w"
src=$REPO_ROOT/tools/standalone
step=$src/root-store
if [[ $mode == shadow ]]; then
    # Reuse the R2 headers and r6 init, kernel and FDT without boot content dependencies.
    cp "$root"/{target.h,inventory.h} .
    echo 'b1d023474580f05254b1c9d071d4e41473f1cadca4973f431fc32e24521385fe  inventory.h' | sha256sum -c --quiet -
    echo '5f737eba3e47596d321981de3167631f0039a6711de8725496d16f17251573b9  target.h' | sha256sum -c --quiet -
    cp "$fit"/{payload.dtb,cmdline} .
    cpio -i --quiet --to-stdout init <"$fit/archive.cpio" >init
    echo '7180920e65104a168bcdb3e709d3d1f31021c93909f27e8231f39494cd28e706  init' | sha256sum -c --quiet -
    step=$src/rescue-step
    sh -n "$step"
    aarch64-linux-gnu-gcc -I . -DRESCUE_SHADOW -Wall -Wextra -Werror -static -Os -s "$src/target.c" -o target
elif [[ $mode == emergency ]]; then
    python3 -I -B "$REPO_ROOT/scripts/host/standalone-escape.py" "$OUT_DIR" "$root" "$src"
else
    python3 -I -B "$REPO_ROOT/scripts/host/standalone-inputs.py" "$OUT_DIR" "$fit" "$root" "$template" "$mode"
    if [[ $# == 4 ]]; then
        # Same R2 inspector and private headers. Only the RAM guard changes.
        cmp inventory.h "$previous/inventory.h"
        cmp target.h "$previous/target.h"
        cp "$previous/target" target
        echo '7904e5d0eaa68b89f9181946301b669bbfaccba8ee4ac4e09f56481dcfc6aa7c  target' | sha256sum -c --quiet -
        echo '39baa8a69958f654728da4d79a49d86847e7f525f1031b752d88d9ed93478e0c  payload.dtb' | sha256sum -c --quiet -
    else
        flags=(-I . -Wall -Wextra -Werror -Os "$src/target.c")
        if [[ $mode == qualtrial ]]; then flags+=(-DQUALIFY); fi
        cc -DTARGET_TEST "${flags[@]}" -o target-check
        ./target-check
        aarch64-linux-gnu-gcc -static -s "${flags[@]}" -o target
    fi
fi
[[ $(fdtget -ts payload.dtb /chosen bootargs) == "$(cat cmdline)" ]]
sh -n init
python3 -I -B - "$fit" "$step" <<'PY'
from pathlib import Path
import sys
fit, step = map(Path, sys.argv[1:])
changes = {b'init': Path('init'), b'usr/bin/inspect-ufs': Path('target'),
           b'usr/lib/berlna/rootfs-step': step}
data = (fit/'archive.cpio').read_bytes()
pos = 0
out = bytearray()
while True:
    h = bytearray(data[pos:pos+110])
    if h[:6] != b'070701':
        sys.exit('invalid newc')
    length, namesize = (int(h[k:k+8], 16) for k in (54,94))
    name = data[pos+110:pos+109+namesize]
    start = (pos+110+namesize+3) & ~3
    end = (start+length+3) & ~3
    if name == b'usr/lib/berlna/boot-watch':
        watch = data[start:start+length]
        cadence = b'if [ $i -lt 60 ]; then sleep 1; else sleep 10; fi'
        if watch.count(cadence) != 1:
            sys.exit('unexpected thermal cadence')
        changes[name] = Path('boot-watch')
        changes[name].write_bytes(watch.replace(cadence, b'sleep 1').replace(
            b'1 s for 60 s then 10 s', b'1 s through handoff'))
    if name in changes:
        body = changes.pop(name).read_bytes()
        h[54:62] = f'{len(body):08x}'.encode()
        out.extend(h + data[pos+110:start] + body)
        out.extend(bytes(-len(out) % 4))
    else:
        out.extend(data[pos:end])
    pos = end
    if name == b'TRAILER!!!':
        break
if changes or any(data[pos:]):
    sys.exit('unexpected r6 archive')
out.extend(bytes(-len(out) % 512))
Path('archive.cpio').write_bytes(out)
PY
cpio -i --quiet --to-stdout usr/lib/berlna/boot-watch <archive.cpio | cmp - boot-watch
cpio -i --quiet --to-stdout init <archive.cpio | cmp - init
cpio -i --quiet --to-stdout usr/bin/inspect-ufs <archive.cpio | cmp - target
cpio -i --quiet --to-stdout usr/lib/berlna/rootfs-step <archive.cpio | cmp - "$step"
zstd -q -6 -T1 --zstd=wlog=21 -c <archive.cpio >frame.zst
zstd -q -dc frame.zst | cmp - archive.cpio
size=$(stat -c %s "$fit/ramdisk.cpio.zst")
pad=$((size-$(stat -c %s frame.zst)))
limit=131072
if [[ $mode == emergency ]]; then limit=786432; fi
((pad >= 0 && pad <= limit)) || die "unexpected padding: $pad"
cp frame.zst ramdisk.cpio.zst
truncate -s "$size" ramdisk.cpio.zst
cp "$fit/kernel.gz" .
sed 's/berlna phase 9 discovery/berlna phase 10 trial r1/' "$fit/payload.its" >payload.its
"$OUT_DIR/uboot-berlna-diag/tools/mkimage" -f payload.its payload.itb >mkimage.log
[[ $(stat -c %s payload.itb) == 28683921 ]] || die "FIT geometry changed"
python3 -I -B - "$REPO_ROOT/scripts/firmware" <<'VERIFY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from memory_contract import Fdt, parse_fit, verify_fit_hashes
dt = Fdt(Path('payload.itb').read_bytes())
items = parse_fit(dt)
verify_fit_hashes(dt, items)
for key, path in [('kernel-1','kernel.gz'), ('fdt-1','payload.dtb'), ('ramdisk-1','ramdisk.cpio.zst')]:
    if items[key].data != Path(path).read_bytes():
        sys.exit('FIT bytes differ: '+key)
VERIFY
python3 -I -B "$REPO_ROOT/scripts/firmware/memory_contract.py" \
    --abl-fdt "${part[ablfdt]}" --control-dtb "${part[control]}" \
    --payload-dtb payload.dtb --uboot "${part[uboot]}" --kernel "$fit/Image" \
    --fit payload.itb --initramfs ramdisk.cpio.zst --uboot-config "${part[ubootcf]}" \
    --runtime-reloc-guard >contract.log 2>&1 || { tail -12 contract.log; exit 1; }
tail -1 contract.log
extra=()
if [[ $mode != shadow ]]; then cp "$root/root.pin" .; extra=(root.pin); fi
sha256sum payload.itb kernel.gz payload.dtb cmdline ramdisk.cpio.zst archive.cpio target init "${extra[@]}" >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
head -1 SHA256SUMS
echo "PASS private read-only $mode FIT input only. Not signed or approved for hardware."
