# P8-1T-ADSP · Copying the phone's own ADSP firmware (owner procedure)

**Owner-run, read-only.** The owner chose (2026-12-16) the exact stock ADSP
firmware of the installed `T1RM33.1-110-17-8-2`, copied from
`/vendor/firmware_mnt/image`. These commands only list and read files on the
running stock Android. They do not reboot, remount, root, write or change
any setting. An agent never runs them. Raw output stays private.

The firmware is proprietary. It lives only in
`../denial-berlna-out/firmware-adsp/17-8-2/` (mode 0700), never in Git and
never on GitHub. The repository holds only SHA-256 digests
(`tests/fixtures/adsp-17-8-2.sha256`), as it already does for 17-12.

## 0. Preconditions

- The phone runs normal stock Android: the installed build, the usual slot,
  USB debugging authorized for this host.
- Run the commands in Fish, from the repository root.

## 1. Identify the build and list the files (read-only)

```fish
set out ../denial-berlna-out/firmware-adsp/17-8-2
mkdir -p $out; chmod 700 $out
adb shell getprop ro.build.fingerprint | tee $out/../17-8-2-fingerprint.txt
adb shell getprop ro.boot.slot_suffix
adb shell 'mount | grep firmware_mnt'
adb shell 'ls -l /vendor/firmware_mnt/image/ | grep -iE "adsp|battmgr"' | tee $out/../17-8-2-listing.txt
```

Expected: a fingerprint containing `T1RM33.1-110-17-8-2`, a read-only
(`ro`) mount, and `adsp.mdt`, `adsp.b00` … `adsp.bNN` and the `*.jsn` files.

**Stop and report, copying nothing, if any of these happens:**

- `Permission denied`. Reading as root (`su`) would be a separate owner
  decision. Do not improvise.
- Any file named `adsp2.*` appears. The stock `qcom,msm-adsp-loader`
  selects `adsp2` instead of `adsp` when the `adsp_variant` eFuse bit equals
  0x04 (`adsp-fw-bit-values = <0x04>`). The 17-12 package has no `adsp2`. If
  the phone has one, which image Android boots cannot be decided from the
  host.
- The fingerprint is not the installed 17-8-2 build.

## 2. Copy (read-only pull)

```fish
for f in (adb shell 'cd /vendor/firmware_mnt/image && ls adsp.mdt adsp.b[0-9][0-9] adspr.jsn adsps.jsn adspua.jsn battmgr.jsn' | string trim)
    adb pull /vendor/firmware_mnt/image/$f $out/$f; or break
end
chmod 400 $out/*
ls -l $out | count
```

## 3. Host verification (no device)

```fish
python3 -I scripts/host/adsp-firmware.py inspect $out
python3 -I scripts/host/adsp-firmware.py compare ../denial-berlna-out/firmware-adsp/17-12 $out
python3 -I scripts/host/adsp-firmware.py pin --release 17-8-2 $out
python3 -I scripts/host/adsp-firmware.py check --release 17-8-2 $out
```

`inspect` refuses the copy unless all of these hold:

- every program-header segment is present at its exact size, with no extra
  segment file;
- the signed SHA-384 table matches every segment;
- the RSA-PSS signature verifies;
- the chain ends in the pinned Motorola Root CA 723, which the phone's own
  ABL, XBL, TZ and HYP also carry;
- the attestation fields are SM7325 / OEM 0x02E8 / production;
- the image fits the `adsp@86700000` carve-out;
- the charger-domain evidence strings are present.

`pin` writes digests only and never overwrites existing pins. Then follow
[the pinning steps](../reports/phase-8-adsp-ownership.md#pinning-after-the-owners-copy) and the [review packet](../reports/phase-8-p8-1t-adsp-candidate.md).
