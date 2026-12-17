# R3 · Bootloader and recovery preflight

**Independently reviewed, awaiting explicit owner approval.** One read-only session on
the privately identified XT2141-2 berlna RETUS, 17-8-2 slot A. No R1 or
R2 repetition. The owner must authorize the agent to collect the private
rollback evidence on their behalf under recovery-readiness (owner
actions). The owner handles the keys and remains present with exclusive
USB and a known-good cable. Starting state is Android with authorized USB
debugging. No root or privilege grant.

Use python3 -I -B scripts/host/standalone-fastboot.py --owner-approved-r3
on an interactive terminal after approval. Host tool pins are built in.
One ADB devices listing, getprop and dumpsys battery, with the existing
R1 identity and battery checks. After those pass, the owner manually
enters bootloader fastboot using Power and Volume Down and confirms it.
Only then supply READY within 180 seconds. No automated reboot or retry.

One fastboot devices -l check, then the serial-bound getvar all. For
missing fields only, query has-slot:boot, partition-size:boot_a,
partition-size:userdata, slot-successful:a, slot-unbootable:a and
slot-retry-count:a at most once each. Ten seconds per command. Stop on
inconsistent state, missing required fields, timeout or command failure.
Keep responses including sensitive identifiers private outside Git with
0700 directory and 0600 files. Review rollback and slot evidence locally.
No direct partition reads, boot image transfer, slot changes, flash, settings,
or device writes. End in fastboot under owner control.

**Decision boundary.** This tests entry into the recovery interface and
checks slot health and destination sizes together. It cannot prove RPMB
values, persistent loading, or recovery after loss of ABL. The combined
RAM boot needs separate packaging, monitor qualification, review and
approval. Never infer a write grant from these checks.

**Independent Codex review** of b84510ab8bb57f89f276d27c8cbb0fe0e906e74a
versus 21e3299 — READY TO REQUEST OWNER APPROVAL for R3 alone. Archived
mock lifecycle tests passed. The reviewer checked host tool pins, identity,
manual transition, query restrictions, privacy and refusal behavior.
Script SHA-256 56e5a2b89cd324855d4104abb2a41ae715bf57112f5ae49fcc7dff62ce19f7a8.

The reviewer inspected the new interruption fixture statically. Its
post-sync interruption result cannot establish physical power-loss safety.
RAM boot remains NO-GO pending wrapper, monitor, return controls and exact
operation review. Writes remain NO-GO pending physical confinement,
independent recovery, exact stock boot, rollback review, persistent
acceptance testing and remaining recovery-plan §7 requirements.
