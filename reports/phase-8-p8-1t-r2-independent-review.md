# P8-1T revision 2 independent review

Codex CLI reviewed 770dbdd and 1ec1882 against cbdc312, including the
diagnostics introduced at 19c89ad. **GO for host packaging only. Physical
boot NO-GO.** Scope is the display-only thermal variant in run
`20261216T031952Z-770dbdde7263-thermal` with the eleven reviewed digests.

## Verified on the host

- Reused the clean 770dbdd build. Checked RESULT, runner.log, INPUTS,
  SHA256SUMS and outputs.sha256. The inputs file itself matches the build
  commit before the 1ec1882 repin. The 5H config matches its recorded hash.
  The image contains the ADC7 timeout diagnostic. Running
  `scripts/host/image-buildid-digest.py` yielded the pinned masked hash
  `ab299ec562ebb25d5f4b7551f0358dc9de05e6f15559fa2d00418583d0913e36`.
  No second kernel build was needed. Compared with the 60a2584 refgen run,
  config and display-thermal DTB are byte-identical. Sorted System.map
  names differ only in literal numbering and ADC5 initcall line 936 to 956.
- `tests/check-phase8-thermal.sh` passed. The mock compares the extracted
  Perpetua 0c4e7e76 routine before and after patching with LineageOS
  78ec2cb0. Both patched and downstream read the correct value at 2 and
  40 ms, time out with -110 on no completion, and return -5 on fault,
  missing EOC or configuration failure. Reads, values and lock balance
  agree. The old routine accepted stale zero on late, absent and spurious
  completion. The new 501 ms wait applies to the thermal build only.
  The test models isolated requests, without real PMIC or IRQ timing.
- SCALE, schema and 25 rejected mutations per composition passed. Four
  zones, 45000 passive and 60000 critical thresholds in ADC table units,
  three cooling policies and the 5000 ms emergency fallback remain intact.
  See the fault limitation below.
- Re-ran `phase8-supplier-gate.py` on all four saved DTBs with the pinned
  tree and run config. All 14 suppliers passed each time. The always-on
  refgen, MSM KMS, DSI and Tianma support remain as previously reviewed.
- `scripts/host/phase8-initramfs.sh` reproduced r4 byte for byte.
  `tests/check-phase8-initramfs.sh` passed static checks and all three
  QEMU cases, including PID 1 power-off passthrough. Initial sandbox
  attempts blocked newuidmap and LeakSanitizer. Both suites passed on rerun
  outside the sandbox.
- Additional QEMU virt probe with the Phase 7 emulation kernel and a
  temporary alternate init appended to r4 started the unchanged watch.
  A priority 4 sentinel appeared in /run/kwatch. A guest-only core pipe
  invoked the unchanged wrapper as a kernel helper. POWEROFF-REQUEST
  and POWEROFF-STATE appeared before Power down about one second later.
  This exercises the PID 2 branch with no zones. The actual thermal path
  follows Perpetua kernel/reboot.c and kernel/umh.c via UMH_WAIT_EXEC
  and CLONE_PARENT. PID 2 alone cannot identify the cause.
- Independently hashed seven inputs and the newline-stripped cmdline.
  Two identical `P8_VARIANT=p8-1t scripts/host/phase8-package.sh validate`
  runs verified the three derived outputs and FIT contents. All 11 match
  the draft and pins. Placement passed with ABL relocation still guarded
  at runtime. The seventh-boot run was rejected on image mismatch.
  `tests/check-phase8-package-variant.sh` passed with P8-1 run
  `20261216T003124Z-434ceb1962b2` and the above run, including refusal of
  the throwaway test identity's P8-1 record. Existing P8-1 stayed unchanged.
- UFS host support remains off. Payload changes only bootargs from the
  reviewed DTB. UFS, GPU, eFuse and SPI13 remain disabled, framebuffer on.
  No RAM root or USB networking requested. New diagnostics use RAM,
  kernel logging and consoles. No persistent storage path was added.

## Limits for the owner

**Verified** in Perpetua 0c4e7e76, drivers/thermal/thermal_core.c lines
220–287 and 552–578 and thermal_core.h lines 171–172. A failed ADC read
propagates through adc_tm5_get_temp. It skips trip evaluation and leaves
the prior temperature unchanged. Consecutive non-EAGAIN errors increase
the retry delay from 250 ms by half each time. At HZ=1000 the 16th
consecutive failed update exceeds the 120 s delay limit and disables
that zone, even with a critical trip. A successful update resets backoff.
The five-second fallback applies after a protection trigger. It cannot
protect against missing measurements. This existing kernel policy now
also applies to timeout and missing EOC. The short diagnostic requires
valid readings. Treat missing, failed or disabled zones as grounds to
stop. A single good sysfs sample does not establish continued protection.

**Assumption** for packaging is the limited diagnostic scope of the
seventh-boot procedure. Watch labels count sampling iterations. ADC waits
and console writes can delay them. ACM delivery depends on USB readiness.
**Inaccessible** here are live capture, actual shutdown, the previous reset
cause and native panel takeover. No sustained-use conclusion follows.

**Verified** the unsigned external record `$OUT_DIR/p8-1t-r2-review`
passed the structural parser with signer identity `owner` and SHA-256
`503d39ed026fb64ae7c6dc035f1b3c1fbe9a2e408083f05d787a57469b29ec9a`.
Owner signature and packaging remain open. Full restore remains NO-GO.
Recovery readiness must be satisfied and recorded, a fresh baseline
separately authorized, and the exact final image and operation approved
in writing. Prior approvals do not carry over. No owner key use, candidate
package, device access or CI run in this review.
