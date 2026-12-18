# Independent review — berlna boot #25 (initial review at 15fcba6)

**Reviewer:** GPT-6, OpenAI Codex CLI (read-only independent host review).
**Session:** `01a2893a-06c7-7b01-807e-15a23d56ee97`.
**Reviewed commit:** `15fcba66e5668de0c2c60accc5f45fa272d89866`.
**Scope:** exact Phonewave RAM-only candidate and operation plan; no device
operation, rebuild or modification. The returned review follows verbatim.

# Independent review — berlna boot #25

**Verdict: NO-GO for requesting owner approval in the current form.**

The candidate passes the host-side artifact integrity checks. The proposed operation has a critical coordination gap between rescue qualification and automatic return, plus a reproducible monitor ordering race. Both must be resolved before requesting approval.

| Review detail | Value |
|---|---|
| Reviewer | GPT-6, OpenAI Codex CLI |
| Reviewed commit | `15fcba66e5668de0c2c60accc5f45fa272d89866` |
| Target | Motorola Edge (2021), XT2141-2 RETUS, `berlna` |
| Candidate | Existing private `phonewave-berlna/UNSAFE-adapted-boot/` |
| Mode | Independent, read-only host review |
| Physical operations | None |
| Repository or package modifications | None |
| Rebuilds | None |

## 1. Artifact verification

**Verified.** The checkout resolves to the requested commit. `git diff --name-only 15fcba6` returned no tracked differences.

All 20 entries in the package manifest and all three entries in the monitor manifest passed `sha256sum -c`.

### Verified candidate hashes

| Artifact | SHA-256 |
|---|---|
| Boot image, 46,313,472 bytes | `ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577` |
| Package `SHA256SUMS` | `53a5a0bc34d9edd803c22b3cfb62074761f7019e854acc4ce254d52b4da95445` |
| `payload.itb` | `1eafab42d5abd95c6d4d654d76e05819e2f92e073edf082896785a979b91670a` |
| `payload.dtb` | `c73ebc9f8ebd518ac29b812d40ee2ddcba475d4a64ee5c6a6faea23d598faae8` |
| `kernel.gz` | `382a1a70d27917237e3816459cbcbd160882b58914efee17074338798d6cd570` |
| Decompressed kernel `Image` | `a7ec77225ed9e43e4d033f11bd3aa85b0382adef32277cf1e2c340a37a61ea51` |
| U-Boot | `0f403ed2de8b83d6adf1be7326aaf87013fa856df230abe8feba242ff9ae2620` |
| `ramdisk.cpio.lz4` | `bbd7a2cbaa373d309645d6f8de5484086727404071be9f62b904b9b4a70195e7` |
| `ramdisk.cpio` | `c484eef3ba480a7e0df2c97f27f3572014399a464badedaefd1704aeff1cafdf` |
| `tail.erofs` | `46ddf69bd13f74e2ba023717ca6540358bcada0e2db449c0a13fca9d2aa5c194` |
| Kernel `.config` | `d20662813bed762071a6984975b6c9db8594cf47266c1d9607dfaa1db9122101` |
| `monitor/SHA256SUMS` | `7c89b33fc22499a844c01dfc77c478d343b609de05c0fb946c0ed7be8f21cb0e` |

### Verified monitor and hook hashes

| File | SHA-256 |
|---|---|
| `monitor/monitor.py` | `c44e78482caa9badd87d48f5aea2ba95bcae310ead7eaeccdd52f12fa89a8aad` |
| `monitor/phase9_events.py` | `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708` |
| `monitor/acm-log.py` | `2cd8675ab48e799b9f775d7fabd25fd2b434e02498bf877f000a7c41a1bc2d61` |
| `hook/phonewave-init` | `cb2ea7d0b2dcfadfeec539643d907e1d1d84c14ab0fc86faae18e3bb3a795d1d` |
| `hook/phonewave-watch` | `cc583d808fd352a8826372ef8298fb564d83920e90348e6ac0dd6fea4b2e74c0` |
| `hook/boot-watch` | `fa7cd68d3d9f233546d583722ea83ed1f23a42d8cd186747ff17ac3c617064c1` |
| `hook/poweroff` | `33cbfe3aae46cad5f946fa91720e44397694593548cdfd29b81f6be45fb3d24e` |

