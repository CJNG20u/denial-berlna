# R3 · Bootloader and recovery preflight

**Executed once, incomplete, approval spent.** One read-only session on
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

## R3 outcome at e93e153

**Verified** — Android checks passed. The owner entered fastboot manually.
USB selection and one getvar all succeeded. Parsing stopped before any
individual variable requests. No retry, boot image transfer or write.
The corrected parser reassembled indexed version and fingerprint records,
normalized slot suffixes and recognized the paired running slot value.
Offline replay matched the private serial, bootloader, build, SKU,
flashing_unlocked, UFS, 4096-byte logical blocks and active slot A.
Slot A reported successful yes, unbootable no and retry count 6.
No stored rollback indexes were reported. This remains an incomplete
preflight. The sensitive response is private.

## R3b · stopped before launch

Only while the same XT2141-2 remains in the same manually entered fastboot
session, owner present, exclusive USB. Use the reviewed R3b flag for
scripts/host/standalone-fastboot.py. Require the pinned original response,
unchanged identity and one matching USB fastboot device. Allow one fastboot
devices -l and exactly the following serial-bound getvar requests, each
at most once, 10 seconds per command, stopping on error or mismatch.

- has-slot:boot must report yes
- partition-size:boot_a must equal 100663296 bytes
- partition-size:userdata must equal 237371371520 bytes

Keep results private. No ADB, repeat getvar all, boot, reboot, retry,
partition content read, slot change or device write. Leave the phone in
fastboot. No conclusion about RPMB, AVB acceptance or physical write safety.

**Independent Codex review at f85a904055187251eb6822ba6185959fffb7599a**
cleared the launcher finding for requesting R3b approval only. Mocked main
passed success, wrong USB, wrong size and duplicate refusal tests.
Use python3 -I -B scripts/host/standalone-fastboot.py --owner-approved-r3b
with script SHA-256 73ee33141f774d355685f0099f3bb83890a8f07a576c0a24e85f772bbf6ed23d.

**Verified at f85a904** — owner approved R3b. Before invocation the host
USB node birth time was 322 seconds later than the saved R3 response.
The matching phone advertised ff/42/01 (ADB), losing session continuity.
No ADB or fastboot commands sent. R3b cannot be used in a new session.

## R3c · proposed fresh manual fastboot session

Owner present, same XT2141-2, known-good cable, exclusive USB, owner
manually enters bootloader fastboot and confirms readiness. One invocation
of python3 -I -B scripts/host/standalone-fastboot.py --owner-approved-r3c
with SHA-256 b83f93824678c6bc1caee39176aba463c5a5e832361deb3bef66edb28457742c.
Require the pinned original R3 capture and private baseline. One fastboot
devices -l, then serial-bound getvar all once to recheck the new session,
including identity, installed build, unlocked state, running and active
slot A and slot health. Only if missing, the same three R3b variables
once each with the same expected values. Private host capture only,
ten seconds per command, stop on failure or mismatch. No ADB, automated
mode change, partition content read, retry, image transfer, slot change
or device write. Leave in fastboot. No persistent acceptance claim.

**Independent Codex review at 320615abe33c7b222f7dd5f86ff7ba6f65eb5e90**
cleared requesting R3c only. The reviewer verified the script digest and
mocked launcher with wrong USB, wrong slot, wrong size and duplicate
attempt refusals. Fresh owner approval and readiness still required.

**Verified at ba671cb** — R3c approved and executed once with the reviewed
320615a script. New manual fastboot session, one matching USB device,
one aggregate response, three individual queries. Identity, build,
unlocked state, running and active slot A and slot health passed.
Boot reports slot support, boot_a 100663296 bytes and userdata
237371371520 bytes. Four private responses retained with mode 0600.
No rollback fields identified. Left in fastboot with no boot, reboot,
slot change, retry or write. Approval spent. Persistent ABL loading
and stored rollback indexes remain unverified.
