# Phase 6E.1 · NT36675 lifecycle maintenance

**Verified scope** — Local source and host tests for berlna on repository base
`f789cf0f9cdd06cbb2534c49d1f89e676b3abb60`. The starting changes were
untracked. This report covers the completed patch stack in the commit containing
this report. See the [6D/6E self-audit](phase-6de-audit.md) for finding IDs.
Those findings come from Claude Code's self-audit of its own 6D/6E work, not
from an independent or DeepSeek review. Codex implemented the fixes. The
[6E.1 review](phase-6e1-review.md) followed, and the
[maintenance section](#maintenance-after-review) below adds to it.
No phone operation, production firmware load, flash, storage enablement, 5H
rebuild or Phase 6F work took place. **Recovery remains NO-GO.** This is
implementation and self-testing. Independent review and owner approval remain
outstanding.

## Verified changes

The [host suite](../tests/check-phase6e1.sh) applies the original 6E patch
to [Perpetua](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
on `perpetua/v7.3`. It adds [0002](../kernel/phase6e1/0002-input-nt36536-lifecycle-hardening.patch)
for the fix and [0003](../kernel/phase6e1/0003-input-nt36536-kunit-lifecycle-tests.patch)
for KUnit. The legacy control omits 0002. The same tests run with both drivers.
The previous comparison sources are the [Lineage kernel](https://github.com/LineageOS/android_kernel_motorola_sm7325/tree/78ec2cb07da62f0828ee33b28d98ed8a7d40d43c)
and [berlna device tree](https://github.com/LineageOS/android_device_motorola_berlna/tree/88e9c7a895e47e40700008c9f9a27530516d38fe),
both on `lineage-24.0`.

* **H1, L3, L4** — Probe allocates device-managed state and the TX, RX and
  download buffers before claiming the single instance. Only the temporary
  parser map uses manual release, paired with the firmware reference on error
  and success. Removal and shutdown stop new work, cancel bring-up, disarm
  wake, mask and synchronize the IRQ and drain delayed pen work. The devres
  action registered after the follower runs before follower removal. State,
  input devices, queue and locks remain valid during callbacks. A rejected
  second probe cannot clear the first claim. The unused pen mutex is gone.
* **M1** — Registration errors propagate. Probe does no controller I/O or
  panel polling. Prepare or re-enable queues identification and initialization.
  The worker checks cancellation after identification, during transfers and
  before enabling interrupts. Already submitted transfers can finish.
  The SPI mutex serializes IRQ, panel and PM activity. A short state lock
  controls admission. Sleep drains active I/O and coalesces pending edges
  into one read after resume. Shutdown discards pending reports.
* **L1, L2, L5** — Clamp the inclusive stock edge, use one interrupt frame
  for recovery and decoding, and leave interrupts disabled on refusal or
  reset timeout. Check the extra byte the controller consumes per nonempty
  partition. Each request is hashed again. No persistent image cache was added.
* **M2, M4** — A separate built-in config and private archive helper are
  host candidates only. The runner uses generated counting patterns with a
  test-only digest override in KUnit. The production objects have no KUnit
  symbols. The rail check tests L10C and L6B against the scratch 6E DTB.
  It cannot establish actual electrical ownership.

## Verified host validation

Run `tests/check-phase6e1.sh` with the pinned local sources and preserved
snapshot. Leave `PHASE6E1_SKIP_KUNIT` unset. Each invocation creates a private
scratch tree, with separate module, built-in, fixed and legacy build outputs.
The runner installs test Kconfig before configuration, checks resolved options,
captures build diagnostics and removes scratch on exit. It never swaps files
in the working kernel checkout or a prior build. The reset check matches the
guard and its receiver. IRQ flag matching tolerates line breaks. Symbol checks
consume full tool output under pipefail.

| Check | Result |
|---|---|
| Host decoder under ASan/UBSan | 82,984 ordinary contacts retained, 2,477 sampled edge contacts clamped in 6E.1 and dropped in 6E, 12,405,963 out-of-range samples dropped |
| ARM64 | W=1 module objects compiled with warnings fatal. Module linked with imports checked against source exports. Built-in touch, GENI SPI and GPI DMA objects compiled |
| Synthetic archive and rail rules | Reproducible archive, extraction and verification, nine refusals, six invalid DT mutations rejected |
| QEMU virt, fixed | 21/21 KUnit cases passed. KASAN, lockdep and debug objects enabled. No unexpected diagnostics |
| QEMU virt, legacy | Four expected failures and 17 explicit skips. KASAN reproduced freed follower access in `drm_panel_remove_follower` and `panel_unpreparing` |
| KTAP negative controls | 13 fixed and 15 legacy transcript mutations rejected. The gate checks ordered cases, plans, totals, suite verdict, shutdown and expected diagnostic sites |
| Previous suites | `tests/check-phase6{b,c,d,e}.sh` each passed. 6E compared three existing private images as offline parser inputs only |
| [6A regression commands](phase-6a-progress.md) | Offline inventory, 101 Python tests including earlier phases, storage policy, initramfs, DT and mutations passed. Placement remains GUARDED |
| Preserved QEMU tests | Initramfs markers, 34 chainload checks and 20 framebuffer checks passed |
| Preserved 5H | Pinned manifest and all 32,196 entries checked before and after. Image SHA-256 `f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1` |

The lifecycle suite exercises both panel registration timings, repeated deferral,
prepared removal, enable/disable without unprepare, cancellation during trim
and payload transfers, shutdown with an IRQ pending, concurrent IRQs, suspend
and resume, bad data, refused downloads, wrong chips and sampled SPI failures.
The final allocation sweep injected 229 faults using the kernel's task-scoped
counter with slab and page injection. A test-only bitmask confirmed failures
of state, TX, RX, download buffer and workqueue allocation. The test checks release of the claim, driver data, wake capability and
follower, and requires a clean rebind.

**Verified failures and corrections** — An initial scratch run collided with
its own fixture log. The fixture directory now has a distinct name. The
sandboxed breadcrumb run failed to produce frames. Rerunning with local QEMU
monitor access passed. A fresh 6D config emitted its existing DRM_MSM override
warning. The 6E.1 runner merges fragments before configuration. As in 6E,
`modules_prepare` supplies no full Module.symvers, so modpost warns about
unresolved imports. Source export checks and QEMU linking do not prove a
loadable module for a deployed kernel.

## Remaining review

**Assumption** — One deferred report suffices across bus sleep. Earlier
edges may be coalesced. The inherited singleton remains a limitation. Fault
injection and emulation cover specific paths and schedules only.

**Inaccessible on host** — Actual controller timing, wake delivery, QUP
ownership, firmware acceptance, display takeover and shared-rail behavior
remain unverified. The original display findings, especially M3 and M4,
remain open. No integrated image was built. The planned push requests CI
skip to avoid triggering packaging. No hosted validation is claimed.

**Verified privacy** — Reviewed the staged diff and ran the grep from
`scripts/README.md`, the private identifier check and both modes of
`tests/privacy-scan.sh`. No matches. Git whitespace diagnostics were confined
to unified diff context prefixes in the patch files. Added source lines
were checked separately.

## Maintenance after review

**Verified** — These are follow-ups to the [6E.1 review](phase-6e1-review.md),
items R1–R5. Claude Code made them, so they are not independently reviewed.
The [review packet](phase-6de-review-packet.md) asks for a second reviewer.

* **R1 evidence** — Every runner exit keeps a private, timestamped directory
  under `$OUT_DIR/phase6e1-runs/`. It holds the transcripts, KUnit configs,
  input hashes, tool versions, `RESULT` and `SHA256SUMS`. The runner refuses a
  path inside the repository. The synthetic fixture digests are pinned, so any
  generator drift fails.
* **R2 identification** — A clean wrong or unknown trim id stays final for the
  binding. An SPI error during identification is retried at the next bring-up,
  at most `NVT_ID_ATTEMPTS` (3) times, with one engine reset each. Probe and
  deferral still send nothing. The new KUnit case `nvt_test_identify_retry`
  covers both outcomes.
* **R3 production safeguard** — The KUnit option has no default, not even
  `KUNIT_ALL_TESTS`. `phase6e1.py production-config` refuses a resolved
  config with the touch KUnit option, `KUNIT`, `FAULT_INJECTION`, the firmware
  user helper or `EXTRA_FIRMWARE`. The runner applies it to the module and
  built-in configs, and it must refuse both KUnit configs. Tracked fragments
  other than `kunit.config` may not enable a test option.
* **R4 hashing, decision** — Every firmware request is hashed again. This is
  kept deliberately. A cached verdict would trust bytes the firmware loader
  may have re-read, and the cost is one SHA-256 over about 139 KiB per
  bring-up. Resume depends on the initramfs copy that the private packer
  makes. **Assumption** — the loader finds it after resume on the target.
* **R5 wording** — The paragraph at the top now names the source of the
  findings.
