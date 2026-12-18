# scripts/

Build and validation scripts are host-only by default. Device-modifying scripts
are **forbidden** until approved (see AGENTS.md); `scripts/lib.sh` refuses known
device operations.

| Script | Purpose |
|---|---|
| `firmware/memory_contract.py` | Fail-closed ABL/U-Boot/Linux memory placement verifier. See `docs/abl-memory-contract.md`. |
| `firmware/check_backup.py`, `firmware/avb_verify.py` | Offline backup inventory and AVB descriptor checks. |
| `firmware/audit_recovery_package.py` | Offline audit of a Motorola Software Fix package: manifest, AVB, GPT, boot chain, super hashtrees. See `reports/phase-4.6-progress.md`. |
| `firmware/match_stock_image.py` | Test candidate images against an installed vbmeta hash descriptor (exact-stock recovery evidence). |
| `build-bootloader.sh`, `package-chainload.sh`, `validate-chainload.sh` | Build, package and validate the RAM-only U-Boot chainload. |
| `validate-build.sh` | DTB, initramfs and QEMU checks for the kernel build. |
| `host/acm-log.py` | Host-side timestamped logger for the USB ACM diagnostic console (read-only). |
| `host/phase9-package-r5.sh` | Fail-closed host-only packager for the reviewed, owner-signed Phase 9 r5 RAM diagnostic; it cannot authorize a boot. |
| `host/phase9-package-r6.sh` | Pending-review, fail-closed host-only packager for the r6 RAM diagnostic; it requires committed review/report/record pins and cannot authorize a boot. |
| `host/phase9-review-pins.py` | Require exact committed source, review-report and owner-record pins before Phase 9 packaging. |
| `host/phase9-inputs-r6.sh`, `host/phase9-repack-r6.sh` | Host-only r6 inspector/initramfs and FIT candidate preparation; reuse the pinned r5 DTBs/cmdline and r2 kernel, with no Android wrapper or device access. |
| `host/phonewave-berlna-boot.sh` | Host-only adapted Phonewave early-userspace/boot-tail candidate on the reviewed r6 chainloader; no device operation or boot authorization. |
| `host/phonewave_monitor.py` | Stage the pinned #24 monitor adapted for Phonewave rescue markers, expected ext4 probe and monitored return. |
| `host/phonewave_install_run.py` | Manual host-side proxy/monitor for the final Phonewave installer: validates the release, serves the authenticated stream, configures only the USB NCM host address, reports progress and thermal telemetry, verifies completion and preserves private logs. It never invokes adb/fastboot or writes the phone. |

Tests live in `tests/`; `tests/check-phonewave-bootimg.py` checks the version 3
wrapper and appended erofs tail, `tests/test-phonewave-monitor.py` exercises the
Phonewave monitor PTY/replay refusals, `tests/test-memory-contract.py` covers the placement
contract, `tests/test-recovery-audit.py` the package audit parsers,
`tests/test-stock-image.py` the stock-image matcher,
`tests/test-berlna-diag.py` the Phase 5F beacon state/band geometry and
`tests/phase4-regressions.py` the other release gates.

Read-only data collection commands are listed in `docs/hardware-audit.md` §8. Store output outside the repo.

## Privacy check before every commit

```sh
git diff --cached | grep -nEi \
  '\b[0-9]{15}\b|imei|meid|serialno|serial_number|([0-9a-f]{2}:){5}[0-9a-f]{2}|BEGIN .*PRIVATE KEY|/home/[a-z]' \
  && echo "REVIEW THE MATCHES ABOVE BEFORE COMMITTING"
```

Also check that the device's actual serial string doesn't appear anywhere: `git grep -n "<serial>"`, run locally
without saving the serial in any file.
