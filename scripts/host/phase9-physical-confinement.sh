#!/usr/bin/env bash
# Host-only incremental build of the unactivated physical SM7325 UFS
# single-request confinement candidate. Never packages or boots an image.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
payload=$(realpath -e "${1:?private 4096-byte payload block}")
[[ -f $payload && ! -L $payload && $(stat -c %s "$payload") == 4096 ]]
base=("$OUT_DIR"/p9-discovery.*)
[[ ${#base[@]} == 1 ]]
(cd "$base" && sha256sum -c --quiet SHA256SUMS)
w=$(mktemp -d "$OUT_DIR/p9-physical.XXXXXXXX")
echo "$w"
cp -a --reflink=auto "$base"/{src,obj} "$w/"
cd "$w"
ln -sfn "$w/src" obj/source
python3 -I - "$base" <<'PY'
import os, sys
from pathlib import Path
for path in [*Path('obj').rglob('*.cmd'), Path('obj/Makefile')]:
    if path.is_symlink():
        continue
    st = path.stat()
    old = path.read_bytes()
    new = old.replace(os.fsencode(sys.argv[1]), os.getcwdb())
    if old != new:
        path.write_bytes(new)
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
PY
core=src/drivers/ufs/core
cp "$REPO_ROOT"/tools/standalone/{write-window.h,ufs-bound.h,qualification-window.h} "$core/"
cp "$REPO_ROOT/kernel/phase9/physical-window.h" "$core/"
patch -s --batch --fuzz=0 -d src -p1 <"$REPO_ROOT/kernel/phase9/physical-confinement.patch"
grep -q 'berlna_physical_command(hba, cmd)' "$core/ufshcd.c"
grep -q 'berlna_physical_revoke();' "$core/ufshcd.c"
if grep -vE '^[[:space:]]*(/\*|\*|//)' "$REPO_ROOT/kernel/phase9/physical-window.h" |
        grep -Eq 'module_param|sysfs|debugfs|command.line|EXPORT_SYMBOL'; then
    die "physical activation interface present"
fi
python3 -I -B - "$REPO_ROOT" "$OUT_DIR" "$core" "$payload" <<'GEN'
import hashlib, sys
from pathlib import Path
repo, out, core, payload = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo / 'scripts/host'))
import phase9_target as t
guid = t.observation(t.pinned(out / 'milestone-boot24/acm.log', t.CAPTURE))
(core / 'target.h').write_text(
    'static const unsigned char expected_uuid[16] = {' +
    ','.join(map(str, guid)) + '};\n')
digest = hashlib.sha256(payload.read_bytes()).digest()
(core / 'physical-payload.h').write_text(
    '#define BERLNA_PHYSICAL_PAYLOAD_INIT {' +
    ','.join(map(str, digest)) + '}\n')
print('payload_sha256', digest.hex())
GEN
export ARCH=arm64 LLVM=1 KBUILD_BUILD_USER=berlna KBUILD_BUILD_HOST=offline
export KBUILD_BUILD_TIMESTAMP='2026-12-17 00:00:00 UTC'
make -C src O="$w/obj" -j"$(nproc)" Image >build.log 2>&1 ||
    { tail -30 build.log; exit 1; }
grep -E 'CC .*ufshcd\.o|CC .*sd\.o|Image$' build.log
cmp "$base/obj/.config" obj/.config
nm obj/drivers/ufs/core/ufshcd.o >window.syms
nm -u obj/drivers/ufs/core/ufshcd.o >window.undef
grep -q 'berlna_physical_window' window.syms
grep -q 'sha256_init' window.undef
cp obj/arch/arm64/boot/Image UNREVIEWED-Image
sha256sum UNREVIEWED-Image obj/drivers/ufs/core/ufshcd.o obj/drivers/scsi/sd.o obj/.config >SHA256SUMS
cat SHA256SUMS
echo "PASS unactivated physical confinement candidate compiled. No boot or device payload."
