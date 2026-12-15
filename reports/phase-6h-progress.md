# Phase 6H · Denial Mobile integration, Droidloom and the hardware roadmap

**Scope.** This report covers host-side work only. Nothing was booted, flashed,
installed or loaded, and no Denial or Droidloom binary was executed. Claude Code
wrote all of it, and none of it is independently reviewed. The owner's deferral
covers host work only ([6F](phase-6f-progress.md#owner-decision-recorded-not-a-review)).
**Recovery remains NO-GO.**

## How Denial Mobile is actually built (Verified: pinned sources)

[`userspace/SOURCES`](../userspace/SOURCES) pins `denial`, `phonewave`,
`droidloom`, `denial-apps`, `website`, Mesa and the repository key.

| Layer | Official form | berlna |
|---|---|---|
| Kernel | linux-perpetua `devices/<codename>/{device,kernel.config}` over `defconfig`, `mobile`, vendor and SoC fragments, with `devices/config` | [`kernel/perpetua-device/`](../kernel/perpetua-device): the first SM7325 SoC fragment and the berlna device |
| Device services and facts | phonewave `devices/<codename>/` (`device.toml`, `rootfs/`, `boot/tail/stock-firmware.*`) | [`denial/phonewave/devices/berlna/`](../denial/phonewave/devices/berlna) |
| Root filesystem | Arch Linux ARM + `[denial]` + `[denial-phone]` (signed, key `AE41…3091`), built from `image/packages/{base,phonewave}` only | Resolved and locked: [`userspace/*.lock`](../userspace) |
| Firmware | Not in the image: the kernel loads it from the stock partitions (`stock-firmware.conf`) | GPU ZAP from the stock `modem` partition (6F F5) |
| Boot | `boot.img` per device (Perpetua `devices/boot`), `init_boot`, and a `userdata` install | No v3 writer (see below). A `userdata` install is destructive and **forbidden** without owner approval |

## Verified host results

**Perpetua-format device** ([`tests/check-perpetua-device.sh`](../tests/check-perpetua-device.sh)).
Perpetua's own `devices/config berlna` resolves `defconfig`, then `mobile`,
`qcom`, the new `sm7325` fragment and `berlna`, and Kconfig drops none of the
values the fragments ask for. Perpetua's barbet and roadstr resolve in the same
tree. The result:
- passes the 5H storage gate (`tests/check-kernel-storage.sh`);
- builds in display, GPUCC, touch, the USB console and the watchdog;
- satisfies, as configuration, every check `droidloom-doctor` makes;
- keeps 5H's handoff, watchdog, clock, USB and simpledrm options.

Two fixes were found by the resolver:
- `PM_DEVFREQ` is selected only by UFS, which the storage gate removes, so
  `sm7325.config` requests it for GPU frequency scaling.
- simpledrm, which 5H and 6D rely on, excludes fbdev's `FB_SIMPLE`, so berlna
  turns `FB_SIMPLE` off.

**Boot-chain gap.** berlna's bootloader takes a version 3 boot image with
`vendor_boot` and has no `init_boot`. Perpetua's `devices/boot/android-gki`
asserts version 4, and its other writers are v1, v2 and MediaTek. Until a v3
writer exists, berlna boots only through this project's reviewed 5H chain.

**phonewave-format device.** The runner checks four things:
- `device.toml` follows phonewave's schema (as in `roadstr`), and its codename
  equals the DT's first compatible;
- `stock-firmware.conf` uses phonewave's keys, and its target and required file
  are exactly what the 6F DT loads;
- the `.sha256` file equals the pinned ZAP digests and matches the private
  stock copy;
- `outputs.conf` names `DSI-1`.

Haptics has no `input_name`, because Perpetua has no AW8695 driver.

**Userspace resolution** ([`denial-userspace.py`](../scripts/host/denial-userspace.py)).
The resolver follows pacman's rules: target-first, name before provider, repo
order as in `image/build --published`, and `vercmp`. It reads databases whose
Denial signatures were verified. Each lock records its database digests and
re-resolves byte for byte.

| Selection | Packages | Download | Installed |
|---|---|---|---|
| Minimal graphical core (`base denial mesa-denial vulkan-freedreno-denial`) | 303 | 332 MiB | 1,392 MiB |
| Full Denial Mobile image (`packages/base` + `packages/phonewave`) | 455 | 633 MiB | 2,258 MiB |
| Full image + Droidloom (`droidloom-runtime droidloom-image`) | 461 | 1,579 MiB | 4,859 MiB |

The largest parts of the full image are `wallpaper-depth` (204.5 MiB), `denial`
(107.8 MiB), kitty (83 MiB), python (79 MiB) and perl (64 MiB). Droidloom adds
`droidloom-base` (1,383 MiB) and `droidloom-image` (1,145 MiB). The ALARM
databases came over HTTP, because the mirror's HTTPS certificate did not match
its name, which is also how Denial's builder fetches them; they are unsigned.
Droidloom's repository is unsigned too (`SigLevel = Never`), as Droidloom ships
it.

## Memory and storage (Verified inputs, Assumptions marked)

5H measured MemTotal at 7,458,660 kB (7.11 GiB). `boot_a` is 96 MiB, and the
kernel Image alone is 46 MiB.

| Option | RAM held by the rootfs | Feasible? |
|---|---|---|
| Minimal core in tmpfs | 1.36 GiB (19%) | Yes |
| Minimal core as compressed erofs in RAM | about 0.33 GiB plus page cache (**Assumption**: erofs zstd ≈ pacman's compression) | Yes |
| Full image in tmpfs | 2.2 GiB (31%) | Tight, plausible |
| Full image + Droidloom in tmpfs | 4.7 GiB (66%) | **No**: about 2.4 GiB would remain for Android and the compositor |
| Any graphical rootfs inside the boot image | No: 96 MiB partition | **No** |

A graphical RAM-only session therefore has to bring its root filesystem over USB
after boot. One way is an initramfs with the NCM gadget (already `=y`) fetching an
erofs image into RAM. Otherwise it waits for an approved install to storage.
Runtime resident memory of `deniald`, Flutter and Android is **Inaccessible** on
the host.

## 6H.1 · Droidloom

| Item | State |
|---|---|
| Kernel | **Verified** as configuration: binder and binderfs (`binder,hwbinder,vndbinder`); user, PID, mount, IPC, UTS, network and cgroup namespaces; cgroup v2 memory and pids; seccomp filters; veth and nftables; dma-buf, sync_file and heaps; proc, sysfs and tmpfs; Landlock and NTSYNC |
| Presentation | **Verified** statically: `deniald` implements `linux-drm-syncobj-v1` (explicit sync) and dma-buf |
| GPU | Droidloom forwards Android Vulkan to the host driver (`droidloom-gpu-server`). Turnip in `mesa-denial` carries the A635 family. Running it is **Inaccessible** until the GPU runs |
| Size | 2.5 GiB of Android image and base. It cannot run RAM-only (see above), so it needs an approved storage install |
| Lifecycle, startup and cleanup | **Not run**: it needs Droidloom's aarch64 binaries on an arm64 kernel with binderfs. This host is x86-64, and executing third-party binaries needs approval |
| App compatibility | **No claim** |

## Hardware dependency matrix

From the stock DT (S), the stock `modem` partition (17-12, F5) and pinned
Perpetua (P). Nothing here is enabled.

| Area | berlna hardware | Firmware (stock modem `image/`) | Mainline support in P | Blocker | Priority |
|---|---|---|---|---|---|
| Thermal | TSENS ×2, 28 zones (in the 5H DT) | — | `kodiak.dtsi` TSENS, zones; tsens-v2 reads no eFuse | **F6**: `QCOM_TSENS` depends on `NVMEM_QCOM_QFPROM` (storage gate); option A needs a reviewed exception | 1 (before GPU) |
| Buttons | PMIC PON (power), `gpio-keys` (volume) | — | PON and gpio-keys drivers | DT only, low risk | 2 |
| USB-C, role, PD | `qcom,ucsi-glink` over ADSP | `adsp.mdt`, `battmgr.jsn` | `pmic_glink` driver. No SC7280 pmic-glink DT in P | ADSP remoteproc and DT | 3 |
| Battery, charging | ADSP battery manager, Motorola `mmi,qti-glink-charger` | `adsp.mdt`, `battmgr.jsn` | `pmic_glink` battery (generic) | Motorola glink extensions unknown | 3 |
| Audio | LPASS, WCD938x/WCD937x over SoundWire, AW882xx amplifiers, FSA4480 | `adsp.mdt`, `adspr/adsps/adspua.jsn` | LPASS in `kodiak.dtsi`; WCD938x; `awinic,aw88395` (not aw882xx) | ADSP, UCM profile (phonewave `alsa-ucm-phonewave`), amplifier driver | 4 |
| Wi-Fi | WCN6750 via WPSS | `wpss.mdt`, `qca6750/`, `bdwlan.bin` | ath11k AHB `wcn6750`; WPSS in `kodiak.dtsi` | WPSS remoteproc, board data | 4 |
| Bluetooth | WCN6750 | `qca6750/` | `hci_qca` `wcn6750-bt` | After Wi-Fi power-up | 5 |
| Cellular | MPSS + IPA | `modem.mdt`, `yupik_ipa_fws.mdt` | MPSS PAS, IPA; phonewave `dmail` | Owner decision (radio) | 6 |
| Sensors | ADSP SSC, SX937x proximity | `adsp.mdt` | `sx9310/9324/9360` only | No SX937x driver; hexagonrpcd sensors | 6 |
| Haptics | Awinic AW8695 at I2C 0x5a | — | AW8697 and AW86927 only | Driver | 7 |
| Fingerprint | Goodix and Egis ET516 (TZ apps) | `goodixfp`, `egtzappf` | — | Vendor TZ apps | 8 |
| NFC | ST21NFC | — | `st-nci` and `st21nfca` bindings | Driver identity | 8 |
| Camera | Four `qcom,cam-sensor` | `CAMERA_ICP*` (vendor) | CAMSS in `kodiak.dtsi` | Sensor drivers | 9 |
| Suspend/resume | — | — | — | Needs all of the above stable | 10 |
| Storage | UFS | — | Yes | **Gated**: owner approval after recovery readiness | Gate |

**Firmware delivery conflicts with the storage gate.** Denial loads firmware
from the stock `modem` partition on UFS. That includes the GPU ZAP and every
remoteproc above. Until storage is approved, firmware can only reach a
RAM-only boot as private, hash-pinned copies of the device's own signed files.
The 6E.1 touch packer already does this, and the same mechanism would carry the
ZAP, never in Git. Each such load needs fresh written owner approval.

## Roadmap to the first approved graphical Denial Mobile boot

Every step below is hardware work. Each needs the outstanding independent
review, recovery readiness and fresh written owner approval for the exact
artifact.

1. **Independent review** of 6D, 6E, 6E.1, 6F and this work (packet:
   [6D/6E](phase-6de-review-packet.md)).
2. **Recovery readiness → GO** ([checklist](../docs/recovery-readiness.md)).
3. **Display:** the 5H chain plus the 6D candidate, with MSM takeover of the
   ABL splash (audit M3). The USB console must keep working.
4. **Touch:** the 6E.1 driver built in, firmware via the private packer.
5. **Thermal, then GPU:** decide F6 (option A), so the TSENS zones bind, then the 6F candidate
   (`separate_gpu_kms=1`, 315/450 MHz) with the device's own ZAP in RAM.
   `msm-gpu-diag info/submit/syncobj` and `gpu-bringup-report.sh` must pass.
6. **Graphical userspace in RAM:** the locked minimal core (332 MiB compressed)
   fetched over USB NCM into RAM. `deniald` on DSI-1 with the render node, touch
   input and a terminal.
7. **Then the storage decision:** a Denial install to `userdata` or `denial`
   (destructive, owner), the full image, Droidloom, and the matrix above in
   priority order.

## Remaining host-only work

- **Perpetua boot chain:** a version 3 `devices/boot` writer, hash-tested
  against the stock `boot`/`vendor_boot` headers.
- **RAM delivery of the userspace:** an erofs image of the minimal lock, plus an
  initramfs USB NCM fetcher, with host and QEMU tests.
- **Upstream patches:** turning the 6D/6E patches into Perpetua submissions
  (panel driver, MDSS late reset, NT36675).
- **Thermal:** drafted as F6 in 6F, with both eFuse options checked. It awaits review.
