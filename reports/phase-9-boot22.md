# Boot #22 · r5 GPT entry validation refused, Android returned

## Approval, artifact, and scope

**Verified** — the owner’s conditional written approval covered one temporary
RAM-only boot of `chainload-phase9-discovery-r5-UNSAFE.img` on XT2141-2 for
read-only GPT inventory, with no permanent flashing or storage writes.

- Wrapper: 29,609,984 bytes, SHA-256
  `a271057658dd638bef3e22eff1ab19468f1e9c26dcfb65d5236640d38a7c59a6`
- FIT: SHA-256
  `bc6bcc11cb139abd2bbf337df8f046bedc62f2bc93adb44783f887f0d3c1d209`
- The signed owner record, 11 pins, package manifest, monitor and classifier
  had passed host verification. Kimi’s documentation review confirmed the
  scoped recovery gate; it did not authorize execution.

Exactly one RAM-only boot was attempted. There was no retry, flash, erase,
format, slot change, filesystem mount, or partition write. No ADB reboot,
root, or pstore operation was issued. The user’s one-boot approval is spent.

## Preflight and return

**Verified read-only preflight** — one authorized ADB target matched
XT2141-2/berlna, installed build `T1RM33.1-110-17-8-2`, unlocked/orange,
slot A, boot-complete state, HAB values, and the private vbmeta baseline.
Battery was 100%, healthy, 22 °C, full. Direct Android thermal readings
passed the cool gate: charger 24.88 °C and XO 24.53 °C. The four direct
thermal channels were present, unique, readable, enabled and within the
reviewed range. No raw getprop output, serial, or vbmeta digest is recorded.

**Owner-confirmed** — the owner was present with a known-good cable and
physical power-key recovery available. The packaged monitor/classifier
hashes were checked; the packaged sibling classifier imported with Python
assertions enabled. Exclusive host control had no known competing serial
consumer. Private ACM capture was armed before the boot.

**Verified after return** — the monitor confirmed console return. Read-only
ADB checks confirmed Android boot-complete, the same device/build, slot A,
unlocked/orange state, vbmeta matching the private baseline, and healthy
battery at 100%, 25 °C, charging. No Android identity values or raw logs are
published.

## GPT result and capture replay

**Verified** from the private ACM capture and the pinned r5 inspector:

- Linux handoff occurred.
- The inspector emitted one `P9-REFUSED` marker on the first enumerated LUN
  (Linux letter `a`), `stage=entry`, `index=3`.
- The r5 code reports `entry` only after reading both entry arrays, comparing
  the mirrored arrays, and validating the table CRC. The failure is in the
  subsequent partition-entry validation. The marker does not identify which
  entry predicate failed; no further physical read was made.
- No `P9-INVENTORY` marker or userdata offset was produced. The result is not
  a complete partition inventory and must not be used to infer a physical
  write target. Linux disk letters do not establish physical identity.
- The packaged monitor requested immediate return with `RETURN storage
  abort` on the refusal; the console return was confirmed.
- Full capture replay passed the exact 35 expected UFS-denial sequence.
  No additional warning, storage error, collector-gap, SMMU, panic, or
  filesystem signature was found. The monitor’s storage-abort label is its
  fail-closed handling of the refusal, not an accepted inventory.
- No Linux thermal sample arrived before the immediate refusal return. The
  Android preflight passed, but Linux-session thermal coverage for this
  attempt is **Inaccessible**; the result remains refused regardless.

The host ACM logger was intentionally stopped after return and replay; its
background process ended by the requested SIGTERM. Raw captures remain
outside the repository.

## Readiness decision after boot #22

**Verified** — prior physical return evidence now includes boots #18–22.
Boots #18–21 returned to Android; #22 also returned with the identity, slot,
vbmeta, and battery checks above. This increases evidence for a temporary
RAM-only return path but does not guarantee future behavior or prove a
side-effect-free UFS probe.

**Still NO-GO** — full restoration, recovery after ABL loss, permanent
installation, and storage writes. Physical partition inventory remains
incomplete; no userdata offset or future write target is established. The
exact installed-build boot, current `super`, device-unique data, and trusted
blankflash/recovery path remain missing. No additional physical attempt is
authorized by the spent boot #22 approval.
