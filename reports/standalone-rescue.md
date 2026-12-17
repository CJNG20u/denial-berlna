# R4 · bounded RAM rescue rehearsal, proposed only

**Target** — same XT2141-2 berlna RETUS slot A. Reuse the complete
[#24 preflight, capture, operator and return rules](phase-9-boot24-operation.md),
including fresh identity, boot state, cool gate, exclusive transport,
private logs, one manual fastboot entry, same cable, owner present for
Power recovery, one attempt, no retry. No permission from earlier trials.
No approval for physical operations in any packaging record.

**New physical question** — can the independent ramdisk hold both
partitions exclusively and read-only, with matching disk sequences and
R2 GUIDs, while checking the controller's actual unit descriptors?
Keep r6 Image, hardware DT, init, gadget, UFS denials and shell. No read
of boot or userdata content, installed filesystem, systemd, new mount
of storage, repair of storage or write submission. Validate six mirrored
GPTs, acquire both partition handles O_RDONLY|O_EXCL, compare UFS unit
block size/count and bLUWriteProtect, and simulate 4 MiB userdata requests
plus the tail and negative boundaries in memory. Only WP value zero passes.
Exercise bad seed rejection and atomic replacement with the pinned init
as a miniature release in a fresh /run tmpfs directory. No raw data export.
A passing result cannot prove hardware range protection or durability.

**Timing** — same 20 s disconnect-to-kernel ceiling. No desktop transfer
or unmonitored transition. Wait at most six one-second readiness polls,
two seconds for the existing probe, four seconds inspector timeout.
Require the exact new success line, two supply notices, 35 denials,
battery and LUN 4 mapping, thermal freshness and abort rules from #24.
Any RTC error still aborts. Return immediately on result, refusal or fault.
Request return by handoff +12 s, require confirmed disconnect within five
seconds of request and by +17 s. Earlier Power recovery on failed return
or missing verified console. Require full replay and Android postchecks.
These deadlines shorten the old 55/60 s ceilings. No unattended retry.

**Host-only evidence** — standalone-fit.sh R2_DIR --rescue-shadow,
check-standalone-binding.sh FIT TEMPLATE --rescue-shadow, and
python3 -I -B tests/test-phase9-monitor.py BUNDLE --rescue-shadow.
QEMU substituted PCI and the fixture seed path. Six read-only virtual
LUNs with damaged boot and absent store passed. The guest refused the
platform checker on PCI and rejected a damaged seed. The production
monitor uses the #24 logger, classifier, battery/map probe and return
command. Rehearse it again from the final signed package before use.

| Item | SHA-256 |
|---|---|
| FIT, placement GUARDED | 1307e7b53372038109fdfddbb781766c4de5c752d163686982616b2878bfb2b4 |
| Monitor manifest | fe24c410a53945bb2395d1a4797e7b132c0fc26a4101b630a9491cab8da336e5 |
| Projected v3 wrapper from r6 prefix and padding | e2f6975c57b56b0191179642f07d7717de301348cfad618da05f1e06cd55d9de |
