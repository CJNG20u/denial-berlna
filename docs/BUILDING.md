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
scripts/package-boot.sh                    header-v3 boot/vendor_boot, INSPECTION ONLY (UNSAFE)
tests/                                     check-dtb, check-initramfs-safety, qemu, privacy-scan
.github/workflows/build.yml                CI: privacy → build → validate → package; logs only
```

Outside the repository (never committed): `../denial-berlna-src` (sources, tools) and
`../denial-berlna-out` (kbuild tree, artifacts, logs).

## Host requirements

clang/LLVM ≥ 19, `lld`, `bc`, `flex`, `bison`, `dtc`, `cpio`, `mkbootimg`/`unpack_bootimg`,
`aarch64-linux-gnu-gcc` + glibc (BusyBox), `qemu-system-aarch64`, python3 + venv with `dtschema`.

Without root, official Arch packages can be fetched with `pacman -Sp`, verified with
`gpgv --keyring /etc/pacman.d/gnupg/pubring.gpg pkg.sig pkg`, and extracted to
`../denial-berlna-src/tools/root`. `scripts/lib.sh` picks that prefix up automatically.

## Build

```sh
scripts/fetch-sources.sh                       # linux-perpetua @ pinned SHA + busybox tarball
scripts/build-kernel.sh                        # JOBS=N optional
scripts/build-initramfs.sh
DTSCHEMA_VENV=../denial-berlna-src/.venv scripts/validate-build.sh
scripts/package-boot.sh --i-understand-this-is-unsafe   # optional, inspection only
tests/privacy-scan.sh --staged                 # before every commit
```

## Handoff checklist for the next agent (e.g. Codex)

1. Re-run the build above and compare the SHA-256 values with `reports/build-report.md`.
   The initramfs is reproducible bit-for-bit. The kernel Image should be too, given the same toolchain, `SOURCE_DATE_EPOCH`, and build user/host.
2. Independently review `device/berlna/hardware-values.md` against the downstream sources (`scripts/fetch-sources.sh --all`).
3. Triage `../denial-berlna-out/logs/dtbs-check-findings.txt`.
4. Work the blockers in `docs/boot-blockers.md`, starting with P1. The DTB can't reach the kernel without writing `vendor_boot`;
   evaluate U-Boot chain-loading for SM7325.
5. Next DTS increments, each behind review: UFS read-only probe (reset GPIO 175 per dubai; verify for berlna),
   pmic_glink + ADSP (USB-C role, battery), then GPU, display (NT36672E 1080×2460 variant + PM7325B WLED/LCDB), SPI touch.
6. Never add proprietary firmware or device dumps to the repo. Never run fastboot/adb write operations.
   Any device step needs the human owner's per-operation approval, after independent review.
