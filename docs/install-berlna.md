# Install Denial Mobile on Motorola Edge (2021) berlna

This is the manual, AI-free installation procedure for the XT2141-2 RETUS
`berlna` with an unlocked bootloader and healthy slot A. Run host commands
from the repository root unless noted. The host script uses only Python 3,
standard Linux `ip` (with `sudo`/root when needed) and this package; no
OpenCode, Codex, Claude or other AI agent is needed.

The phone operations are deliberately manual. The host script never runs
`adb` or `fastboot` and never writes the phone. You run the manual boot
command and the later `fastboot flash` command yourself.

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

**Mandatory before first use.** Verify the entire release manifest, including
all host code and all three images. This hashes every logical byte of the
sparse userdata image, so allow a few minutes and do not skip it:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
(cd "$PKG" && sha256sum -c SHA256SUMS)
```

The script's `--check-only` mode rechecks the manifest, image pins and
authenticated store pins, but it is an extra check and is **not** a substitute
for the manifest verification above:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
python3 -I -B "$PKG/install-berlna.py" --check-only "$PKG"
```

## Before you start

Confirm all of these for the actual attempt and keep your separate written
approval for the exact operation and artifact:

- Target is the privately identified XT2141-2 RETUS `berlna`, unlocked/orange
  state, healthy slot A, matching verified-boot (`vbmeta`) baseline, and the
  intended installed build. Recheck these read-only in Android as required by
  the operation record before entering bootloader. **If Android cannot start
  after the interrupted attempt, those Android-only preflight items are
  unavailable: STOP.** Do not substitute unverified values until an
  independently reviewed replacement preflight exists.
- Phone is cool on a hard ventilated surface, battery is healthy above 60 %
  and below 40 °C, charger is at most 30.5 °C and XO is at most 30.0 °C, with
  a known-good USB data cable.
- Host USB is exclusive: close other serial/fastboot/network tools and do not
  unplug, suspend or sleep the host during installation. The runner checks
  accessible `/proc` descriptor holders before and after opening the ACM tty,
  requests `TIOCEXCL`, and rechecks before acknowledgements; a holder in an
  inaccessible process/user namespace or a root process cannot be ruled out,
  so keep the host exclusive and do not run other serial/fastboot consumers.
- The owner is present with the physically demonstrated Power-key forced
  reset and manual Power + Volume Down bootloader entry.
- Read the detailed scope in `reports/phonewave-permanent-operation.md`: stage
  1 writes `userdata` only and destroys Android/Magisk/userdata; stage 2 is a
  separate approval and may update installed `userdata`; stage 3 writes only
  `boot_a` under its own approval.

The installer refuses to write if the target binding, both GPTs, exclusive
descriptor, FUA, thermal witness or stream authentication fails. Stop at the
first error, do not retry blindly, and keep the private capture directory.

## 1. Install userdata (one supervised attempt)

Open two terminals in the repository root.

### Terminal A — start the host server and thermal monitor (before booting the phone)

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
python3 -I -B "$PKG/install-berlna.py" "$PKG"
```

If you are not root, the script asks for `sudo` authorization once now, before
the phone boots, so it can configure the isolated host NCM interface with
bounded noninteractive commands. Wait until it prints:

```text
HOST READY - now enter bootloader manually and run in another terminal:
  fastboot devices
  fastboot getvar product
  fastboot getvar current-slot
Only after one device, product=berlna, current-slot=a and your separate written approval, run:
  fastboot boot ".../installer.img"
