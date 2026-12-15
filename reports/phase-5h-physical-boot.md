# Phase 5H · Fifth physical boot

**Verified — native Linux reached an interactive USB ACM shell on the Motorola
Edge (2021), berlna.** The owner identifies this as the fifth RAM-only trial
and confirms visible console output. The private transcript independently
shows Linux responding to commands. This is one successful diagnostic session.
**Recovery and further device operations remain NO-GO.** This review used
existing host files only.

## Verified observations

Line numbers refer to the preserved copy of `fifthboot-live-20261215T003430Z.log`
(4,084 lines, 381,994 bytes, UTC, 2026-12-15). To reproduce privately, number
all lines with `nl -ba` on that copy. The later kernel dumps repeat the same
boot-relative timestamps. They do not establish multiple successful boots.

| Lines | Evidence | Scope |
|---|---|---|
| 2–19, 24–25, 325–326 | ACM attachment, shell prompts, command responses, Linux `7.3.7-berlna-stage1`, aarch64, Motorola Edge (2021), SoC ID 475 SM7325 | Initramfs userspace reached. USB networking off. |
| 14, 73–85, 88, 325–326, 2206–2207 | CPUs 0–7 online twice, MemTotal 7,458,660 kB | Kernel-visible RAM and online CPUs |
| 82–85, 269–272 | `qcom-cpufreq-hw`, schedutil policies for 0–3, 4–6, 7 at 1,804,800 / 1,900,800 / 1,056,000 kHz, `psci_idle` selected | Active drivers and sampled frequencies. No transition trace or idle residency measurement. |
| 228–229 | PM7325 thermal reading 37,000 m°C (37 °C) | One PMIC sample, no sustained thermal test |
| 30–37, 240–248, 1427–1429 | simpledrm, fb0, 67×76 console, firmware framebuffer, MDSS disabled | Console works. Native panel control, touch and acceleration remain untested. |
| 36 | UFS host at 1d84000 disabled | Preserved kernel config also omits SCSI_UFSHCD and MMC. No claim about firmware-side activity. |
| 2184–2185, 2203 | Init summary errors=0 at +4.119 s, host configured ACM at +4.252 s, shell ready on ttyGS0 at +19.432 s | Kernel timestamps relative to Linux startup |

**Verified exception.** At line 309 the Adreno SMMU awaits its GPU clock
supplier. At +13.296 s the deferred probe times out and at +13.310 s
`3da0000.iommu` fails with -110. Lines 2186–2202 also show eight pending ETM
probes and pending clock/interconnect synchronization for crypto and GPU
consumers. The earlier init summary cannot cover these events. The apps SMMU
is separately bound at 15000000 (257). See [Phase 6](../docs/phase-6-plan.md)
for the source mapping and GPU clock hypothesis.

**Inaccessible from this capture.** The capture starts in Linux, with no
attestation of boot image bytes, continuous uptime evidence beyond capture,
or post-session Android/recovery result. The owner reports the session still
connected. We did not poll it. Boot four's reset cause remains unresolved.
The [5H changes](phase-5h-progress.md) addressed several variables together.

## Verified private baseline

Created a new owner-only directory `$OUT_DIR/preserved-phase5h` alongside
the builds. Source files were left intact. The directory contains the full
diagnostic package (including unpacked slots), companion production package,
artifacts and build metadata, kernel and U-Boot output trees with symbols,
BusyBox and initramfs trees, chainload validation/QEMU outputs, build logs
and both private fifth-boot captures. Production was not hardware-qualified.
No proprietary firmware or raw logs belong in Git.

The four existing checksum lists passed (13 entries). Verified the reviewed
image hash and size, parsed the v3 slots, compared both to the unpacked
copies and standalone binaries, checked all three payloads and their SHA-256
digests in the FIT, and compared decompressed Image.gz with Image.
The repository’s `parse_fit` and `verify_fit_hashes` also passed on the copy. Compared
both captures byte-for-byte. A new manifest covers **32,196 regular files**,
hashed from original build outputs and the compared captures. All passed
against the copy before removing write permissions. This is a same-host
snapshot. Symlink targets such as source checkouts remain external.

| File | SHA-256 |
|---|---|
| UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img (19,468,288 bytes) | `f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1` |
| artifacts/u-boot-berlna-diag.bin | `0f403ed2de8b83d6adf1be7326aaf87013fa856df230abe8feba242ff9ae2620` |
| payload.itb | `b3cf057e8ff35415a222b3cecb618db810e133caa198c73b622e0b1a156ae721` |
| sm7325-motorola-berlna-payload.dtb | `fb8f691f4631cb02c2619d7a1a03e0b606af7e3665578744b527edcbb4294944` |
| Image.gz | `584d96feea3e447431332cafcbd837b10b50365c6d7e5cec11038a18a27ebfae` |
| initramfs-berlna-stage1.cpio.gz | `1caeab919bd4fde5cffcf1b70df8287408938ab02ab6d4ea5ff6f7845b1da1ef` |
| fifthboot-live-20261215T003430Z.log | `50817fd406dd5ff2fb0c12814f6f08626eb3de16c0b2d013a3660f6a101c1bb0` |
| SHA256SUMS.baseline | `ce6b14ddaa0b2bc73ec394daf16956edf034517465ab7ab4df5b7bc43dde2cbd` |

Host verification from the snapshot directory, comparing the first result
to the table before checking files.

```sh
sha256sum SHA256SUMS.baseline
sha256sum --quiet -c SHA256SUMS.baseline
```

**Verified provenance limit.** The [final author review](phase-5h-final-safety-review.md)
at `5b181ab` associates this exact image with `a1bf023`
([CI passed](https://github.com/CJNG20u/denial-berlna/actions/runs/49418745343)).
Local kernel and U-Boot build-info files record `94f13cf907a944041e64d64f9193309203bfd3df-dirty`.
The SHA-256 identifies the known-good artifact. A byte-identical clean
commit build is **Inaccessible** from those records. Neither CI nor this
retrospective establishes independent pre-boot sign-off.