The packaged monitor also matches the output of `scripts/host/phonewave_monitor.py` generated entirely in memory from the reviewed sources.

## 2. Findings

| ID | Severity | Finding |
|---|---|---|
| C1 | **Critical** | Automatic return is independent of the required rescue qualification |
| H1 | **High** | Expected ext4 event can arrive after the probe and trigger a false abort |
| H2 | **High** | `SHELL-READY` does not establish shell or rescue fastboot readiness |
| H3 | **High** | Operation scope omits automatic userspace actions and essential host sequencing |
| M1 | **Medium** | Monitor accepts an unexpected physical LUN number |
| M2 | **Medium** | Kernel poweroff request is not an explicit monitor abort condition |
| L1 | **Low** | Documentation overstates immediate poweroff behavior |

### C1 — Rescue qualification and automatic return are uncoordinated

**Verified.**

References:

- `reports/phonewave-berlna-readiness-review.md:105–109,186–190,204–208`
- `scripts/host/phonewave_monitor.py:87–102`
- Packaged `monitor/monitor.py:200–203,266–280`
- `tests/test-phonewave-monitor.py:79–125`

The actual monitor sequence is:

| Time relative to `SHELL-READY` | Behavior |
|---|---|
| 0 s | Starts the observation interval |
| ≥0.25 s | Sends the fixed ACM sysfs probe unless already aborting |
| During interval | Processes thermal, storage and probe evidence |
| ≥3 s | Sends `RETURN` when ACM evidence is complete |
| >3 s | Marks incomplete evidence as an error and returns |

There is no rescue fastboot query worker, query-result input, owner-confirmation input, or completion handshake in the packaged monitor.

Its `complete()` predicate contains none of the four required rescue results.

The plan also contains a circular prerequisite at lines 186–189. It allows rescue queries after receiving `denial-install: yes`, while obtaining that result is itself one of the listed queries.

**The three-second window is insufficiently justified for this operation.** It might physically accommodate automated queries under favorable conditions. The existing implementation provides no evidence that it will, and it has no mechanism to establish that the queries occurred before reboot.

The current monitor can report successful ACM qualification without any rescue fastboot query having been attempted.

**Required correction**

- Define an exact, bounded host-side rescue qualification sequence.
- Establish rescue identity before accepting subsequent query results.
- Document the expected result and validation criteria for each query.
- Coordinate query completion, owner visual evidence and monitored return.
- Ensure pending queries terminate on abort, disconnect or deadline and cannot attach to a later USB session.
- Preserve immediate safety return and the existing hard timing limits.

Do not resolve this solely by increasing the observation delay. The documented RTC event around 10–11 seconds makes an arbitrary extension particularly unsuitable.

### H1 — Reproducible ext4/probe ordering race

**Verified by an independent in-memory test.**

References:

- `tools/phonewave/phonewave-watch:43–64`
- `tools/boot-watch/boot-watch:73–86`
- `scripts/host/phonewave_monitor.py:75–85`
- Packaged `monitor/monitor.py:111–116,186–189,266–280`

The watch bridge emits `SHELL-READY` before creating `/run/usb-ready`. The kernel-watch forwarding loop checks that file on a one-second cycle.

The host sends its probe after just 250 milliseconds.

Consequently, the following ordering is possible:

1. The host receives `SHELL-READY`.
2. The ACM probe runs and returns `P9END`.
3. The kernel-watch forwarding loop wakes.
4. The expected historical ext4 probe failure arrives.
5. The monitor rejects it because `self.end` is already true.

I exercised the packaged monitor using the existing test fixture data in memory.

