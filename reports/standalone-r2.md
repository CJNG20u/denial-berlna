# R2 · Android read-only target identity

**Complete, approval spent** for one XT2141-2 berlna, RETUS 17-8-2, slot A.
Use scripts/host/standalone-identity.py with the explicit R2 flag. Require
owner present, exclusive USB, the existing authorized Android transport
and existing superuser access. No privilege changes or new grant. Android
or its privilege manager may log reads independently.

Reuse the R1 transport, serial, completed startup, build, slot, HAB,
bootloader, unlocked/orange, vbmeta and battery checks (healthy, above
60%, 10 to below 40 °C). Check both by-name paths, UFS ancestry, LUN,
partition index, block sizes and geometry before and after the reads.
Read only the first 24576 bytes of each of the LUN 3 and 4 parent disks
for primary GPT metadata. Verify CRCs, entries and bounds, compare the
private #24 userdata UUID, collect boot_a UUID and compare the on-device
SHA-256 of boot_a to the existing patched backup. Save only a private
host identity record, no raw tables or partition images. No userdata
content, R1 recapture, reboot, mount, repair, slot change or write.
Stop at mismatch, inaccessible evidence, timeout (10 seconds per command)
or disconnect. No retry.

**Limit** — preliminary binding only. The final checked descriptor and
both GPTs must be revalidated at the point of any future authorized write.

**Independent Codex verdict** — READY TO REQUEST OWNER APPROVAL for R2
only at 66c97fe5b77e3a1837ad12524ea34c4c35a0c226 versus 954f8b3.
The reviewer ran tests/test-standalone-identity.py on the archived
commit, checked reference nodes, capacities and patched boot digest,
and confirmed the read and retention scope. No device access.
Script SHA-256 e2b271cd326572a3e16b33d0e22db683278c3ded4690e63a5416fe4a6e9d9b2e.

**Verified** — executed once at d162633 with the unchanged reviewed script.
Both primary GPT CRC checks and repeated Android transport, geometry,
identity and battery checks passed. LUN 3 entry 19 (boot_a) was
100663296 bytes, LBAs 163552–188127. Its digest matched the patched
backup. LUN 4 entry 27 (userdata) was 237371371520 bytes, LBAs
3903744–61855738, with the same private UUID as boot #24. No retry,
mount, reboot, userdata content read or phone write. Backup GPTs were
outside R2 scope.
