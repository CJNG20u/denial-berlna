# Phase 5B preflight — final verification before the first boot

Baseline: `7dfa1b8` (Phase 5A, CI green). **No flash, firmware upgrade, reboot,
slot change, partition write, `fastboot boot` or Motorola Rescue was executed.**
The only device interaction was the owner-approved read-only ADB set in §3.

## 1. Phase 5A review

- Strategy: **A** — retain `T1RM33.1-110-17-8-2`, keep the verified 17-12
  package as an emergency upgrade ([strategy](../docs/recovery-strategy.md)).
- The diagnostic image needs only USB peripheral and DRAM; display, GPU, touch,
  Wi-Fi and internal storage are absent by DT and config.
- Three hazards were removed in Phase 5A: gadget mass-storage, `/dev/mem`,
  `dd`/`devmem`/`devkmem`.
- First-boot gate: [checklist](../docs/first-boot-checklist.md). Procedure:
  [first boot](../docs/first-boot-procedure.md). Monitoring:
  [host monitoring](../docs/host-monitoring.md).

## 2. Read-only ADB verification (owner-approved, executed)

The owner approved the exact set in the request; it contains no root, remount,
install, settings change, reboot or fastboot operation. The device serial was
filtered out of the `adb devices` output and is not recorded.

| Check | Result |
|---|---|
| Connection | one device, state `device`, `usb:1-2`, transport 3 |
| Model / device / SKU | `motorola edge (2021)` / `berlna` / `XT2141-2` |
| Platform | `lahaina` (SM7325 / yupik) |
| Build | `T1RM33.1-110-17-8-2`, incremental `bc18e6-311a5`, Android 13 |
| Security patch | `2024-05-01` |
| Bootloader state | `ro.boot.verifiedbootstate=orange`, `ro.boot.flash.locked=0` (unlocked) |
| Active slot | `_a` |
| vbmeta digest / size | `46f5fed8…5f0f` / `6720` |
| HAB | product `berlna`, CID `50`, security version `34` |
| Battery | 99 %, status charging, health good, 26.0 °C, AC powered |
| Magisk | `com.topjohnwu.magisk` installed |

**Strong boot-chain check:** the runtime `ro.boot.vbmeta.digest` and size match
the private backup's `vbmeta_a` + `vbmeta_system_a` chain exactly
(`sha256` over the two vbmeta structs = `46f5fed8…5f0f`, 6720 bytes). The backup
therefore describes the chain the device is actually running.

`/proc/cmdline` is not readable by the `shell` user (SELinux), so the filtered
cmdline command returned "Permission denied". The same facts were obtained from
the read-only `ro.boot.hab.*` properties.

## 3. Diagnostic image identity and provenance

Artifacts from the reviewed commit, built with `SOURCE_DATE_EPOCH=1765584000`:

| Artifact | Size (bytes) | SHA-256 |
|---|---:|---|
| `chainload-boot-UNSAFE.img` | 19,456,000 | `64d010b5e37475fc947241502dc95a4d89d6b8e0e07fa23de88dcb1cdb264f38` |
| `payload.itb` (FIT) | 18,529,200 | `945fd83a42645969809ac8cbf11a21043800ecc19acd8b323fb438057b00da48` |
| `u-boot-berlna.bin` | 920,371 | `ee646469ad4d5aacd19379e0ae41c429384d65c9779f3e4fea40a363d08c7186` |
| `Image` | 47,155,712 | `ec121c109d5ca37f604ff5e3ae2353f4ce64ede006dacc52db72b8f501c07cfc` |
| `Image.gz` | — | `1aaedd984c36f8201ee4a308234c24cfd00e7f30a1e342015d5da90d5c971531` |
| `sm7325-motorola-berlna.dtb` | — | `8a69701caaf788024df12efc0574e23ab25c858d4ae450daf1773d99f535c3cf` |
| `initramfs-berlna-stage1.cpio.gz` | 1,112,676 | `b0633f481e8bb1e92029f7e8f5393689545f957254d43aaaeae973606adaf233` |

**Superseded by Phase 5C.** The independent review found that the diagnostic
markers never reached the ACM tty on hardware (no kernel console). The init was
fixed to replay them on enumeration and the image was rebuilt; the current hash
is `ed6300fd…bbba` in
[the Phase 5C report](phase-5c-final-review.md). The hashes above are the
artifacts this phase verified.

