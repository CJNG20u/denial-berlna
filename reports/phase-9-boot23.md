# Boot #23 · r6 result

**Verified** — one approved RAM-only attempt was executed. No retry or
operator-directed partition write was recorded. Controller-internal changes
are **Inaccessible**. See the [RTC write attempt analysis](phase-9-boot24-operation.md). The wrapper SHA-256 matched
`e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072`;
fastboot product was `berlna`; image transfer and boot command returned
`OKAY`. The kernel, DTBs, firmware, and r6 inspector were not rebuilt.

## Inspector marker and userdata

The private ACM capture contains exactly one marker:

`P9-INVENTORY 6 LUNs 77 partitions RO dual-GPT match userdata_offset=15989735424`

**Verified as the r6 inspector's reported result:** it reached the all-six-LUN
success path, counted 77 partitions, matched the reference layout, and
reported read-only, dual-GPT agreement. The source checks paired GPT headers,
header/table CRCs, primary/backup table equality, entry ranges, unique GUIDs,
overlap, exact reference labels/sizes, block and partition read-only state,
and matching sysfs starts/sizes before emitting the marker.

**Userdata:** the marker positively reports byte offset `15,989,735,424`
(LBA `3,903,744` at the validated 4096-byte sector size). The reference table
maps entry 27 on reference LUN `e` to `userdata`, capacity `237,371,371,520`
bytes (`221.069 GiB`). The successful inspector path compares the entry label
and byte length, then verifies sysfs size; the marker itself prints the offset
but not the capacity.

**Important limit:** the capture intentionally contains no raw GPT headers or
entries. Thus the marker and source establish what the inspector checked, but
the individual 77 entries cannot be independently reconstructed from this
capture. Linux enumeration/reference-LUN matching does not establish a
physical write target.

## Offline replay and acceptance

**Verified offline:** the corrected replay imported the packaged classifier
from its sibling directory and processed the existing capture without device
I/O. The 35 expected UFS denial events matched in order before the inventory
marker. After the marker, the capture contains two additional storage-error
records: an attribute query (`opcode 0x04`, `idn 15`, `err=-1`) and an
`ufshcd_update_rtc` caller record. The full-capture classifier therefore
fails closed; the corrected monitor's result is **`storage abort`**, not
accepted inventory.

The capture has 62 thermal records; all met the monitor's numeric channel
checks, with no four-sample rising-GPU pattern. It also has a later 10.149 s
gap between thermal samples, exceeding the monitor's 3 s freshness limit if
the session had continued. No `P9BAT` response or ACM `Rebooting.` confirmation
was captured.

The live host monitor crashed at startup with the exact exception:

`ModuleNotFoundError: No module named 'phase9_events'`

It was launched with Python isolated mode (`-I`), which excluded the packaged
script directory; the monitor added a different, nonexistent relative import
path. The earlier standalone import check manually added the package directory
and did not validate the actual launch mode. The minimal host-only correction
is to launch the unchanged packaged monitor with its sibling classifier
directory explicitly on `sys.path` when isolated mode is used; keep assertions
enabled. This does not require changing or rebuilding the boot image. In the
corrected offline replay,
`send()` wrote only to a private local sink; the simulated `reboot -f` was
**not sent to the phone**.

**Conclusion:** r6's inspector emitted a positive inventory marker, but the
complete capture fails the reviewed monitor/event policy due to the two
post-marker storage errors, and the live monitor never ran. **The inventory
is rejected for operation acceptance.** No new boot is authorized by the
spent one-attempt approval.

## Return and recovery

The owner used the physical Power key. **Verified read-only post-return
checks:** Android boot completed on XT2141-2/`berlna`, the expected
`T1RM33.1-110-17-8-2` build, slot `_a`, and vbmeta matched the private
baseline. Battery health was good at 100%, 28.0 °C. No root, pstore, ADB
reboot, or write was used.

Full Android restoration and recovery after ABL loss remain **NO-GO**.
Persistent installation and emergency-recovery writes require their separate
recovery readiness, exact-target review, and fresh written approval.

The complete 78,897-byte ACM capture remains outside Git; SHA-256:
`c11f036fc465fb6d592af052ff581d832bad59b0dcad32f53a83ace4a9c5482c`.
