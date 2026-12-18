# Permanent Phonewave installation · staged operation and stage 1 approval request

**Status: stage 1 attempts 1 and 2 consumed, both incomplete; a later manual
run of the final release stopped during USB discovery before opening a serial
device (see the post-handover fix in
[phase-4-progress.md](phase-4-progress.md)). The final host-only release is
software-prepared and independently reviewed for handover only (see
[final review](phonewave-installer-final-review.md)), with the subsequent
U-Boot-to-Linux USB discovery correction recorded in the progress checkpoint.
The human owner performs physical operations manually using
[docs/install-berlna.md](../docs/install-berlna.md); no agent device access,
boot, flash, persistent write or retry is authorized by this file.**
Target: the privately identified XT2141-2 RETUS `berlna`, slot A, current
Android `T1RM33.1-110-17-8-2` (Android availability may be affected after the
interrupted userdata attempt; see the Android-unavailable stop condition).

## Attempt 1 outcome (2026-12-18)

Approved stage 1 began once at 18:55:15 UTC with the exact reviewed
`installer.img`. Fastboot reported transfer and Booting OKAY. The host
prebound server served `/table` (200) and `/stream` (200), the guest reached
`INSTALL READY bounded-userdata` and `P10 BINDING six LUNs GPT and userdata
handle verified under lock`, and the reviewed monitor accepted initial
thermal samples. At kernel time 11.241/11.243 s, after 10 LEASE cycles, the
r6 read-only UFS filter emitted the one-shot denied RTC update pair
(`opcode 0x04 idn 15` and `ufshcd_update_rtc`). The monitor rejected that
post-acknowledgement error record and stopped acknowledging; the thermal
witness timed out, the installer was killed by the init watchdog, and the
guest powered off. The server log records `client closed bytes=54526987`
(about 54 MB of stream/table wire traffic), so only an initial prefix of the
`userdata` partition may have been written. The installer kernel permits
writes only inside userdata; `boot_a`, bootloader, GPTs and all other
partitions were not in any write window. The phone enumerated off-mode
(no ADB/fastboot) after power-off. Raw evidence is in private
`../denial-berlna-out/stage1-permanent-20261218T185515Z.eTDBF6/` with a
verified `SHA256SUMS`; it is not committed. The one-attempt approval is
spent. Do not retry without fresh owner approval.

**Attempt 1 correction.** `scripts/host/phonewave_install_monitor.py`
whitelists exactly that ordered two-line RTC filter-denial pair once, after
the 35 initial denials and `INSTALL INIT`, while still rejecting duplicates,
wrong ID/opcode, wrong order and any other error-level record. Its tests
passed and attempt 1's capture parsed with `denials 35, rtc 2`. That host-only
correction was used for attempt 2; the installer image did not change.

## Attempt 2 outcome (2026-12-18)

Owner-approved stage 1 attempt 2 used the same reviewed
`UNREVIEWED-w8gsii1k/installer/installer.img` (`713f524f...`) with the
corrected host monitor. The monitor opened `/dev/ttyACM0` at 20:00:49 UTC;
`INSTALL INIT` appeared at kernel 1.2477 s, `P10 BINDING six LUNs GPT and
userdata handle verified under lock` at 3.4393 s, and the stream progressed
through frame 28,144 / 56,594 at kernel 603.751 s (`bytes=118044491776`,
about 118 GB, 49.7 % of the logical userdata image). The guest emitted 593
LEASE lines; the monitor accepted the first 592 and refused the 593rd. The
guest log has exactly the 35 expected discovery denials and the one-shot RTC
pair.

At the last LEASE, the values were raw ADC7 counts:

| Zone | Raw | ADC7 °C (1024 counts/°C) |
|---|---:|---:|
| xo-thermal | 37,855 | 36.968 |
| quiet-thermal | 31,625 | 30.884 |
| sdm-skin-thermal | 40,022 | 39.084 |
| **chg-skin-thermal** | **40,978** | **40.018** |
| pm7325-thermal | 37,000 | default alarm sentinel |
| qcom-battmgr-bat | 31,000 | 31.0 °C |
| gpuss0-thermal | 39,900 | 39.9 °C (TSENS m°C) |
| gpuss1-thermal | 39,500 | 39.5 °C (TSENS m°C) |