| Event ordering | Actual result |
|---|---|
| Expected kernel records, then probe | `complete=True`, no errors |
| Probe ending before expected kernel records | `complete=False`, `storage abort` |

The existing PTY fixture supplies the expected kernel records before the probe response. It misses this ordering.

**Required correction:** establish deterministic ordering between the initial kernel-watch backlog and the fixed probe, or explicitly accommodate a delayed historical event while preserving strict rejection of duplicate and unrelated filesystem events. Add regression coverage for both orderings.

### H2 — `SHELL-READY` is premature

**Verified by source inspection. Physical manifestation remains inaccessible.**

References:

- `tools/phonewave/phonewave-watch:25–41,55–64`
- Packaged `hook/phonewave-init:77–115`

The bridge establishes UDC configuration and existence of the ACM character device. It does not establish that an interactive shell is accepting commands.

The rescue init performs additional work after binding the gadget, including network configuration, Dropbear startup and filesystem setup. Only at line 114 does it launch the interactive shell.

Additionally, failure to start FunctionFS fastboot removes that function at line 96. Init can continue with ACM and ECM available.

Therefore:

- ACM configuration does not prove fastboot availability.
- The shell-ready marker does not prove command consumption.
- A successful ACM path cannot independently establish a working rescue interface.
- An early monitored reboot command could encounter a shell that is not yet available.

**Required correction:** establish actual command readiness and independent rescue-interface readiness. Test delayed shell startup and missing FunctionFS explicitly. Preserve owner Power recovery for an unavailable console.

### H3 — Operation scope and host orchestration are incomplete

**Verified.**

References:

- `reports/phonewave-berlna-readiness-review.md:168–210`
- Packaged `hook/phonewave-init:29–37,94–115,128–139`
- Packaged `monitor/monitor.py:19–25,216–225,288–294`
- `reports/phase-9-boot24-operation.md:60–80,93–103`

Section 5 correctly identifies the exact artifact, proposed boot command, target, single-attempt requirement and most safety limits.

However, the stated exclusions include mounts, partition-content reads, pstore and root. The actual ramdisk automatically:

- Attempts a read-only ext4 root-detection mount against the discovered partition.
- Mounts FunctionFS and other virtual filesystems.
- Attempts a pstore mount.
- Starts an interactive privileged ACM shell and a network rescue service.

The fixed sysfs probe and monitored forced reboot also run through that shell.

The ext4 probe necessarily examines filesystem content. It is an intended component of this candidate and is explicitly required by its monitor.

The plan must distinguish automatic ramdisk behavior from prohibited additional operator actions. If automatic mounts or pstore access are genuinely outside the authorized scope, this candidate requires modification.

The plan also needs to specify the capture/logger contract, monotonic disconnect baseline, arming order and the exact relationship between the monitor and rescue queries. The earlier boot #24 operation record provides much of the missing capture detail.

**Required correction:** reconcile the actual automatic actions with the proposed owner authorization and supply a complete, unambiguous host orchestration contract.

### M1 — Unexpected LUN accepted

**Verified by an independent in-memory test.**

References:

- `reports/phonewave-berlna-readiness-review.md:110–113`
- Packaged `monitor/monitor.py:42–60,182–185,200–203`

The mapping expression accepts LUNs 0 through 5. The returned LUN is recorded without comparison against the stated expected LUN 4.

Changing only the synthetic mapping from LUN 4 to LUN 2 produced:

```text
complete=True
lun=2
errors=set()
```

This does not authorize a write or establish an actual storage target, but it contradicts the documented fixed mapping check.

**Required correction:** enforce the expected LUN if it is part of the qualification, or accurately document the accepted mapping semantics and avoid claiming LUN 4 verification.

### M2 — Poweroff request is not explicitly classified as an abort

**Verified by an independent in-memory test.**

References:

- `tools/boot-watch/poweroff:26–38`
- Packaged `monitor/monitor.py:34–36,111–118,200–203`

Injecting the wrapper's `BERLNA-DIAG: POWEROFF-REQUEST` marker into otherwise valid evidence left `complete=True` with no monitor errors.

