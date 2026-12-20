# Connecting to the berlna phone (for agents and contributors)

The phone is a Motorola edge 2021 (XT2141-2, "berlna") running Denial Mobile.
Read **AGENTS.md first**. Its hardware-safety, privacy and approval rules apply
to every command below.

## What you need

- **The owner's laptop**, with the phone attached by USB-C.
- **The SSH private key `~/.ssh/denial-berlna_ed25519` on that laptop.** It is
  never committed or shared. The phone accepts **keys only**: there is no
  password login, and nothing runs on the USB serial port.

## 1. Over USB (normal path)

The phone presents a USB network link (CDC-ECM) and hands the laptop an address
by DHCP. The phone is always **`10.77.71.2`**.

```sh
ssh -i ~/.ssh/denial-berlna_ed25519 -o IdentitiesOnly=yes -o ConnectTimeout=8 root@10.77.71.2
```

- **root** logs in with the key only. The desktop user is **`xphone`**
  (uid 1000).
- **Batch mode:** add `-o BatchMode=yes` so a missing key fails instead of
  prompting.
- **Copying files:** use `scp` with the same options.

## 2. Over Wi-Fi (fallback)

SSH also listens on the phone's Wi-Fi address. Find it on the phone with
`ip -br addr show wlan0`, or from the router. It is not written down here.

```sh
ssh -i ~/.ssh/denial-berlna_ed25519 -o IdentitiesOnly=yes \
    -o HostKeyAlias=10.77.71.2 root@<PHONE_WIFI_IP>
```

`HostKeyAlias` reuses the USB host key entry; it is the same phone. Use this
path while USB is reconnecting: `berlna-mtp.service` re-binds USB when it
starts.

## 3. Running something inside the owner's desktop session

Commands that need the display, notifications or the session bus run as
`xphone`, with:

```sh
su xphone -c 'XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-1 \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus <command>'
```

- **Plugin rebuilds:** `denial-plugins apply` (as `xphone`, with
  `XDG_RUNTIME_DIR` set) takes 5–10 minutes. Run it with `nohup ... &` and poll
  its log. Killing it part-way leaves "worker exited before completion".
- **Screen capture** (`screen-record`) waits while the screen is off.

## 4. Boot images, flashing and the bootloader

- **Approval:** every `fastboot flash/erase/boot/set_active/oem/flashing`,
  `adb reboot`, and any write to `/dev/block` needs the **owner's explicit
  approval for that exact operation** (AGENTS.md). Never touch RPMB.
- **Entering fastboot from software does not work on berlna.**
  `systemctl reboot bootloader` only reboots into Denial. Ask the owner to
  power off, then hold **Volume Down + Power**.
- **Slot:** the installed system boots **slot b** (`boot_b`). Built images
  and their SHA-256 sums are kept in the owner's private vault (outside this
  repo).
- **Flashing:** check the product (`berlna`), the current slot, the
  partition size and the image hash before `fastboot flash boot_b`, then
  `fastboot reboot` and wait for SSH.
- **Rollback:** keep the previous known-good image, and say which one it is
  before flashing.
- **The current kernel and its patches** are listed in
  `reports/phase-4-progress.md`.

## 5. Gotchas learned the hard way

- **`pkill -f <pattern>` over SSH can kill your own SSH command,** because
  its command line contains the pattern. Kill by PID instead.
- **Many back-to-back test boots while charging overheat the board.** Space
  them out.
- **Raw logs, dmesg, photos and anything with serials or MACs** stay outside
  this repo. Run a privacy grep before committing.
- **Hand-installed userspace** (lock-screen plugin, MTP, recording fixes and
  so on) is listed in `reports/phase-4-progress.md` under "Userspace on
  boot-27". The files are in `denial/phonewave/devices/berlna/rootfs-extras/`
  and `denial/phonewave/shell/lock-shortcuts/`.