Only `chg-skin-thermal` crossed the old installer ceiling `40960` raw
(40.000 °C; the earlier prose labels "40.960/40.978 °C" treated raw ADC7
counts as milli-°C). The host monitor raised
`installer supervision refused` before sending the ACK, so the witness lease
was not renewed. The monitor wrote `SUPERVISE_FAIL` at 20:10:51 UTC and
stopped capturing; the guest-side power-off after the missing ACK follows
the same fail-closed witness/init path as attempt 1 but was not host-captured
after the monitor closed. **Verified** from the private ACM log and monitor
stderr: the write window was armed only for exact `userdata` LBAs
`[3903744, 61855739)`; no non-userdata write path was active. **Assumption**
the phone powered off as designed; no post-abort enumeration was recorded.

**Thermal correction (source and new host candidate).** The offending
sensor is `chg-skin-thermal`: PM7325B/PM8350B-class ADC7 GPIO2 channel
`0x34b`, stock label `pm7325b_chg_skin_therm` / stock zone `chg_therm` (not
the PM7325 temperature-alarm sentinel or `pm7325b_chg_temp`). Stock Motorola
`thermal-engine-berlna.conf` does not impose a 40 °C ceiling on this
thermistor; it uses it as a weighted input to virtual `BACK_TEMP` for staged
battery current actions, and the stock kernel zone is a `user_space`
placeholder. In the permanent kernel DTB all four board zones have passive
trip `45000` and critical trip `60000` in ADC7 raw units; `chg-skin` also
has charge-current cooling trips `37888`→3.0 A, `39936`→1.5 A and
`41984`→0.5 A from the stock seven-level table. At 40,978 raw the kernel had
already reduced charging and was below its `45000` passive and `60000`
critical trips, so the old `40960` installer guard was below the hardware
operating envelope.

The installer board ceiling is now `45000` raw (`43.945 °C`, the kernel
passive trip) in both
`tools/standalone/physical-abi.h` / `kernel/phase9/physical-window.h` and
the host `scripts/host/phonewave_install_monitor.py`; samples above 45000
fail closed. This is per-zone board policy with the same `10240` lower
bound. Battery remains `10000–<40000` (°C-equivalent m°C), the PM7325 alarm
remains exactly `37000`, GPU zones remain `10000–<55000` with the rising
four-sample rule, the kernel critical trip remains `60000`, and the exact
userdata write range, FUA/session/epoch checks and all protected partitions
are unchanged. The host monitor and kernel guard now enforce identical
limits.

**Resume determination.** No incremental-resume feature is needed or safe
to infer from a partial partition: the installer always starts at byte 0,
authenticates the full frame table/stream and verifies every readback byte;
each 4 MiB write is FUA and accepted only inside the exact userdata window.
The existing host integration test already exercises interruption after the
first frame followed by a fresh authorized generation writing from zero and
preserving protected bytes. Attempt 3 should therefore be a fresh full
rewrite from byte 0 after revalidating identity/GPT/UUID, under a new exact
approval and new image hash; the existing partial userdata prefix is
discarded/overwritten, not resumed. Attempt 2 averaged about 196 MB/s over
the write-progress interval (118 GB in 602.5 s), so a full write is projected near 20 min,
inside the 3600 s kernel write session and 4500 s init deadline; readback
duration remains unmeasured (**Assumption**). No other partition was in any
write window.

**Owner objective and accepted consequences.** Permanent standalone Denial
Mobile on this experimental spare phone. The owner accepts loss of Android,
Magisk and all userdata, and does not require restoration to the previous
Android version. The old `UNREVIEWED-w8gsii1k/` pair is preserved as the
attempt 1/2 artifact. The new host-only `UNREVIEWED-dgcirx7i/` installer
candidate uses the same `boot_a.img` and updated kernel thermal guard; it
has not yet received independent review or physical approval.
The clean operator release is packaged at private
`../denial-berlna-out/phonewave-berlna/release/berlna-standalone/` with
`installer.img`, `boot_a.img`, `userdata.ext4`, `install-berlna.py`,
`README.md` and `SHA256SUMS`; the manual procedure and recovery steps are
in [docs/install-berlna.md](../docs/install-berlna.md). Independent software
review at source commit `ab99edf8` returned **GO for software
preparation/handover only** (`SHA256SUMS`
`d192f9cfcf8f1c39760a9c328343db369ec3a5dd2b2e70d89b71bb29bce54002`); it grants
no physical-operation authorization.

