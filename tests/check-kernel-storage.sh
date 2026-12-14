#!/usr/bin/env bash
# Check the effective config, including options selected by other fragments.
# DEVMEM is included: raw MMIO access from a diagnostic root shell can reach
# persistent hardware state even though it is not a block driver.
set -euo pipefail
config=${1:?path to effective kernel .config}
awk '
BEGIN {
    split("SCSI_UFSHCD SCSI_UFS_QCOM MMC USB_STORAGE USB_UAS USB_CONFIGFS_MASS_STORAGE DEVMEM BLK_DEV_NVME QCOM_RMTFS_MEM NVMEM_SPMI_SDAM NVMEM_REBOOT_MODE NVMEM_QCOM_QFPROM PSTORE_BLK RTC_SYSTOHC", deny, " ")
    for (i in deny) forbidden["CONFIG_" deny[i]] = 1
}
{
    split($0, entry, "=")
    if (entry[1] in forbidden && entry[2] ~ /^[ym]$/) {
        print "FAIL enabled storage or persistent-state option: " $0
        failed = 1
    }
    if ($0 == "CONFIG_ARM64=y") arm64 = 1
}
END {
    if (!arm64) print "FAIL missing the ARM64 kernel configuration"
    exit (failed || !arm64)
}' "$config"
