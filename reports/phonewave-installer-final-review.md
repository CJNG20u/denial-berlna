# Final independent review — berlna standalone installer handover

> **Independent review, recorded verbatim in substance from the separate
> Kimi K3.1 Pro OpenCode session.** No physical operation was authorized or
> performed by this review.

**Reviewer/model:** Kimi K3.1 Pro (`opencode-go/kimi-k3.1-pro`, separate
OpenCode model-specific session)
**Session:** `ses_d74df95f6ffekFRb0gHhBcZ4M6`
**Reviewed commit:** `ab99edf83ea5affb09c5bc011ff810fb7e3e87f0`
**Previous NO-GO commit:** `c37cdb19289c3a3733f0bb38ee6584c3a6b1f509`
**Verdict:** **GO for software preparation and handover only.**

The preferred Codex CLI reviewer became unavailable due a usage limit during
the final focused iterations; this review used the AGENTS.md-authorized
separate Kimi K3.1 Pro OpenCode session. Kimi's prior focused session
`ses_d74e67865ffeLFNhVvIsAM1edN` at `c37cdb19` returned NO-GO with the
remaining coarse-boundary, bare-binding, duplicate-progress and emergency-key
findings; those findings were corrected in `ab99edf` and re-reviewed cleanly
by the session above.

## Release and artifact verification

Release directory: private
`../denial-berlna-out/phonewave-berlna/release/berlna-standalone/`.

Release `SHA256SUMS` digest:
`d192f9cfcf8f1c39760a9c328343db369ec3a5dd2b2e70d89b71bb29bce54002`.

`sha256sum -c SHA256SUMS` passed all 10 entries, including the full
237,371,371,520-byte logical userdata image.

| Artifact | Verified SHA-256 |
|---|---|
| `installer.img` | `f453cb2cdcc6ad769773c424d38474c556659bb56840b5774936c97a9f806128` |
| `boot_a.img` | `f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882` |
| `userdata.ext4` | `fe8caf88f7357e25ce88a4688ca7cd5da0dd22b8c9cba0ef67f2d4d102286166` |
| `install-berlna.py` | `9aaa21e4d0c7d65d757202e9a045401fdecfd4c7795f80223e6a072d5553f4bb` |
| `phonewave_install_monitor.py` | `0dbfd2f103e747fe6a45f394dca5b709ed2c85e6fa96486483edd2792c874f26` |
| `phase9_events.py` | `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708` |
| `standalone_install.py` | `fcf7b84e0db3adb7b20f6a22214b938588190d7e5fcdc0b55bfdb68c92cfaa4a` |
| `standalone_index.py` | `1e0f393d4ce2a555ef899b674b37b028f01e4dd5f9daedf0aed8e854a26a9180` |
| `standalone_stream.py` | `c634696de87fe2369e1a5a9122e531835a39c47e572a244d69dc96cc6700434e` |
| `README.md` | `e2a85f0e98c0f821c763f0ac0f7ece9c23da11dddebdc878fa44b852145fcaea` |

Additional verified checks:

- Release images are byte-identical to the `UNREVIEWED-dgcirx7i` candidate
  images; candidate installer manifest 12/12 and permanent-boot manifest
  10/10 passed.
- Release host helpers are byte-identical to their reviewed repository
  sources; release `README.md` is byte-identical to `docs/install-berlna.md`.
- Decompressed installer kernel:
  `dbbb25a396336a400dfc98f823c05a404e5aea575db3727e6d9fba4d084f3395`.
- Decompressed preserved permanent-image kernel:
  `2456f643f5d0bffda6ca90b0b61699603591884e6cfdb81cf9bcdb1779a03c7d`.
- Image sizes: 29,609,984 bytes for both boot images; 237,371,371,520 bytes
  for userdata. The working kernel, touchscreen, GPU, firmware and storage
  protection source/targets remain unchanged.

## Prior finding dispositions

| Finding | Disposition | Evidence |
|---|---|---|
| HIGH-01 — coarse boundary sequencing | Resolved | `scripts/host/phonewave_install_run.py:273–291` requires first boundary index 1 and subsequent `prev_boundary + 1`; retains aggregate request/byte limits, 4096-byte alignment, `<4 MiB` overshoot and final-request feasibility. Skipped 512 MiB crossing rejected; immediate feasible neighbor accepted. |
| MEDIUM-02 — exact binding record | Resolved | `scripts/host/phonewave_install_run.py:50–52` requires the complete combined prefix with literal `userdata_offset=15989735424\x0a` and exact binding text. Bare, wrong-offset, early, prefixed/suffixed and conflicting records fail closed. |
| LOW-03 — duplicate progress frames | Resolved | Write/readback progress requires strictly increasing frames and bytes at `scripts/host/phonewave_install_run.py:256–258,308–310`; duplicate first-frame fixtures rejected in complete captures. |
| LOW-04 — emergency bootloader keys | Resolved | `docs/install-berlna.md:300–301` and release `README.md:300–301` instruct holding Power and Volume Down together. |

Previously resolved controls retained: exact binding/initial-sample/marker
rules; malformed/blank/whitespace/normalized-path/unsupported HTTP failure
propagation; fixed peer/interface/single-shot/table-before-stream server with
affirmative table/stream completion; ACM identity/ownership/TIOCEXCL/race and
ack revalidation; supervision readiness before bounded NCM worker; reporter
stderr fallback; operation-record chronology; thermal host/kernel consistency
(board 10,240–45,000 inclusive, PM7325 37,000, battery 10,000–<40,000, GPU
10,000–<55,000 with rising refusal, critical 60,000); unchanged physical
confinement (userdata LBAs `[3903744, 61855739)`, ≤4 MiB requests, 3,600 s
session, 3 s thermal freshness).

## Tests run

All host-only with `TMPDIR=/tmp/opencode`, bytecode generation disabled, and
no device access.

| Test | Outcome |
|---|---|
| `python3 -I -B tests/test-phonewave-install-monitor.py` | PASS |
| `python3 -I -B tests/test-phonewave-install-run.py` | PASS |
| `python3 -I -B tests/test-standalone-guard.py` | PASS |
| Independently written complete-capture matrix | PASS — two valid captures accepted; 16 unsafe cases rejected |
| Release `sha256sum -c SHA256SUMS` | PASS — 10/10 |
| Candidate installer and boot manifests | PASS — 12/12 and 10/10 |
| Image/source byte comparisons and kernel digest checks | PASS |

The independent negative matrix covered bare/wrong-offset/early/conflicting
bindings, duplicate write/readback frames, skipped/repeated/wrong-first coarse
boundaries, impossible deltas, misalignment, overshoot, infeasible final
requests, and impossible aggregate request counts.

## Remaining findings and limitations

Critical: none. High: none. Medium: none. Low: none.

This was a static and synthetic host-side review. No phone, ADB/fastboot
device, block device, USB console, user-facing installer, boot, flash, mount
or persistent write was accessed or executed. Physical installation success,
device thermal behavior, transport reliability and recovery remain unverified
by this review.

**Final disposition: GO for software preparation/handover only.** Every
physical operation still requires its own applicable readiness gate,
exact artifact/target binding, and fresh owner control/approval as documented;
no review grants device-operation authorization.
