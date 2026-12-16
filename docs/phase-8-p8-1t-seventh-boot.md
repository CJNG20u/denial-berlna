# P8-1T · Seventh physical boot: packaging and procedure

**Next candidate:** [P8-1T revision 2](../reports/phase-8-p8-1t-r2-candidate.md),
unreviewed. It uses this procedure with the revision 2 U-Boot hashes given
there. The hashes in §2 and §3 below are the seventh boot's.

**Status: BOOTED ONCE 2026-12-16, FAILED. Do not boot this image again.**
Image `a220b2d0391824b6da961648f10cf13155d37207e4dd2e43d8b9d8ffcce3947b`
reached `SHELL-READY`, then the phone reset 6.25 s after the kernel started,
with no message, and returned to Android unchanged. See
[the seventh-boot report](../reports/phase-8-seventh-boot.md). The next trial
is a re-reviewed diagnostic variant (report §5), with its own signature and
written approval.
The trial itself is P8-1 of [the trial plan](phase-8-first-graphical-boot.md)
§3, run with the P8-1T image. This page gives the exact commands.

## 1. Prerequisite status

| # | Prerequisite | State |
|---|---|---|
| 1 | Kernel and DTBs | **Done.** Run `20261216T023300Z-60a2584eac9d-refgen` uses the verified 60a2584 Image and rebuilt DTBs with the refgen hold |
| 2 | Pins | **Done.** `kernel/phase8/p8-1t.inputs`. `validate` rc 0, deterministic |
| 3 | `package` can read the P8-1T pins | **Done (host), reviewed at 0c140a6.** `P8_VARIANT=p8-1t`. It writes to its own directory and never touches the sixth-boot P8-1 package. Tested by `tests/check-phase8-package-variant.sh` |
| 4 | Review record | **Done.** `$OUT_DIR/p8-1t-refgen-review` (decision `approved`, signer `owner`, the 11 draft digests unchanged) |
| 5 | Independent review of packet [§9, §10 and §11](../reports/phase-8-review-packet.md) | **Done (host).** Codex reviewed §9 and §11 at 0c140a6. Claude Code re-reviewed Codex's §10 refgen hold and the revised pins at cbdc312: [PASS](../reports/phase-8-p8-1t-refgen-rereview.md). The owner accepted this split on 2026-12-15 |
| 6 | Owner signature of the reviewed record | **Done.** Owner signed it on 2026-12-15. `ssh-keygen -Y verify` with signer `owner` and namespace `denial-berlna-p8-1-review`: Good signature |
| 7 | `package` | **Done (host), 2026-12-15.** rc 0. `sha256sum -c SHA256SUMS` OK for all three files. The verifier accepted the signed record. The P8-1 package is unchanged. See §2 |
| 8 | Owner recovery decision (RAM-only return path) and fresh read-only Android baseline | **Done 2026-12-16.** The owner accepted the RAM-only path. Baseline matched |
| 9 | Written approval of one `fastboot boot` of the exact image digest | **Used 2026-12-16** (OP-1 and OP-2). Result: [failed](../reports/phase-8-seventh-boot.md) |

## 2. Review, sign, package (host; reviewer and owner)

The reviewer checks packet §9–§11 and then edits a copy of the draft outside
the repository:
- `independent-review: approved`;
- `reviewer:` and `signer:` filled in;
- the `sha256` lines left exactly as they are.

The owner signs it with a key that is **not** usable from the agent's shell:

```sh
# $OUT_DIR/p8-1t-refgen-review is prepared; check its three header lines first
ssh-keygen -Y sign -f OWNER_KEY -n denial-berlna-p8-1-review "$OUT_DIR/p8-1t-refgen-review"
P8_VARIANT=p8-1t P8_ALLOWED_SIGNERS=/path/owner-allowed-signers \
  scripts/host/phase8-package.sh package 20261216T023300Z-60a2584eac9d-refgen "$OUT_DIR/p8-1t-refgen-review"
```

`package` prints `SHA256SUMS`. Then recheck it independently:

```sh
cd "$OUT_DIR/UNSAFE-chainload-phase8-p8-1t" && sha256sum -c SHA256SUMS
```

**Image:** `$OUT_DIR/UNSAFE-chainload-phase8-p8-1t/chainload-phase8-p8-1t-UNSAFE.img`.
**Verified** after `package` (rc 0) and `sha256sum -c SHA256SUMS` (rc 0):

