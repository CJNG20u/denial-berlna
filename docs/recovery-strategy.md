# Recovery strategy for the first temporary boot

**Status: analysis only. NO-GO to execute.** This document compares two
recovery strategies and recommends one. It authorizes nothing: every flash,
boot or firmware change needs a separate, explicit owner approval.

## The two strategies

| | A — retain, keep 17-12 as emergency | B — upgrade to 17-12 first |
|---|---|---|
| Device build during the experiment | installed `T1RM33.1-110-17-8-2` | official `T1RMS33.1-110-17-12` |
| Bootloader | installed ABL `f3f80e80a08-240529` | package ABL `daf8cbfd1-240717` |
| AVB rollback / HAB security version | 34 | 37 (one-way) |
| Magisk root | kept | lost |
| Data | untouched | may be wiped (flashfile vs servicefile) |
| Recovery set for the running build | **partial**: the backup holds both slots of the boot chain, `boot_a` (Magisk), `boot_b` (stock 17-8), `vendor_boot`, `dtbo` and both vbmeta images; it lacks `super`, modem, DSP, Bluetooth, logo and a blankflash | **complete and verified** for 17-12 (Phase 4.6) |
| Captured ABL memory-map evidence | **valid** (from this loader) | **invalid until re-captured** |
| Bootloader/GPT flash before the trial | none | yes |

## Evidence that drives the comparison

- The chainload is RAM-only: `fastboot boot` writes no partition. A reset
  returns to Android unless something outside the image changed persistent
  state (firmware, PMIC, watchdog). [bootloader design](../bootloader/README.md)
- The private backup holds the **current Magisk-patched slot-A boot** and the
  **stock slot-B boot**, plus both slots of the boot chain and the boot/dtbo/
  vendor_boot/vbmeta images. The matcher confirms slot B is exact for
  `vbmeta_b`; slot A is exact only for the patched image. A can therefore
  restore the boot chain and the boot images, but not `super`, modem, DSP,
  Bluetooth or logo, and has no blankflash.
- The **exact stock slot-A `T1RM33.1-110-17-8-2` boot is not available**.
  `vbmeta_a` commits to size 54,415,360 B and
  `sha256(salt‖image) = 3ab78f08…`; no candidate matches (Phase 5A, §"Exact
  stock boot"). Without it, strategy A cannot rebuild the installed build from
  scratch.
- The official 17-12 package is complete, internally verified and signed with
  the same AVB key (Phase 4.6). It is a recovery target **for 17-12 only**.
- Flashing 17-12 raises the AVB rollback index 34 → 37 and the HAB security
  version 34 → 37. After that, 17-8-2 is blocked.
- There is **no verified blankflash**. A failed `gpt.bin`/`bootloader.img`
  flash is potentially unrecoverable in either strategy.
- HAB authentication of the package is **unverified offline** (no OEM root CA).

## Risk comparison

Risk is stated qualitatively; no numeric probability is claimed.

| Risk | A | B |
|---|---|---|
| Irreversible bootloader/GPT write **before** any Linux test | none | **high** — this is the single most dangerous operation in the project |
| Loss of the working Android build if that write fails | none | yes, no blankflash |
| User-data loss | none | possible |
| Root/Magisk loss | none | yes |
| Ability to return to the **exact current** state | yes, from the boot_a backup (patched) and untouched partitions | **no** — 17-8-2 is blocked by rollback |
| Recovery if the experiment itself needs a reflash | 17-12 package, accepted as an upgrade under pressure | 17-12 package, same build |
| Validity of the captured ABL memory map | **valid** | **stale**; must re-capture `/sys/firmware/fdt` and re-run the contract before the trial |
| Extra failure surface before the experiment | none | Software Fix on an unlocked, Magisk-patched device is untested |
| Time to a first Linux boot | immediate | after an upgrade, a data decision and re-characterisation |

## Recommendation

**Strategy A — retain the installed build and keep the 17-12 package as an
emergency upgrade.**

The dominant risk is not "which build would we restore" but "do not perform an
irreversible bootloader flash before it is needed". Strategy B front-loads the
most dangerous operation in the project, removes the exact-current return path,
and invalidates the ABL evidence that the chainload's safety case depends on.
Strategy A keeps a working Android, the root state and the verified memory-map
evidence, and still has a viable emergency path: if the device is ever
unrecoverable except by firmware, the verified 17-12 package can be applied
then, accepting the upgrade at that point.

Strategy B becomes reasonable only **after** a successful first boot, when the
goal shifts from "test the chainload" to "establish a clean, fully recoverable
baseline for Phase 5". That is a separate decision with its own approval,
re-capture and re-review.

## Exact stock boot recovery (Phase 5A)

`scripts/firmware/match_stock_image.py` tests any candidate against the salted
descriptor in an installed vbmeta. Results:

| Candidate | Against `vbmeta_a` (installed) | Against `vbmeta_b` (older slot) |
|---|---|---|
| official 17-12 `boot.img` | no | no |
| third-party 17-8 `boot.img` | no | no |
| captured `boot_a` (Magisk) | no | no |
| captured `boot_b` (stock 17-8) | no | **yes** |

The descriptor is a one-way commitment; no local transformation can produce
the missing image. The only remaining sources are a Motorola/Verizon OTA for
`T1RM33.1-110-17-8-2`, a factory package for that exact build, or an authorized
service flash. None is available offline. If one appears, it can be verified
with the same tool before it is trusted.

## What would change this recommendation

- The exact 17-8-2 stock `boot` (or a full 17-8-2 package) becoming available:
  it removes A's main weakness and makes A clearly preferable.
- A verified blankflash appearing: it lowers the cost of a failed bootloader
  flash in both strategies.
- The owner deciding that the device must end on 17-12 regardless: then B's
  cost is paid anyway, and doing it deliberately before the trial is
  defensible — but only with re-capture and a fresh review.

## Owner decision record

To leave this gate the owner must record, in writing:

1. **Strategy**: A (retain) or B (upgrade first), with the accepted consequences
   (one-way rollback, data, root, re-characterisation).
2. **Recovery target**: the 17-12 package is the emergency target; confirm the
   one-way upgrade is acceptable *if it is ever used*.
3. **First-boot artifact**: the exact private image and its SHA-256.
4. **One operation**: the single RAM-only boot attempt, on this device, with
   the abort and return plan in `first-boot-procedure.md`.