## 1. Critical blocker disposition

| Item | Disposition |
|---|---|
| Exact stock 17-8-2 `boot` | **Not a brick-prevention blocker for this objective.** It is required only to reconstruct the previous Android 17-8-2 installation, which the owner does not require. Emergency recovery of Denial with ABL reachable uses manual bootloader entry plus the preserved RAM images; it does not depend on the installed Android boot image. |
| Official Motorola 17-12 firmware as emergency alternative | **Verified offline (Phase 4.6; package unchanged).** Complete official `T1RMS33.1-110-17-12` Software Fix package: 26/26 manifest MD5s, AVB signatures under the same key, `boot`/`vendor_boot`/`dtbo` hashes, all four super hashtrees and all 38 GPT partition sizes verified. It is a valid emergency restore target **to 17-12**, not 17-8-2. Rollback compatibility: installed AVB rollback 34 and HAB 34 → package 37/37; newer 240717 bootloader is not older than installed 240529, anti-rollback sum remains `009`, so the move is forward-compatible. **Limitations:** one-way move (return to 17-8-2 is blocked after it); both `flashfile.xml` and `servicefile.xml` flash `gpt.bin` and `bootloader.img`, which if interrupted has no verified blankflash recovery; both erase `carrier` and `ddr`, and `flashfile.xml` also erases `userdata` and `metadata` (owner data loss already accepted); Software Fix behavior on this unlocked/Magisk-patched unit is untested; offline HAB root trust is not independently established; using it changes ABL, so the captured ABL memory-map evidence no longer describes the running loader. It is **not required** for stage 1 and is not a substitute for preserving ABL/GPT/slot metadata. |
| Forced reset and recovery timing | **Resolved from existing physical evidence as far as brick prevention requires.** Holding Power until the phone restarts was physically performed by the owner in boots 1–3 (Phase 5D `ro.boot.bootreason=hardware_reset`, Phase 5F and subsequent returns) and the owner recovered the unit with the physical Power key after boots #18, #23 and #26. Manual bootloader entry using Power + Volume Down was performed in R3/R3c and again for boots #24, #26 and #27. The exact hold duration in seconds was not measured; the operational requirement is simply that the owner remains present and holds Power until the power cycle, then uses Power + Volume Down for bootloader entry. Stage 1 needs no timed software recovery window: the installer powers off on completion or any stop, and the host has no device-write authority. |
| Physical FUA, write duration and live monitor behavior | Fail-closed physical unknowns, not additional pre-approval blockers. The reviewed installer refuses to arm before any write if physical FUA is absent, the thermal witness is not fresh, the six-LUN GPT/bindings/UUID do not match, or the host stream is invalid. Duration is bounded by the 3600 s kernel session and 4500 s init deadline; expected write/readback time remains an Assumption with no measured physical throughput. |
| Reviewed installer and permanent images | `UNREVIEWED-w8gsii1k/` was the attempt 1/2 pair and is preserved. The final release `release/berlna-standalone/` reuses `UNREVIEWED-dgcirx7i/`: `boot_a.img` is byte-identical, while `installer.img` changes only by the rebuilt kernel with the 45000 ceiling. Both manifests, stream pins, host checks and independent software handover review (`ab99edf8`) pass. Physical operations remain owner-controlled and require the applicable gates. |

**Genuine brick-prevention boundary.** Never touch bootloader firmware, GPT,
`vbmeta*`, the active slot, `super`, `metadata`, `boot_b`, `vendor_boot`,
modem/radio firmware, calibration or device identity. Both destructive
operations in this plan touch exactly one declared target: userdata first,
`boot_a` only in a later separately approved stage. Loss of ABL or its USB
transport remains unrecoverable on this unit; nothing here reduces that risk.

## 2. Pinned artifacts (private, outside Git)

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Attempt 1/2 `UNREVIEWED-w8gsii1k/installer/installer.img` (preserved) | 29,609,984 | `713f524f1f9745d83bbc381100d9bde0b99ff76f512ebea6bd8d118727ef0e1e` |
| New `UNREVIEWED-dgcirx7i/installer/installer.img` | 29,609,984 | `f453cb2cdcc6ad769773c424d38474c556659bb56840b5774936c97a9f806128` |
| `boot_a/boot_a.img` (unchanged) | 29,609,984 | `f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882` |
| `permanent-host/userdata.ext4` (logical store) | 237,371,371,520 | `fe8caf88f7357e25ce88a4688ca7cd5da0dd22b8c9cba0ef67f2d4d102286166` |
| authenticated wire stream (`--phonewave` table/wire pins) | 4,838,579,242 | table pin `2d04dc79...`; wire pin `51fba348...` |

