# Install Denial Mobile on Motorola Edge (2021) berlna

This is the manual, AI-free installation procedure for the XT2141-2 RETUS
`berlna` with an unlocked bootloader and healthy slot A. Run host commands
from the repository root unless noted. The host scripts use only Python 3,
standard Linux `ip` and the package itself; no OpenCode/Codex/Claude agent is
needed.

The phone operations are deliberately manual. The host script never runs
`adb` or `fastboot` and never writes the phone. You run the `fastboot boot`
and `fastboot flash` commands yourself.

## Package

Release directory (private, outside Git):

```sh
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
```

| File | Bytes | SHA-256 |
|---|---:|---|
| `installer.img` | 29,609,984 | `f453cb2cdcc6ad769773c424d38474c556659bb56840b5774936c97a9f806128` |
| `boot_a.img` | 29,609,984 | `f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882` |
| `userdata.ext4` (official Denial Mobile 2026.12.06 image, full logical userdata) | 237,371,371,520 | `fe8caf88f7357e25ce88a4688ca7cd5da0dd22b8c9cba0ef67f2d4d102286166` |
| host helpers | — | `install-berlna.py`, `phonewave_install_monitor.py`, `phase9_events.py`, `standalone_install.py`, `standalone_index.py`, `standalone_stream.py`, `SHA256SUMS`, `README.md` |

Optional host integrity check (hashes every byte, including the large sparse
userdata image, so it takes a few minutes):

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
(cd "$PKG" && sha256sum -c SHA256SUMS)
```

A quicker preflight is built into the installer script:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
python3 -I -B "$PKG/install-berlna.py" --check-only "$PKG"
```

## Before you start

- Keep the phone cool, on a ventilated surface, with a known-good USB data
  cable and battery above 60 % (below 40 °C). Close Android apps, leave the
  display off, and do not use another USB serial/fastboot/network tool during
  the installation.
- Installation will erase Android and all userdata on `userdata`. It writes
  only `userdata`; the bootloader, both GPTs, `boot_a`, `boot_b`,
  `vbmeta*`, `super`, metadata, modem/DSP/Bluetooth firmware and calibration
  are not in any write window.
- The installer refuses to write if the target binding, GPTs, exclusive
  descriptor, FUA, thermal witness or stream authentication fails. Stop at the
  first error, do not retry blindly, and keep the private capture directory.

## 1. Install userdata (one supervised attempt)

Open two terminals in the repository root.

### Terminal A — start the host server and thermal monitor

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
python3 -I -B "$PKG/install-berlna.py" "$PKG"
```

The script validates the package and starts the authenticated stream server.
Wait until it prints:

```text
HOST READY - now enter bootloader manually and run in another terminal:
...
Waiting for installer USB NCM and ACM ...
```

Keep Terminal A open. It prints progress percentages, write/readback frame
counts, live thermal temperatures, and the final verification result. If it
asks for permission to configure the new USB NCM interface, it prints the
exact `sudo ip ...` command to run in another terminal; run that command and
the script will continue automatically.

### Terminal B — put the phone in bootloader manually and boot the RAM installer

With the phone powered off, hold **Power + Volume Down** until the bootloader
screen appears. Connect the USB cable, then run:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot devices
fastboot boot "$PKG/installer.img"
```

`fastboot devices` must show exactly one device. Do not run the `fastboot boot`
command more than once.

Watch Terminal A. A successful installation ends with:

```text
INSTALLATION VERIFIED: write accepted and full readback verified; write_frames=56594/56594 readback_frames=56594/56594
```

and the phone powers off. The script also prints the private capture directory
containing `acm.log` and `run.log`; keep that directory. On any `FAILED:` line
or early stop, do not retry: press/hold Power until the phone restarts or
powers off, then use the emergency instructions below.

## 2. Verify standalone startup without flashing `boot_a`

This boots the permanent image once from RAM. It does **not** modify `boot_a`
or any partition. Wait until the phone has powered off after stage 1.

