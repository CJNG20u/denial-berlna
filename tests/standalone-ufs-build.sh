#!/usr/bin/env bash
# Private incremental copy of the r6 kernel for QEMU PCI UFS only.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
base=("$OUT_DIR"/p9-discovery.*)
[[ ${#base[@]} == 1 ]]
(cd "$base" && sha256sum -c --quiet SHA256SUMS)
w=$(mktemp -d "$OUT_DIR/ufs-guest.XXXXXXXX")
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
cp "$REPO_ROOT"/{tools/standalone/write-window.h,tests/standalone-ufs.h} "$core/"
if [[ ${1:-} == --bound ]]; then
    cp "$REPO_ROOT/tests/standalone-bound.h" "$core/standalone-ufs.h"
    cp "$REPO_ROOT/tools/standalone/"{ufs-bound.h,qualification-window.h} "$core/"
    python3 -I -B - "$REPO_ROOT" "$OUT_DIR" "$core" <<'GUID'
import hashlib, sys
from pathlib import Path
repo,out,core = map(Path,sys.argv[1:])
sys.path.insert(0,str(repo/'scripts/host'))
import phase9_target as t
guid = t.observation(t.pinned(out/'milestone-boot24/acm.log',t.CAPTURE))
(core/'target.h').write_text('static const unsigned char expected_uuid[16] = {' +
                            ','.join(map(str,guid))+'};\n')
digest = hashlib.sha256(bytes(range(256)) * 16).digest()
(core/'window-payload.h').write_text(
    'static const u8 expected_payload[32] = {' +
    ','.join(map(str,digest)) + '};\n')
GUID
fi
sed -i '/^#include "discovery.h"/a #include "standalone-ufs.h"
s/if (!berlna_discovery_cdb(/if (!trial_command(hba, cmd) \&\& !berlna_discovery_cdb(/
 /static int ufshcd_host_reset_and_restore(struct ufs_hba \*hba)$/,+1 { /^{/a\	test_revoke();
}' "$core/ufshcd.c"
grep -q 'test_revoke();' "$core/ufshcd.c"
# Expose only emulated disks to adversarial requests. Leave platform disks RO.
sed -i '/^#include <linux\/module.h>/a #include <linux/pci.h>
/Discovery-only build/i\	struct device *p = sdkp->device->host->shost_gendev.parent;\n	if (p \&\& dev_is_pci(p) \&\& to_pci_dev(p)->vendor == PCI_VENDOR_ID_REDHAT \&\& to_pci_dev(p)->device == 0x13) {\n		sdkp->write_prot = 0;\n		set_disk_ro(sdkp->disk, 0);\n		return;\n	}
' src/drivers/scsi/sd.c
grep -q 'include <linux/pci.h>' src/drivers/scsi/sd.c
if [[ ${1:-} == --bound ]]; then
    # Only virtual LU 4 may advertise a writable disk or write cache.
    sed -i 's/if (p && dev_is_pci(p)/if (sdkp->device->lun == 4 \&\& p \&\& dev_is_pci(p)/' src/drivers/scsi/sd.c
fi
export ARCH=arm64 LLVM=1 KBUILD_BUILD_USER=berlna KBUILD_BUILD_HOST=offline
export KBUILD_BUILD_TIMESTAMP='2026-12-17 00:00:00 UTC'
make -C src O="$w/obj" -j8 Image >build.log 2>&1 || { tail -25 build.log; exit 1; }
grep -E 'CC .*ufshcd.o|CC .*sd.o|Image$' build.log
cmp "$base/obj/.config" obj/.config
sha256sum obj/arch/arm64/boot/Image obj/drivers/ufs/host/ufshcd-pci.ko >SHA256SUMS