**Essential host checks performed 2026-12-18:** `sha256sum -c SHA256SUMS`
passed for both `installer/` and `boot_a/`; direct `sha256sum` of
`installer.img` and `boot_a.img` matched the pins above;
`python3 -I -B scripts/host/standalone_install.py ../denial-berlna-out/phonewave-berlna/permanent-host --phonewave --check-only`
passed with `PASS authenticated table and wire pins, bytes=4838579242`; and
`userdata.ext4` hashed to the pinned full logical digest. No phone access
occurred for these checks.

## 3. Stage 1 · destructive userdata write only (approval requested)

**Exact operation:** one manually entered bootloader session, one `fastboot
boot` of the RAM-only installer image, and the persistent rewrite of the
logical 237,371,371,520-byte `userdata` partition performed automatically by
that boot.

- **Artifact and manual command** from the repository root (final release,
  independently reviewed for software handover only):
  `fastboot boot ../denial-berlna-out/phonewave-berlna/release/berlna-standalone/installer.img`
- **Automatic behavior inside that boot (actual order):** verify all six
  mirrored GPTs, userdata UUID and target geometry; start the eight-zone
  thermal witness and wait for host acknowledgement/guard readiness; launch
  the installer; open the exclusive userdata descriptor and repeat six-LUN
  binding under the held handle; download the pinned frame table over
  isolated NCM from host `172.16.42.2:8080`; arm the bounded kernel session;
  open the authenticated stream and write only userdata LBA range
  `[3903744, 61855739)` in ≤4 MiB FUA requests; flush; read back and verify
  every frame; finish the thermal lease; revalidate completion in the kernel;
  emit `P10 INSTALL verified ...` (informational after the witness exits) and
  the direct `P10 INSTALL COMPLETE readback=verified` trailer; and power off.
  The reviewed kernel control device is absent unless the image's compiled
  gate token is on the command line; it permits only the exact userdata range
  and closes on refusal, stale thermal evidence, reset/error, transport loss
  or deadline.
- **Host command (single manual runner):**
  `python3 -I -B "$PKG/install-berlna.py" "$PKG"` with
  `PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"`.
  The full operator guide is [docs/install-berlna.md](../docs/install-berlna.md).
  Before first use the complete release `SHA256SUMS` must be verified; the
  runner requires the manifest, checks the image/store pins, preauthorizes
  host `ip` use, waits for one new installer USB ACM device (identity
  `1d6b:0104`, exclusive ownership), binds the new NCM interface to the same
  USB parent, configures only `172.16.42.2/24` on that interface, and starts
  the stream server fixed to `172.16.42.2:8080`, peer `172.16.42.1`, bound to
  that interface, with single-shot `/table` then `/stream`. It does not run
  `adb` or `fastboot` and never writes the phone.
- **Host supervision:** the runner preserves the raw private ACM log,
  checks the exact ordered 35 UFS denials and the same per-zone thermal limits
  as the kernel (board ceiling 45000, battery <40000, critical 60000
  unchanged), revalidates the same new USB ACM/NCM pair before every ACK,
  and acknowledges each unpredictable LEASE challenge over the serial link
  before the kernel renews the 3 s thermal lease. No ACK means no renewal.
  The ACK path is consequential: each ACK permits the device side to continue
  writing until the lease expires. Keep the host awake and exclusive; no
  competing tty/serial/fastboot/network consumer is permitted.
- **Protected for this operation:** all 76 other partitions, including
  `boot_a`, `boot_b`, `vendor_boot`, `vbmeta*`, `super`, `metadata`, `radio`,
  modem/DSP/Bluetooth firmware, bootloader chain, calibration, persist and
  identity partitions; both GPTs; the active slot. This request contains no
  `fastboot flash`, erase, format, slot change, reboot, ADB, mount, shell,
  Android restoration or partition-table command. Android becomes
  potentially unusable from the first userdata write, as accepted.
