# Standalone installation · UFS investigation

**Verified offline** at 4ca714a. The signed G2 input list pins the private
live ABL FDT (e7a1b574…). Inspect its two storage nodes and resolve the
supply phandles against regulator names. Ordinary dtc decoding rejects
unrelated Motorola property names under chosen. Used forced text decoding
only for inspection, never as build input.

```sh
source scripts/lib.sh
dtc -f -qqq -I dtb -O dts "$OUT_DIR/device-backup/images/live-abl-fdt.dtb" |
  sed -n -e '/@1d84000 {/,/^\t\t};/p' -e '/@1d87000 {/,/^\t\t};/p' |
  grep -E 'supply|reset-gpios|status'
```

| Stock berlna consumer | Provider |
|---|---|
| 1d84000 reset | TLMM 175 active low |
| VCC | PM7325 L7 |
| VCCQ and reference clock supply | PM7325 L9 |
| HBA | GCC UFS PHY GDSC |
| 1d87000 analog PHY | PM8350C L10 |
| PHY PLL | PM7325 L6 |

**Verified** in [Perpetua](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
branch `perpetua/v7.3`, commit `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`.
The ARM64 Qualcomm sm7325.dtsi includes kodiak.dtsi. Lines 2473 and 2561
define the two-lane SC7280-compatible host and PHY. Keep those bindings.
The dubai board uses RPMh votes for its PHY. Its board wiring cannot
establish the correct votes for berlna.

**Verified** in drivers/ufs/core/ufshcd.c:8482 and 9561. Initialization
can issue WRITE_ATTR for active ICC after reading the power descriptor.
This configures device power. It is distinct from a sector write. Even
without mounting filesystems, calling probe wholly read-only is unjustified.

## Proposed sequence

1. Resolve PHY votes, supply constraints, reset and clock ownership against
   the exact G2 DTB. Build a separate host-only variant. Keep existing
   storage-negative checks and both RAM fallback packages intact.
2. Audit UFS management requests, SCSI passthrough, block write and discard
   paths. Test refusal with emulated media. Require independent review and
   fresh authorization before any physical storage probe. First compare
   LUN sizes and GPT identities to backups without mounting or repair.
3. **Inaccessible** today — verified rescue after loss of the boot chain,
   device-specific backups and an exercised persistent-root rollback.
   Close recovery gaps before writes. Prove rescue can boot without a
   working installed root. Never select the older Android slot B.
4. **Assumption** — existing userdata may accommodate Linux without GPT
   edits. Verify geometry, encryption implications and owner data disposition.
   Test persistent root under temporary boot before independent cold boot.
   Stage versioned kernels and matching modules with a known-good fallback.
   Verify interrupted update recovery offline. Every permanent operation
   needs its own reviewed artifact, target and written approval.

## Discovery experiment after boot #17

**Verified offline** against 664244b plus the Phase 9 changes in this
commit. No UFS kernel image was linked or packaged. No phone was accessed.

- `tests/check-phase9-ufs.sh` recompiles the unmodified G2 board to its
  e336d9e4… hash before testing the isolated host and PHY. All four
  supplies resolve and reset uses TLMM line 175 active low. The first
  test used stock's pinctrl node address. Perpetua uses pinctrl@f100000
  (kodiak.dtsi:5844), now checked by phandle.
- Stock PM7325 L7/L9 init values 0x2d0b40 and 0x124f80 give 2952000 and
  1200000 µV. The former falls exactly on the 8 mV PLDO grid
  (drivers/regulator/qcom-rpmh-regulator.c:908,1811). Reuse G2's
  existing L10C and L6B for PHY and PLL. The two stock PHY loads,
  97500 and 18400 µA, match sc7280_ufsphy_vreg_l in
  drivers/phy/qualcomm/phy-qcom-qmp-ufs.c. **Assumption** — these
  constraints suffice during takeover. Verify reference-clock supply
  ownership, shared display votes, power transitions and reset timing.
- `tests/check-phase9-objects.sh` uses a pristine git archive of the
  Perpetua pin above and the r2 config (SHA-256 252fd684…).
  The unmodified objects compiled, then the discovery variant compiled.
  The ordinary Phase 8 storage gate remains unchanged. The zero-context
  patch is tied to these exact sources and applied only in scratch.
- `kernel/phase9/discovery.patch` keeps SCSI disks read-only on
  revalidation and rejects unlisted commands before DMA mapping.
  Only test-unit-ready without data and a narrow set of data-in
  operations pass. All outbound and bidirectional transfers fail.
  The management path permits NOP, descriptor/attribute/flag reads
  and SET_FLAG for fDeviceInit with zero index and selector.
  Build assertions exclude BSG, SG and RPMB. The pinned raw UPIU and
  advanced RPMB handler callers are in ufs_bsg.c. The discovery config
  also excludes kexec, /dev/mem and UFS inline crypto.
- `tests/phase9-discovery.c` covers 256 opcodes × 256 second bytes ×
  lengths 0–32, plus query opcode and ID pairs. It tests predicates,
  not a real SCSI transport. WRITE_ATTR rejection includes the active
  ICC request, reference clock changes and time updates. The stock
  driver's write-boost and power-management paths may fail or retry.
  **Inaccessible** — behavior through suspend, reset and recovery,
  controller side effects and whether enumeration completes under these
  restrictions. Device initialization is itself a state transition.
  No claim of a side-effect-free phone probe.

## Storage boundary and emergency options

**Verified offline** with `python3 -I tests/test-phase9-layout.py` and
the private device-backup/partitions.txt. The captured inventory has six
LUNs and 77 partitions. The comparator checks the reference hash and
compares per-LUN tuples of capacity, partition index, name and length.
Three positive and ten negative fixtures passed. Linux disk letters may
change. A captured label alone cannot identify a writable target.

**Proposal** — repurpose only the existing 237371371520-byte userdata
partition for Linux system releases and home data. No Android dual boot.
Exclude the other 76 partitions from the filesystem installer, including
super, metadata, persist, prodpersist, modemst1/2, fsg_a/b, fsc, frp,
devinfo, cid, utags and both boot chains. Never rewrite the GPT as part
of this plan. Any independent boot change is a separate operation.
The inventory lacks offsets and GUIDs. Require live geometry, primary
and backup GPT validation, non-overlap and an independently checked
target identity before write tooling. Losing Android userdata also
affects recovery even if the remaining partitions are intact.

**Verified** by `tests/check-phase9-rescue.sh` — the offline rescue kit
matches the boot #17 image, root, FIT, DTB, owner signature and 11 pins.
Both UFS nodes are disabled. All 39 captured boot-chain/FDT files
match both manifests. This is a storage-independent diagnostic entry
point while the bootloader and USB work. It cannot repair Linux storage.

**Inaccessible** — device-specific data backups, a proven writable
rescue environment and a recovery path after bootloader loss. Before
installation, independently review a narrowly scoped media reader,
obtain fresh owner approval, preserve essential data privately with
encryption and verify the backup. Exercise a recovery boot with the
installed root unavailable and a previous-release restore on test media.
Keep active-slot firmware intact. No switch to the older chain.
See [installation tests](phase-9-install.md) and
[recovery readiness](../docs/recovery-readiness.md).