The wrapper and kernel backstop provide independent protection. A hardware-protection request should nevertheless invalidate the qualification immediately and remain a failure during replay.

**Required correction:** explicitly classify these protection markers as abort evidence and add a regression test.

### L1 — Poweroff timing description

**Verified.**

References:

- `reports/phonewave-berlna-readiness-review.md:80–86`
- `tools/boot-watch/poweroff:26–38`

The wrapper performs diagnostic collection and contains an explicit one-second sleep before executing forced poweroff. The description of immediate poweroff is imprecise.

**Required correction:** describe the diagnostic delay, possible blocking output and independent kernel fallback accurately.

## 3. Safety subsystem assessment

### Thermal protection — Verified static implementation, qualification incomplete

I verified the following against the actual candidate:

- The CPIO contains the reviewed `phonewave-watch`, `boot-watch`, init and poweroff files byte-for-byte.
- The bridge, init and `/sbin/poweroff` have executable modes.
- Removing the single bridge-launch line reproduces the pinned official init hash.
- The preserved kernel configuration enables `CONFIG_QCOM_TSENS=y`.
- `CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS=5000`.
- The payload DTB contains 32 thermal-zone nodes.
- The host monitor checks eight thermal zones, battery temperature, PM7325 sentinel, ADC bounds, GPU temperature, increasing GPU samples and thermal freshness.

A synthetic GPU sample at 55,000 millidegrees triggered `GPU abort` as expected.

The minimal watch hook is present and its thermal sampling path is intact. The poweroff wrapper handles the documented PID 2 caller path and delegates other callers to BusyBox.

**Inaccessible:** actual physical thermal values, critical-trip behavior, usermode-helper parentage at runtime and physical poweroff completion.

### Read-only storage — Verified r6 identity and policy

References:

- `kernel/phase9/discovery.patch:4–40,95–96`
- `kernel/phase9/discovery.h:4–49`
- `kernel/phase9/discovery-r6.sha256`
- Packaged `hook/phonewave-init:119–139`

The candidate's compressed and decompressed kernel hashes match the reviewed r6 pins.

The policy includes:

- Forced SCSI disk write protection.
- Restricted SCSI command allowlisting.
- Rejection of non-allowlisted UFS device queries.
- The narrow device-initialization exception.
- The restricted final-shutdown powerdown exception.
- Disabled UFS BSG, SCSI SG, RPMB, UFS crypto, DEVMEM and KEXEC configurations checked against the preserved config.

The rescue userspace contains a write-capable fastboot implementation. I verified the pinned binary hash and the presence of its query and flashing command strings. Its storage protection depends on the r6 kernel and the restricted operation scope.

The automatic ext4 detection mount is explicitly read-only. The init also contains conditional writable-root behavior if an installed Phonewave root is found.

**Assumption:** the specified stock f2fs layout produces the expected failed ext4 probe and enters rescue.

**Inaccessible:** physical UFS behavior and the absence of every possible controller-side effect. The result establishes no persistent write readiness.

### USB recovery — Implementation verified, readiness unproven

The packaged init configures `1d6b:0104`, ACM, ECM and FunctionFS fastboot. The logger recognizes the planned Linux identity and limits Phase 9 command forwarding to it.

The pinned rescue binary contains the four requested query identifiers.

**Inaccessible:** physical enumeration, working FunctionFS transactions, display output and response timing. Findings C1 and H2 prevent accepting USB recovery readiness.

### Emergency return — Mechanism present, coordination incomplete

The packaged monitor includes:

- A fixed forced-reboot return command.
- A 20-second handoff window.
- A 55-second return target.
- A bounded return-confirmation interval.
- A 60-second overall confirmation limit.
- Disconnect validation and offline replay.

The documented owner Power fallback remains necessary whenever the verified console is absent or return cannot be confirmed.

The host monitor cannot guarantee that the return command reaches a shell solely from the current readiness marker. Successful physical return also requires the separately authorized Android postchecks.