Enter bootloader manually with **Power + Volume Down**, connect USB, then run:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot devices
fastboot boot "$PKG/boot_a.img"
```

Watch the phone screen. Accept stage 2 only when the Denial Mobile home screen
starts from internal storage and the session is visible. If it does not start,
stop here and do not proceed to stage 3.

To return to the bootloader for stage 3, hold Power until the phone
power-cycles, then hold **Power + Volume Down** to enter the bootloader again.

## 3. Flash `boot_a` (only after stage 2 succeeds)

In the bootloader with exactly one device visible, verify the target and write
only `boot_a`:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot devices
fastboot getvar product
fastboot getvar current-slot
fastboot getvar has-slot:boot
fastboot getvar partition-size:boot_a
sha256sum "$PKG/boot_a.img"
fastboot flash boot_a "$PKG/boot_a.img"
fastboot reboot
```

Before flashing, confirm: product is `berlna`, current slot is `a`,
`has-slot:boot` is `yes`, `partition-size:boot_a` is `100663296` bytes
(`0x6000000`), and `boot_a.img` SHA-256 is
`f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882`.
Never flash `boot_b`, `init_boot`, `vendor_boot`, `vbmeta`, `super`, GPT,
modem or firmware, and never change slots.

After `fastboot reboot`, verify the disconnected cold start: disconnect USB,
power the phone off, and start it normally. The Denial Mobile home screen
should appear from internal storage; a new home marker should persist across
another disconnected boot.

## Emergency recovery

### If stage 1 fails or is interrupted

- The installer's write lease expires within 3 seconds of lost host
  acknowledgement; the kernel witness/init path kills the installer and
  powers off. If the phone does not power off, hold **Power** until it
  restarts.
- Do not retry the installation. Keep the capture directory from Terminal A.
- No partition other than `userdata` is in the write window. Manual
  bootloader entry remains `Power + Volume Down`; check it with:

```sh
cd /path/to/denial-berlna
fastboot devices
fastboot getvar product
fastboot getvar current-slot
fastboot getvar has-slot:boot
fastboot getvar partition-size:boot_a
```

- After the first write, old Android userdata is gone and Android is not
  expected to boot. Do not switch to slot B and do not flash bootloader,
  GPT, `vbmeta*`, modem or firmware images. Preparing another install
  attempt requires a fresh reviewed package and explicit approval.

### If stage 2 standalone startup fails

- `boot_a` was not written. Hold **Power** until restart, enter bootloader
  with **Power + Volume Down**, and verify `fastboot devices` still lists the
  phone.
- Do not run the stage 3 flash. Preserve the phone in bootloader/fastboot,
  record whether it reached Denial, and recover with a corrected `boot_a.img`
  or a new approved package; do not flash other partitions.
- The preserved #17 RAM image
  `../denial-berlna-out/milestone-boot17/package/chainload-phase8-p8-g2-UNSAFE.img`
  can provide a read-only diagnostic console with UFS disabled, but it
  cannot repair the store. It is not a substitute for a verified repair path.

### If a `boot_a` write fails or the permanent image does not cold-boot

- A failed `boot_a` write leaves the loader and fastboot intact because only
  `boot_a` is targeted. Enter bootloader with **Power + Volume Down** and
  check `fastboot devices` and the variables above. Reflashing that same
  `boot_a` partition with a verified `boot_a.img` is the recovery path; do
  not write any other partition and do not switch slots.
- If `boot_a` was replaced and the image is bad, fastboot remains the
  recovery interface. Restore a corrected `boot_a.img` only after review, or
  use a separately approved restore path.

### Bootloader/transport loss or emergency Android restore

- There is no verified berlna blankflash/EDL package. If ABL or USB becomes
  unusable, owner-side recovery is unavailable; Motorola service is the only
  path. Never relock the bootloader, never switch to the older slot B, and
  never flash an older bootloader/firmware package.
- The official `T1RMS33.1-110-17-12` Motorola Software Fix package is an
  optional one-way emergency Android restore only, not part of this release.
  It flashes `gpt.bin` and `bootloader.img` (interruption risk, no verified
  blankflash), may erase `userdata`/`carrier`/`ddr`, and cannot restore the
  previous 17-8-2 build. Use it only as a separately approved recovery
  decision, not as a routine retry.