U-Boot `v2026.10` @ `5508406582f6f7120dce0c4b3059819a41788db2`; kernel
`7.3.7-berlna-stage1` from `linux-perpetua` @
`0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`; BusyBox 1.37.0. The earlier local
builds recorded `repo_sha=…-dirty` because documentation and host tooling were
untracked at the time; the build inputs were identical. Reproducibility is
checked in §3.1.

### 3.1 Reproducibility

Two independent builds were compared: the artifact above and a second full
build into a different output directory (`denial-berlna-out-repro`).

| Artifact | Result |
|---|---|
| initramfs | **bit-identical** |
| board DTB | **bit-identical** |
| U-Boot binary | **bit-identical** |
| kernel `Image` / `Image.gz` | **60 bytes differ** |
| FIT / chainload image | differ only through the kernel |

The 60 bytes are three GNU build-ID notes: two copies of the vDSO build ID and
the kernel's own build ID. The cause is the build directory path: the vDSO
objects keep DWARF with `DW_AT_comp_dir` set to `…/denial-berlna-out/kbuild`
versus `…/denial-berlna-out-repro/kbuild`, the vDSO link's `--build-id=sha1`
hashes the unstripped output, and the kernel's build ID then follows. Nothing
else in the image differs.

Consequence: the image is **reproducible only when the build directory (and
toolchain) are identical**; a different path changes those 20-byte notes. The
artifact is therefore identified by SHA-256, and a rebuild in the same
directory is compared in §3.2. The proper fix, for a later phase, is to add
`-fdebug-prefix-map` for the build directory so cross-path builds are
bit-identical; it is not a safety issue for a locally built, hash-pinned
artifact.

### 3.2 Same-path rebuild

A full rebuild into the **same** output directory, from the committed tree,
produced:

| Artifact | Before | After |
|---|---|---|
| `Image` | `ec121c10…07cfc` | `ec121c10…07cfc` |
| `payload.itb` | `945fd83a…0da48` | `945fd83a…0da48` |
| `chainload-boot-UNSAFE.img` | `64d010b5…4f38` | `64d010b5…4f38` |

**Reproducible in place.** The rebuild's `build-info` records the clean commit
`70ff3e2` (Phase 5B), and the artifact hashes are unchanged. Together with
§3.1 this gives a precise statement: identical inputs, path and toolchain
produce a bit-identical image; only a different build path changes the
build-ID notes.

## 4. Storage, raw memory and dangerous functions

| Control | State |
|---|---|
| Kernel storage drivers | `SCSI_UFSHCD`, `MMC`, `USB_STORAGE`, `USB_UAS`, `BLK_DEV_NVME` not set |
| USB gadget mass storage | `USB_CONFIGFS_MASS_STORAGE` not set |
| Raw memory | `DEVMEM` not set (no `/dev/mem`) |
| Initramfs applets | `dd`, `devmem`, `devkmem`, `mkfs*`, `fdisk`, flash tools, network daemons absent |
| Device tree | `ufshc`, both `mmc`, USB2 host, GPU, display `disabled`; only USB3 peripheral `okay`; watchdog `reserved` |
| U-Boot | no storage/network/flash command in the built command table; `ENV_IS_NOWHERE`; env uses RAM operations only |
| Initramfs scripts | never mount a block device, never reboot; pstore read-only; only pseudo-filesystems |

The storage gate and the initramfs safety test both pass on the final build.

## 5. USB ACM implementation and host monitoring

- Kernel: `USB_GADGET`, `USB_CONFIGFS`, `USB_CONFIGFS_ACM`, `USB_DWC3`,
  `USB_DWC3_QCOM`, `PHY_QCOM_USB_SNPS_FEMTO_V2`, `CONFIGFS_FS`.
- DT: `usb@a600000` `dr_mode = peripheral`, `maximum-speed = high-speed`,
  `phys = <phy@88e3000>`; that PHY is `okay`.
- `dwc3-qcom` forces the VBUS override for peripheral mode
  (`UTMI_OTG_VBUS_VALID | SW_SESSVLD_SEL`), so enumeration does not depend on
  the unported charger/typec stack.
