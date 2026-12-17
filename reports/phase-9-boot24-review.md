# Boot #24 · independent review of the host changes

**Verdict — READY TO REQUEST ONE CONDITIONAL OWNER APPROVAL.** Independent
Codex reviewer, separate read-only agent session. The lead recorded the
returned findings below. No device access. The reviewer did not authorize
a boot or a write.

| Reviewed revision | Scope | Result |
|---|---|---|
| `b81da399c4d8ddd5f132bb7a1dac44d0e3b4c394` vs `9958ff8` | Monitor, probe, RTC, thermal and operation plan, static QEMU rescue review | NO-GO |
| `015d747d6cecbbb5b1593598d758c0a56a6bef77` vs `b81da39` | Corrected controls, PTY tests and pins only | All three high findings closed |

The reviewed [operation plan](phase-9-boot24-operation.md) at 015d747
has Git blob `890497a0219e91ddb39f372a52b7928c9655a20c`. This result
supersedes its pending review status. The host bundle manifest digest is
`c26c627effcfb76eba7283404f2fd891e14f1cc4ce11a95bfcb3527699660eb8`.

**Verified independently** — the staged isolated process passed a
two-PTY lifecycle. The shell prompt before the watch header seen in #22
was accepted. An unexpected severity-4 UFS warning without an error
keyword and an unterminated RTC error at disconnect each caused rejection
live and during replay. Refusal and stale thermal tests passed. The
reviewer verified all three bundle files and the r6 BusyBox probe. The
private #23 prefix yielded the two supply notices and 35 denials through
the marker. Full replay remained rejected. Preserved kernel disassembly
confirmed RTC opcode 4, ID 15, exclusion by the mask and the -1 path
before submission. This establishes the disposition of that request only.

**Verified by the lead** — the unchanged r6 package, FIT, packaging
signature and eleven reviewed digests passed. The staged rehearsal,
event and C policy tests and QEMU probe passed. A separate hybrid replay
used the actual #23 prefix through inventory with a synthetic probe
response, prompt and return. It passed, then failed when both RTC
errors were inserted before disconnect. This was a host simulation.

**Inaccessible** — physical mapping, fresh preflight and boot #24
results. Owner approval for one exact attempt remains mandatory. The
persistent gate is unchanged.
