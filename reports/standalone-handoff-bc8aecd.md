# Standalone installation handoff · bc8aecd

**Verified** — main ends at bc8aecd. R4 at 2861d01 passed once on XT2141-2 berlna. Both targets were held read-only, WP0, both UUIDs matched, RAM rescue and simulated bounds passed. Android returned on slot A. Approval spent. No persistent write or independent cold boot demonstrated. Preserve the other 75 partitions and both GPTs.

## Private artifacts

All paths below are relative to `../denial-berlna-out/`. Keep outside Git.

- `device-backup/` and `private-recovery-*/` hold 61 verified images. `private-r2-*/identity.json` binds both targets. `private-r3c/` holds fastboot evidence.
- `milestone-r4/` holds the capture and checksums. `UNSAFE-rescue-shadow/` is RAM only. Never flash it.
- `standalone-root.Xidt43UR/root.img` and `standalone-store.i5yK3B33/userdata.ext4` are the pinned root and sparse store.
- `standalone-fit.vkNTJZ4s/` is the read-only installed-root trial. `standalone-fit.U5qLwRrv/` is the UFS-disabled escape FIT. Neither is a permanent boot image.

## Next implementation steps

1. Integrate `qualification-window.h` with `ufs-bound.h` in the disposable PCI UFS fixture. Authenticate one 4 KiB payload, pin the exclusive partition and disk sequence, serialize revocation with dispatch, and deny retries, resets, stale thermal evidence and adjacent requests. Verify flush, readback and protected regions. Physical activation stays disabled. WP0 provides no partition isolation.
2. Close [recovery §7](../docs/recovery-plan.md#7-recovery-readiness-checklist-for-full-recovery-and-modifying-operations). Obtain exact RETUS 17-8-2 stock boot and verify against slot-A vbmeta with `scripts/firmware/match_stock_image.py`. The patched backup cannot establish stock recovery. Resolve rollback evidence, independent rescue, owner reset timing and full review. Never switch to older slot B.
3. After separate review and exact owner approval, revalidate both GPTs and private UUIDs immediately before each write. Qualify userdata on LUN 4 entry 27 first. Verify the installed root via temporary boot before considering a separately approved boot_a operation on LUN 3 entry 19. Persistent ABL acceptance is unknown. Require disconnected cold boot, writable home persistence and clean shutdown.

Reuse [existing results](phase-4-progress.md). No repeat discovery or R1–R4 runs needed.