- Identities: U-Boot `18d1:4ee0`; Linux `1d6b:0104`, strings `denial-berlna` /
  `berlna stage-1 diagnostics` / serial `berlna-diag`.
- Host: `cdc_acm`, user in `dialout`, ModemManager inactive on this host, no
  other reader. `scripts/host/acm-log.py` timestamps and records the session,
  follows the handover with `--reconnect`, and refuses to write in the repo.
  Its PTY test passes.

## 6. Forced-restart procedure

Verizon's device page for the MOTOROLA EDGE 5G UW documents, for an unresponsive
device, holding the Power button until the device power-cycles (about 30 s).
Motorola's generic support page says 10–20 s. Both are **documentation, not
measurements on this unit**. The procedure uses the Verizon wording, with
Power + Volume Up as the menu path when the device is responsive.
[Verizon](https://www.verizon.com/support/knowledge-base-239782/) ·
[Motorola](https://en-us.support.motorola.com/app/answers/detail/a_id/166967)

## 7. Recovery firmware and backups

| Item | Result |
|---|---|
| Official 17-12 package | re-audited offline: all checks PASS; status `UNVERIFIED` only for HAB authentication (no OEM root CA) |
| Package unchanged | every SHA-256 matches the Phase 4.6 record |
| Device backup | 39 files match capture sizes and both SHA-256 records |
| Active vbmeta chain | matches the device's runtime digest exactly (§2) |
| Exact stock 17-8-2 boot | still missing; no candidate matches `vbmeta_a` (Phase 5A) |
| Blankflash | none verified |

## 8. Recovery blockers (unchanged)

1. No verified blankflash; a failed `gpt`/`bootloader` flash remains
   potentially unrecoverable.
2. The exact installed-build stock `boot` is unavailable.
3. Using the 17-12 package is a one-way rollback move (34 → 37) and may wipe
   data.
4. HAB authentication cannot be established offline; AVB consistency is not
   independent OEM trust.
5. Software Fix behaviour on this unlocked, Magisk-patched unit is untested.
6. The installed ABL differs from the 17-12 ABL, so after any upgrade the
   memory-map evidence must be re-captured.

Owner risk acceptance does not change any of these; it is a decision, not
evidence.

## 9. Proposed operation (human review only)

**Not authorized, not executed.** The single proposed operation is a RAM-only
boot of the private image:

```
fastboot boot <private>/UNSAFE-chainload/chainload-boot-UNSAFE.img
```

with SHA-256 `64d010b5…4f38`. Nothing is flashed. Milestones, design timeouts
and abort conditions are in [the procedure](../docs/first-boot-procedure.md):

- image accepted within seconds; rejection → stop, no retry;
- U-Boot console within 60 s; a chainload failure waits 300 s and then resets;
- Linux `KERNEL-OK` and USB `1d6b:0104` within 30 s of handover;
- `USB-CONFIGURED` within 120 s; `SHELL-READY`, `DIAG-SUMMARY`;
- abort on rejection, silence past the windows, wrong USB identity, repeated
  resets, heat, or any block device appearing;
- return: U-Boot inactivity reset, Linux shutdown, or the documented forced
  restart.

## 10. GO/NO-GO

| Decision | Status |
|---|---|
| Phase 5B host preflight | **GO** |
| Device identity, build, slot, unlock, boot-chain match | **Verified** (read-only ADB, §2) |
| Diagnostic image identity and safety | **Verified** for the artifacts above |
| Recovery readiness | **NO-GO to execute** (blockers §8) |
| First temporary boot | **NO-GO pending written owner authorization** of the exact image and operation |
| Phase 5 hardware bring-up | **NO-GO** |

## Owner decisions required

1. Confirm strategy **A** (retain 17-8-2, 17-12 as emergency) remains the plan.
2. Approve the exact image by SHA-256 `64d010b5…4f38` (rebuilt in place from
   commit `70ff3e2`, hash unchanged).
3. Confirm the forced-restart method (Power held ~30 s) and that the owner will
   perform it.
4. Confirm the battery threshold (currently 99 %) and the host monitoring setup
   (ModemManager off, private log path).
5. Authorize, in writing, **one** RAM-only boot with the abort plan above.
