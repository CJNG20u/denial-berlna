# Independent review of physical installer candidate · 1e801a2

**Reviewer/model:** GPT-6, Codex CLI (independent read-only host session).
**Reviewed commit:** `1e801a239bec8cc3ccb2a4996d8ce234f8b56fe8` (baseline `82be2ba`).
**Verdict:** Host candidate NO-GO; physical activation/approval NO-GO;
artifact integrity PASS. No physical operation authorized.

The reviewer verified private candidate and component hashes, FIT contents,
kernel/config delta, boot-image structure, memory-contract GUARDED status,
store table/wire pins and source syntax. The reviewer recorded critical
integration defects and required correction before reconsideration:

- C1: normal UFS probe called the fault latch through `ufshcd_device_reset`,
  permanently faulting the installer before arming.
- C2: `INSTALL_BIND` inspection required read-only userdata while the
  physical disk patch exposed LUN 4 writable.
- C3: the single-open misc device prevented the concurrent thermal witness
  and installer control descriptors.
- C4: the arm check tested `O_EXCL` in `f_flags`, which the kernel clears;
  the block-layer exclusive holder must be checked instead.
- C5: the production installer passed a `struct target *` to the stream
  callback typed for `struct conn *`.
- C6: installer init mounted a fresh `/run` and read `/run/markers` before
  creating it.

High/medium findings required stronger interruption-after-write testing,
flush/readback and terminal-failure evidence, stale-heartbeat expiry,
socket/watchdog timing, coherent binding continuity, live monitor/abort
qualification, full-recovery §7 closure, corrected duration arithmetic,
and clearer gate-token/persistent-operation boundaries. The candidate was
retained as rejected at `../denial-berlna-out/UNSAFE-standalone-installer-REJECTED-1e801a2`.
No boot, activation, write, signing or device access occurred.
