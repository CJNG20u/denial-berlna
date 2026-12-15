# Phase 7 RAM root transfer in QEMU

**Verified locally** on base `25b124b` with the transfer changes in this
commit. Reused the existing ARM64 virt kernel, a temporary copy of the 5H
initramfs and the existing 303-package root. No package installation,
kernel rebuild, candidate packaging or physical device access.

- `PHASE7_SKIP_OK=1 tests/check-rootfs-transfer.sh` continued after the
  owner-reported 48 MiB baseline. The baseline was not repeated.
- `PHASE7_ONLY=errors tests/check-rootfs-transfer.sh` exercised four
  additional failures. Initially the empty fixture measured zero bytes
  and hit code 2 during the retry test. Populating the fixture fixed it.
- The first run preceded the stricter manifest size checks and final
  assertion edits. Replayed the resume, integrity, memory and systemd
  assertions on saved consoles and HTTP logs. Shell syntax checks passed.
  These are split runs, not a fresh end-to-end run of the final script.

**Verified results** from the guest and loopback server logs. Memory
figures are MemAvailable in KiB. Every failure left zero download and
new-root mounts and lost less than 16 MiB of available memory.

| Scenario | Result | Before | After |
|---|---|---:|---:|
| Missing installed size | 2, no archive request | 1954732 | 1953488 |
| 512 MiB VM, 2 GiB declared root | 3, manifest only | 450572 | 449400 |
| Empty responses | 4 after five image requests | 1949152 | 1947848 |
| Flipped byte | 5, SHA-256 mismatch | 1963924 | 1958572 |
| Verified gzip with invalid tar | 6, extraction failed | 1957420 | 1956644 |
| Missing deniald | 7 after extraction | 1961416 | 1959804 |

**Verified resume.** The server cut the 50,340,981-byte image at
20,136,392 bytes. Request two returned HTTP 206. SHA-256 passed, extraction
used 49,164 KiB and only the new root remained mounted.

**Verified handoff.** The test init now execs the fetcher so switch_root
runs as PID 1. The 4 GiB guest verified the 515,314,057-byte archive and
reported 1,528,692 KiB used and 2,174,632 KiB available. Packing took 36 s.
QEMU stopped at systemd 262.2-1-arch as PID 1 after 69 s.
**Inaccessible from this test** are later service readiness, physical
USB behavior and hardware compatibility. The manifest and archive come
from the same server, so the digest checks integrity only.

**Verified evidence.** Private logs and manifests under
`$OUT_DIR/phase7-transfer.NdEPouO6` passed `sha256sum -c SHA256SUMS`.
The runner prints a separate evidence directory per invocation.
Set PHASE7_LOGDIR to an existing private parent outside Git for retention.

| Input | SHA-256 |
|---|---|
| Emulation Image | `8ba9329c5774c6cf5a6b33c9a8cbb28c7935d877140d027ace48c21fda1ecbf3` |
| Original 5H initramfs | `1caeab919bd4fde5cffcf1b70df8287408938ab02ab6d4ea5ff6f7845b1da1ef` |
| 303-package archive | `55160d659a6a3e3d83740cb7f8a133a708693a67fd56c17284e340261c8ddaa3` |