Waiting for the new installer USB ACM device ...
```

The expected U-Boot intermediate USB ACM (`18d1:4ee0`) may appear first, and
may use the same `/dev/ttyACM*` name the Linux gadget later reuses. The runner
recognizes that stage, never opens it or sends it an acknowledgement, and
waits within the same bounded timeout for it to disconnect. Only after that
disconnection does it discover the Linux installer ACM (`1d6b:0104`), verify
its USB identity and parent, and open it exclusively. It then starts
continuous thermal lease acknowledgement as soon as the installer appears;
configures `172.16.42.2/24` on the new NCM interface; starts the
fixed-endpoint single-shot stream server bound to that interface; and reports
readiness automatically. It does not wait for network setup before
acknowledging the first thermal lease.

If NetworkManager is running, the runner sets the installer NCM interface
unmanaged for the session (runtime only, reverts on unplug) before assigning
`172.16.42.2/24`; otherwise NetworkManager's 45 s DHCP timeout would remove
the address mid-stream. The runner checks the address before every
acknowledgement and stops with an explicit message if it disappears.

Terminal A is the **supervision authority**: every ACK it sends renews the
device's 3-second thermal lease and permits the device-side write window to
continue. Keep Terminal A running and the host awake. It prints progress
percentages, write/readback frame counts, live thermal temperatures and the
final verification result. If Terminal A stops or fails, no further lease is
renewed and the guest stops writing and powers off.

### Terminal B — read-only bootloader verification

With the phone powered off, hold **Power + Volume Down** until the bootloader
screen appears. Connect the USB cable, then run only these read-only checks:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot devices
fastboot getvar product
fastboot getvar current-slot
```

Stop and do not continue unless `fastboot devices` shows exactly one device,
`product` is `berlna` and `current-slot` is `a`. Do not run the boot command
if any check fails. Keep this block separate from the next one.

### Consequence — boot the RAM installer (writes userdata)

Only after Terminal A shows `HOST READY`, the read-only checks above match
exactly, and you have confirmed your separate written approval covers this
exact release `installer.img` hash, run this one command:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot boot "$PKG/installer.img"
```

Do not run it more than once. Watch Terminal A. A successful installation ends
with:

```text
INSTALLATION VERIFIED: ordered binding, write and readback evidence complete; write_frames=56594/56594 readback_frames=56594/56594
```

and the phone powers off. The script also prints the private capture directory
containing `acm.log` and `run.log`; preserve that directory. On any `FAILED:`
line or early stop, do not retry: use the emergency instructions below.

## 2. Verify standalone startup without flashing `boot_a`

**Important:** this is a temporary RAM boot of the permanent image. It leaves
`boot_a` unchanged, but the installed userspace can modify installed
`userdata` (for example by replaying the ext4 journal or growing the
filesystem). Treat it as a separately approved operation with its own
recovery requirements; do not confuse it with a read-only probe.

Wait until the phone has powered off after stage 1. Enter bootloader manually
with **Power + Volume Down**, connect USB, and run the read-only checks:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot devices
fastboot getvar product
fastboot getvar current-slot
```

Confirm one device, product `berlna` and current slot `a`. Then, only with
separate approval for this stage, run the temporary boot:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot boot "$PKG/boot_a.img"
```

Watch the phone screen. Accept stage 2 only when the Denial Mobile home screen
starts from internal storage and the session is visible. If it does not start,
stop here and do not proceed to stage 3.

To return to the bootloader for stage 3, hold Power until the phone
power-cycles, then hold **Power + Volume Down** to enter the bootloader again.

## 3. Flash `boot_a` (only after stage 2 succeeds)

### Read-only checks — run and inspect before any write

In the bootloader with exactly one device visible, verify the target and hash
using read-only commands:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot devices
fastboot getvar product
fastboot getvar current-slot
fastboot getvar unlocked
fastboot getvar has-slot:boot
fastboot getvar partition-size:boot_a
sha256sum "$PKG/boot_a.img"
```

Before going further, confirm: exactly one device, product `berlna`, current
slot `a`, `unlocked` is `yes`, `has-slot:boot` is `yes`, `partition-size:boot_a` is `100663296`
bytes (`0x6000000`), and `boot_a.img` SHA-256 is
`f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882`.
Stop if any value differs.

### Consequence — write only `boot_a`

Only after every read-only check above matches, stage 2 succeeded, and your
separate written approval covers this exact `boot_a.img` hash, run:

