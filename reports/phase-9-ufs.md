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
