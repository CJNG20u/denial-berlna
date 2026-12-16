# P8-1 author re-check of packet §8 at `f9892f8` (not an independent review)

**This is not the independent review, and no approval record was issued.**
Claude Code wrote the `f9d3021` corrections, so its check of them is not
independent. AGENTS.md §1 forbids an AI agent from approving its own work.
[First graphical boot §6](../docs/phase-8-first-graphical-boot.md) requires
a reviewer other than Claude Code and a signature by the owner's own key.
No record was written or signed and no owner or agent key was used. There was
no packaging and no device access.
This report only shows that the four steps in
[packet §8](phase-8-review-packet.md#8-second-targeted-re-review-corrections-at-f9d3021)
reproduce at `f9892f8e59f997b453653189ce209c9bc133815b`.

## Steps · Verified locally (author)

1. **Diff.** `git diff 196e1b8 f9d3021` touches only the nine host
   files listed in §8. `git diff 434ceb1 f9892f8 -- kernel device initramfs`
   touches only `kernel/phase8/p8-1.inputs`, which is not a build input.
2. **Tests.**
   - `python3 -IB tests/test-review-record.py "$PWD"`: rc 0, positive case
     plus 18 refusals.
   - `tests/check-runner-trap.sh`: rc 0. `tests/check-runner-suffix.sh`: rc 0.
   - `tests/check-kms-test.sh`: rc 0. The late final frame at 20 s / 300
     gave code 7 after 20.5 s with no success marker. The 2 × 650 ms run gave
     code 7, the on-time control passed, the watchdog gave exit 9 at 16.0 s,
     and the QEMU strict refusal, 120 flips, screendump and touch all passed.
3. **Initramfs.** A fresh `scripts/host/phase8-initramfs.sh` build is
   `490e072c…1b081546`, equal to the pin. Of 397 newc entries, it differs
   from `display-r2` only in `usr/bin/berlna-kms-test` (`c44126be…` →
   `9f6516fa…`; mode, owner, mtime and size equal). `dev/console` is c 5 1,
   mode 0600.
4. **Validate.** `phase8-package.sh validate 20261216T003124Z-434ceb1962b2`
   returned rc 0: 7 input pins, cmdline `2e578f2c…`, derived payload DTB
   `1b3c4e97…`, kernel.gz `10a671c7…`, FIT `6ce6ee8e…`. Nothing was written.

**Kernel reused.** The pinned run's `SHA256SUMS` verifies and its RESULT is
rc 0. The kernel was not rebuilt because no kernel input has changed. The
masked-digest match comes from Codex's
[independent rebuild](phase-8-p8-1-independent-rereview.md#independent-rebuild--verified),
not from this check.

## Still required before packaging

1. **Independent review** of `196e1b8..f9d3021` by a reviewer other than
   Claude Code (Codex CLI per AGENTS.md §5), repeating the steps above.
2. If the result is GO, the reviewer writes the record outside the
   repository and **the owner signs it** with their own key
   (`ssh-keygen -Y sign -n denial-berlna-p8-1-review`). The key is listed
   in the owner's allowed-signers file and is not usable from the agent's
   shell.

## Unresolved, separate from software review

- **Recovery readiness: NO-GO.** The full-restore path and the owner's
  recovery decision for RAM-only trials are open. A fresh Android baseline
  is also still needed.
- **Thermal: open.** The owner must accept or refuse the packet §5 position.
  The 37000 m°C alarm reading sets no limit.
- **Owned-bias parking:** outside clearance. **Assumption:** one
  persistent panel device.
- **Inaccessible** until a trial: takeover, electrical margin, USB
  continuity, restoration, thermal protection.
- Written owner approval for the one exact `fastboot boot` operation and
  image digest.