## 4. Operation-plan completeness

| Requirement | Assessment |
|---|---|
| Exact target, build and slot | Verified in plan |
| Exact image, size and SHA-256 | Verified |
| Exact proposed boot command | Present |
| One attempt, no retry | Present |
| Fresh Android preflight | Present |
| Battery and cool gates | Present |
| Thermal monitoring and deadlines | Present |
| Private capture and exclusive host | Present, sequencing incomplete |
| Exact logger and monitor startup contract | Incomplete |
| Four rescue queries | Listed, execution and validation uncoordinated |
| Owner visual confirmation | Listed, timing uncoordinated |
| Abort and emergency return | Present, readiness race unresolved |
| Full replay and Android postchecks | Present |
| No persistent flash/write authorization | Present |
| Automatic ramdisk actions reconciled with scope | Incomplete |

## 5. Test evidence and sandbox limitations

| Host-only check | Outcome |
|---|---|
| Commit resolution and tracked diff | PASS |
| Package checksum verification | PASS, 20/20 |
| Monitor checksum verification | PASS, 3/3 |
| In-memory monitor generator comparison | PASS |
| `tests/check-phonewave-bootimg.py` | PASS |
| Android v3 layout and EROFS tail offset | PASS, `0x1e94000` |
| Independent FIT component comparison | PASS |
| Kernel decompression and r6 identity | PASS |
| Ramdisk LZ4 decompression and byte comparison | PASS |
| In-memory CPIO hook comparison and modes | PASS |
| DTB comparison against preserved r6 | PASS, only `/chosen/bootargs` differs |
| Shell syntax checks | PASS |
| Synthetic nominal monitor evidence | PASS |
| Synthetic GPU threshold refusal | PASS |
| Delayed kernel-watch backlog | **Reproduced H1** |
| Unexpected LUN acceptance | **Reproduced M1** |
| Poweroff marker acceptance | **Reproduced M2** |
| `python3 -I -B tests/test-phonewave-monitor.py` | **Blocked by sandbox** |

The existing PTY suite stopped at `tempfile.TemporaryDirectory()` because the sandbox provides no writable temporary directory. Its lifecycle and replay tests could not be independently rerun.

The additional monitor checks used the actual packaged Python implementation and existing synthetic fixture data entirely in memory. No device interfaces were opened.

`fdtget` was unavailable. I used a read-only Python flattened-device-tree parser to verify the DTB and FIT contents instead.

I did not rerun QEMU, rebuild the kernel, rebuild the package or independently reproduce the recorded memory-contract execution. The existing packaged contract log passed its checksum and records `GUARDED`.

## 6. Conditions for reconsideration

Before requesting one exact physical RAM-only boot:

1. **Resolve C1.** Provide a bounded rescue-query and visual-confirmation workflow integrated with the monitored return decision.
2. **Resolve H1 and H2.** Eliminate the backlog ordering race and establish actual shell and rescue readiness.
3. **Resolve H3.** Document the complete capture, arming, baseline, query, abort and return sequence. Reconcile automatic ramdisk actions with the exact proposed scope.
4. Correct the LUN validation and hardware-protection event handling.
5. Run host-only regression tests covering delayed backlog, delayed shell, missing fastboot, incomplete queries, query timeout, thermal abort during qualification, late RTC events and return confirmation.
6. Obtain independent review of the material changes and updated hashes. Preserve verified unchanged components where applicable.

A host-only correction may allow the existing boot image hash to remain unchanged. Any ramdisk modification would require a new image identity and corresponding artifact review.

---

**Final verdict: NO-GO for requesting owner approval for boot #25 at commit `15fcba6`.**

The decisive blocker is the absence of a reliable, bounded connection between the required rescue qualification and the automatic three-second return. The reproduced event-ordering race independently warrants correction.

No physical operation is authorized. Owner approval remains a separate mandatory gate. Persistent installation and destructive operations remain **NO-GO**.