- **Preconditions before the single attempt:** fresh owner-authorized
  read-only Android preflight matching identity, build, slot A, vbmeta
  baseline, unlocked/orange, healthy battery >60 % below 40 °C, charger
  ≤30.5 °C, XO ≤30.0 °C and cool gate; exclusive host USB; known-good cable;
  owner present with the demonstrated Power-key recovery; no competing USB/
  ACM/serial/fastboot consumer; both package manifests and the stream pins
  rechecked; one manual bootloader entry after owner confirmation. If Android
  cannot start after the interrupted attempt, those Android-only preflight
  items are unavailable: **STOP** and do not substitute unverified values
  until an independently reviewed replacement preflight exists. One attempt
  only; no retry.
- **Success evidence:** ordered binding record, monotonic complete write
  progress and readback progress to all 56,594 frames / 237,371,371,520 bytes,
  and the direct `P10 INSTALL COMPLETE readback=verified` trailer after the
  finish lease; full private host log replay and clean guest power-off. The
  `P10 INSTALL verified` kernel line is informational only because the
  witness has already exited when the installer prints it. Admission
  accounting alone is not durable success.
- **Failure handling:** stop at any refusal, mismatch, thermal/battery/
  transport error, missing or reordered kernel record, host log gap, stream
  error, timeout or unexpected output. The installer refuses before arming
  when the binding, FUA or thermal gate fails; any later failure closes the
  write window and powers off. Do not retry. Preserve logs; if the phone does
  not power off, hold Power until it restarts. **Assumption, conditional on
  the failure mode:** targeting only `userdata` leaves ABL, fastboot, GPT and
  `boot_a` untouched, but a failure does not guarantee transport or loader
  availability. Any recovery write requires separate review and approval.

**Owner approval requested (stage 1 only):** explicit written approval of
this exact `installer.img` hash, one `fastboot boot`, the automatic persistent
userdata rewrite on the privately identified XT2141-2 RETUS berlna slot A,
the host stream server/supervisor and the protected-partition list above. No
later stage is included in this approval.

## 4. Later stages · separate approvals required

1. **Stage 2 · verify Denial from internal storage (RAM-only temporary boot).**
   After stage 1 success is recorded, request fresh approval for one
   `fastboot boot ../denial-berlna-out/phonewave-berlna/release/berlna-standalone/boot_a.img`
   without flashing it. That permanent image's installed init revalidates the
   six LUNs/GPT/userdata identity, binds the root, mounts the installed ext4
   root, supplies the FIT firmware by read-only bind mount and starts systemd
   from `userdata`. This leaves `boot_a` unchanged but is **not read-only**:
   the installed userspace may replay the ext4 journal or grow the filesystem,
   modifying installed `userdata`. Accept stage 2 only after Denial starts
   from internal storage and the session is observable; return with `reboot
   -f` or the physical Power key. If it fails, stop and do not proceed to
   stage 3; recovery writes require a separate reviewed approval.
2. **Stage 3 · replace only `boot_a`.** Only after stage 2 verification,
   request a separate owner approval for one explicit fastboot write of the
   same `boot_a.img` to partition `boot_a`. Before writing, recheck with
   read-only fastboot commands: one device, product `berlna`, unlocked state
   `yes`, `current-slot: a`, `has-slot:boot: yes`,
   `partition-size:boot_a = 100663296`, and the exact artifact SHA-256
   `f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882`;
   manual bootloader entry demonstrates loader/fastboot access. Do not write
   `boot_b`, `init_boot`, `vendor_boot`, `vbmeta`, `super`, GPT, modem or
   firmware; never change slots. **Assumption, conditional on the failure
   mode:** targeting only `boot_a` supports the expectation that the loader
   and fastboot remain intact, but it does not guarantee transport
   availability or recovery after every failure. A recovery reflash of
   `boot_a` is another persistent write requiring separate review and
   approval. Verification is the successful disconnected cold boot of the
   permanent image plus the artifact write status; no exact fastboot content
   readback is claimed.
3. **Stage 4 · cold boot.** Power off, disconnect USB, and cold start from
   `boot_a`. Accept when Denial reaches its graphical session from internal
   storage, sustained thermal protection is active (no thermal STOP or
   unexpected power-off during a short responsive session), and a home marker
   persists across another disconnected boot. If startup fails, force-reset
   with Power and use bootloader fastboot for separately reviewed recovery of
   `boot_a`; no automatic slot fallback, retry or Android restoration is part
   of this plan.
