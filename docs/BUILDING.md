# Building and handoff (host-side only)

Read **AGENTS.md** first. Nothing in this document authorizes touching the phone.

## Layout

```
device/berlna/sm7325-motorola-berlna.dts   stage-1 mainline DTS (source of truth)
device/berlna/hardware-values.md           every board value ↔ downstream source line
kernel/configs/berlna-stage1.config        config fragment on top of defconfig+mobile+qcom
kernel/patches/*.patch                     applied to linux-perpetua (registers the DTB)
initramfs/init, initramfs/diag             BusyBox diagnostic userspace
scripts/sources.lock                       pinned upstream commits / tarball SHA-256
scripts/fetch-sources.sh                   fetch pins into ../denial-berlna-src
scripts/build-kernel.sh                    Image, Image.gz, DTB, config (+ config-fragment check)
scripts/build-initramfs.sh                 static BusyBox, reproducible cpio.gz
scripts/validate-build.sh                  dtc W=1, dt-schema, DTB asserts, initramfs safety, QEMU
scripts/package-boot.sh                    header-v3 boot/vendor_boot, INSPECTION ONLY (UNSAFE; superseded)
bootloader/                                U-Boot chainload: config fragment, env, patches, README
scripts/build-bootloader.sh                U-Boot (berlna + QEMU emulation variant), embeds the kernel DTB
scripts/package-chainload.sh               FIT payload + header-v3 boot.img (UNSAFE) / QEMU payloads
scripts/validate-chainload.sh              config policy, command allowlist, env, layout, memory, FIT, QEMU
scripts/host-shims/xxd                     `xxd -i` stand-in, used only if the host lacks xxd
scripts/analyze-firmware.sh                static stock-firmware analysis (AVB, DT vs ours, ABL); output outside Git
scripts/device-readonly-backup.sh          READ-ONLY ADB-root backup of boot/bootloader partitions (owner approval flag required)
scripts/verify-device-backup.sh            host-only verification/analysis of that backup
scripts/firmware/                          parse-only helpers: avb_verify, moto_unpack, dt_compare, dtnodes
tests/                                     check-dtb, check-reserved-memory, check-initramfs-safety,
                                           qemu-initramfs, qemu-chainload, privacy-scan
.github/workflows/build.yml                CI: privacy → build → validate → U-Boot → package → chainload validation; logs only
```

Outside the repository (never committed): `../denial-berlna-src` (sources, tools) and
`../denial-berlna-out` (kbuild tree, artifacts, logs).

## Host requirements

clang/LLVM ≥ 19, `lld`, `bc`, `flex`, `bison`, `dtc`, `cpio`, `mkbootimg`/`unpack_bootimg`,
`aarch64-linux-gnu-gcc` + glibc (BusyBox, U-Boot), host `gcc` (U-Boot tools), `qemu-system-aarch64`, `qemu-aarch64` (or `qemu-aarch64-static`) on non-AArch64 hosts,
python3 + venv with `dtschema`. U-Boot host tools also want OpenSSL, GnuTLS and libuuid headers (present on this host).

Without root, official Arch packages can be fetched with `pacman -Sp`, verified with
`gpgv --keyring /etc/pacman.d/gnupg/pubring.gpg pkg.sig pkg`, and extracted to
`../denial-berlna-src/tools/root`. `scripts/lib.sh` picks that prefix up automatically.

## Build

```sh
scripts/fetch-sources.sh                       # linux-perpetua, busybox, u-boot @ pinned versions
scripts/build-kernel.sh                        # JOBS=N optional
scripts/build-initramfs.sh
DTSCHEMA_VENV=../denial-berlna-src/.venv scripts/validate-build.sh
scripts/build-bootloader.sh                    # needs the kernel DTB (embedded as U-Boot's control DT)
scripts/package-chainload.sh --qemu-test
scripts/package-chainload.sh --i-understand-this-is-unsafe   # inspection only
scripts/validate-chainload.sh
scripts/analyze-firmware.sh '<extracted firmware dir>' [<private getprop capture>]   # optional, needs firmware
tests/privacy-scan.sh --staged                 # before every commit
```

## Handoff checklist for the next agent (e.g. Codex)

1. Re-run the build above and compare the SHA-256 values with `reports/phase-3.5-firmware-analysis.md`.
   The initramfs is reproducible bit-for-bit. The kernel Image should be too, given the same toolchain, `SOURCE_DATE_EPOCH`, and build user/host.
2. Independently review `device/berlna/hardware-values.md` against the downstream sources (`scripts/fetch-sources.sh --all`).
3. Triage `../denial-berlna-out/logs/dtbs-check-findings.txt`.
4. Review `bootloader/` (patches 0001/0002, config policy, env) and `docs/stage1-audit.md`. Work the open
   blockers in `docs/boot-blockers.md` (P4 firmware, P6 ABL behaviour, P7 hangs).
5. Next DTS increments, each behind review: UFS read-only probe (reset GPIO 175 per dubai; verify for berlna),
   pmic_glink + ADSP (USB-C role, battery), then GPU, display (NT36672E 1080×2460 variant + PM7325B WLED/LCDB), SPI touch.
6. Never add proprietary firmware or device dumps to the repo. Never run fastboot/adb write operations.
   Any device step needs the human owner's per-operation approval, after independent review.