```sh
cd /path/to/denial-berlna
PKG="$PWD/../denial-berlna-out/phonewave-berlna/release/berlna-standalone"
fastboot flash boot_a "$PKG/boot_a.img"
```

Never flash `boot_b`, `init_boot`, `vendor_boot`, `vbmeta`, `super`, GPT,
modem or firmware, and never change slots. Do not reboot as part of this
block; reboot only in the next separate step after the flash command reports
success.

### Consequence — reboot after a successful flash

After the separate `fastboot flash boot_a` command has completed
successfully, run:

```sh
fastboot reboot
```

For the cold-start verification, disconnect USB, power the phone off, and
start it normally. The Denial Mobile home screen should appear from internal
storage; leave it running briefly and confirm the responsive session does not
show a thermal STOP or unexpectedly power off. Then create a new home marker,
power off, disconnect, and cold start again to confirm the marker persists
across another disconnected boot.

## Emergency recovery

### If stage 1 fails or is interrupted

- The installer's write lease expires within 3 seconds of lost host
  acknowledgement; the kernel witness/init path kills the installer and
  powers off. If the phone does not power off, hold **Power** until it
  restarts.
- Do not retry the installation. Keep the capture directory from Terminal A.
- **Assumption, conditional on the failure mode:** because only `userdata` is
  in the write window, the bootloader, GPTs and `boot_a` remain untouched.
  A failed write does not guarantee that the loader or USB transport will
  remain reachable; verify before relying on it.
- Manual bootloader entry is **Power + Volume Down**. Read-only checks:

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
  GPT, `vbmeta*`, modem or firmware images. Any recovery write requires a
  separately reviewed and authorized artifact; do not improvise one.

### If stage 2 standalone startup fails

- `boot_a` was not written by stage 2. Hold **Power** until restart, enter
  bootloader with **Power + Volume Down**, and run the read-only checks above
  to verify `fastboot devices` still lists the phone. A failed startup does
  not itself authorize any recovery write.
- Do not run the stage 3 flash. Preserve the phone in bootloader/fastboot if
  reachable, record whether it reached Denial, and recover only with a
  corrected, separately reviewed and approved `boot_a.img` or a new package;
  do not flash other partitions.
- The preserved #17 RAM image
  `../denial-berlna-out/milestone-boot17/package/chainload-phase8-p8-g2-UNSAFE.img`
  can provide a read-only diagnostic console with UFS disabled. Its existence
  does not establish a repair capability and it cannot repair the store.

### If a `boot_a` write fails or the permanent image does not cold-boot

- **Assumption, conditional on the failure mode:** targeting only `boot_a`
  supports the expectation that the loader and fastboot remain intact, but it
  does not guarantee transport availability, bootloader operation or
  recovery after every failure. Enter bootloader by holding the Power and
  Volume Down keys together and run the read-only checks above if reachable.
- Reflashing `boot_a` is another persistent write and requires its own
  separate review and authorization; when fastboot is reachable, a verified
  `boot_a.img` is the only partition to target. Do not write any other
  partition and do not switch slots.
- If `boot_a` was replaced and the image is bad, fastboot remains the expected
  recovery interface; restore a corrected, separately approved
  `boot_a.img`, or use a separately approved restore path. Do not improvise a
  recovery write.

### Bootloader/transport loss or emergency Android restore

- There is no verified berlna blankflash/EDL package. If ABL or USB becomes
  unusable, owner-side recovery is unavailable; Motorola service is the only
  path. Never relock the bootloader, never switch to the older slot B, and
  never flash an older bootloader/firmware package.
- The official `T1RMS33.1-110-17-12` Motorola Software Fix package is an
  optional one-way emergency Android restore only, not part of this release.
  It flashes `gpt.bin` and `bootloader.img` (interruption risk, no verified
  blankflash), may erase `userdata`/`carrier`/`ddr`, and cannot restore the
  previous 17-8-2 build. Use it only as a separately reviewed, authorized
  recovery decision, not as a routine retry or automatic fallback.
