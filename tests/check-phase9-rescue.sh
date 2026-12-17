#!/usr/bin/env bash
# Verify the independent storage-disabled escape image and captured backups.
# Never open a device. This cannot establish writable recovery.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
m=$OUT_DIR/milestone-boot17
cmp kernel/phase8/p8-g2.inputs "$m/p8-g2.inputs"
cmp "$m/REVIEW-RECORD" "$m/package/REVIEW-RECORD"
mapfile -t pins < <(awk 'NF==3 && !/^#/ {print ($1=="derived" ? $2 : $1) "=" $3}' "$m/p8-g2.inputs")
[[ ${#pins[@]} == 11 ]]
python3 -I -B scripts/host/review-record.py "$m/REVIEW-RECORD" \
    --allowed-signers "${P8_ALLOWED_SIGNERS:-$HOME/.ssh/denial-allowed-signers}" \
    --repo "$REPO_ROOT" "${pins[@]}"
(
    cd "$m"
    sha256sum -c --quiet SHA256SUMS
    sha256sum -c --quiet <<'PINS'
cfaf1cfd281dff0d36fa7af5dc9a89a271e53ac9d4c3c4edc12c7f852861e718  package/chainload-phase8-p8-g2-UNSAFE.img
82f33f2ed0bc48f6806364d82677ad73f3e8769f895aaff616aebeec295faae5  package/payload.itb
2048c9ef4136a3712bd2ada4dfee0c9d4b96e6b15cc018c10069aff96fdf168f  package/payload.dtb
6cea47662c27d42aebc5ae5f55af7039aacae7267b4b4586a6a668892a806e97  rootfs/rootfs.tar.gz
PINS
    for node in ufshc@1d84000 phy@1d87000; do
        [[ $(fdtget package/payload.dtb /soc@0/"$node" status) == disabled ]]
    done
)
python3 -I -B scripts/firmware/check_backup.py "$OUT_DIR/device-backup"
echo "PASS offline RAM escape kit only. No writable recovery verified."