| File | Bytes | SHA-256 |
|---|---|---|
| `chainload-phase8-p8-1t-UNSAFE.img` | 20,467,712 | `a220b2d0391824b6da961648f10cf13155d37207e4dd2e43d8b9d8ffcce3947b` |
| `payload.itb` | 19,540,209 | `f6712e5efd0fba5a913d704e7d20afc033e3176a7eac453b6914e169ee77bc65` (pin) |
| `payload.dtb` | 132,818 | `f2e26acee3f6beb49e32963ffec46a61c17bb873bc5cceb67772be13f732a048` (pin) |

The owner's approval must quote the image digest. `REVIEW-RECORD` in the
package directory is byte-identical to the signed record.

The FIT description and configuration name still read `berlna phase 8 P8-1`.
Changing them would change the pinned FIT. The variant is identified by the
hashes below.

## 3. Physical procedure (owner; each OP needs its own approval)

Terminal setup as in [first-boot-runbook.md](first-boot-runbook.md) §2:
- **First terminal:** the logger, with `--forward-stdin`, named `seventhboot-<UTC>.log`.
  **Type every phone command in this terminal.**
- **Second terminal:** `journalctl -k -f`.
- **Third terminal:** fastboot.

1. **Baseline (OP-4, read-only Android):** slot `_a`, vbmeta digest,
   `orange`/unlocked, battery ≥ 50 %, phone cool.
2. **OP-1:** bootloader via Volume Down + Power, then `fastboot devices`.
3. **OP-2:**
   `fastboot boot "$OUT_DIR/UNSAFE-chainload-phase8-p8-1t/chainload-phase8-p8-1t-UNSAFE.img"`.
   It must be the digest you approved. Do not retry on failure.
4. **U-Boot identity on the logger.** The hashes must be:
   - kernel-1 `1d1b9f45a042e835ede203215ad5b6c62e4c69030c4ffc617276bd2f57bca6f9`;
   - fdt-1 `f2e26acee3f6beb49e32963ffec46a61c17bb873bc5cceb67772be13f732a048`;
   - ramdisk-1 `490e072cda3184b7f05eb4a5b55d822be09e3269a2379bcdb749b41a7b081546`.

   Kernel `10a671c7…` means P8-1, the wrong image: return (§5 of the plan).
5. Wait for `SHELL-READY` (abort if no ACM within 60 s). **Expect the panel to
   change at boot.** MSM should now take it over from simpledrm on its own.
   The panel may blank, flicker once, or redraw the console. If it stays
   white, shows noise, or the ACM drops: hold Power.
6. **Read only** (plan §3 step 3):

   ```sh
   cat /sys/kernel/debug/devices_deferred ; ls /sys/bus/platform/drivers/qcom-refgen-regulator/
   dmesg | grep -iE 'msm|dpu|dsi|tianma|panel|simpledrm|drm|smmu|refgen' ; ls -l /dev/dri ; cat /sys/class/drm/card*-DSI-1/status
   for z in /sys/class/thermal/thermal_zone*; do echo "$(cat $z/type) $(cat $z/temp)"; done
   ```

   - **Continue** only if:
     - `ae94000.dsi` is not deferred;
     - `88e7000.regulator` is listed;
     - a DSI connector reports `connected`;
     - the zones `xo`, `quiet`, `sdm-skin` and `chg-skin` exist, each between 10240 and 40960;
     - every alarm zone reads `37000`.
   - **Otherwise:** save `dmesg` and return.
7. Note the time, then run `berlna-kms-test --seconds 20 --frames 300`.
   - Markers: `KMS-OPEN … driver=msm-kms`, `KMS-CONNECTOR … status=1`,
     `KMS-MODE … (kept, not changed)`, `KMS-SCANOUT`,
     `KMS-FLIP-OK frames=300`, `KMS-DONE`.
   - The pattern is on screen for about 2 s. Film it with a second device.
   - Expect a white border, red/green/blue/yellow corners, eight vertical
     bars and a black band moving down.
   - No `KMS-DONE` or `KMS-FAIL` within **45 s**, or the ACM lost: hold Power.
8. After the prompt returns, check that the panel shows the text console, then:
   - `dmesg | tail -60`;
   - the zone loop again;
   - `dmesg` in full, through the logger.
9. **OP-3, return:** `reboot -f`, or hold Power. Then OP-4 read-only
   verification (slot, vbmeta, battery).

Abort at any time on:
- heat at the back of the phone;
- any board zone at or above 45000;
- a self power-off (the 60000 trip: let it cool, then boot Android);
- repeated resets;
- any `/dev/block` device.

## 4. Success and what it does not show

**Success** means all of the following:
- every step-7 marker appears;
- the owner confirms the pattern on the panel;
- the console is restored after the test.

That is the first evidence for the takeover risks H1–H6.

**What it does not show:** a full restore, touch (P8-2) and the RAM root
(P8-3) remain separate, and full-restore recovery stays NO-GO.
