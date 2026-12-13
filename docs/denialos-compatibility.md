# Denial Mobile Compatibility

"DenialOS" in the project brief refers to **Denial Mobile** (denialwm.org). This document records what it
actually requires, based on its site and manual as of 2026-12-13.

| Question | Finding | Status |
|---|---|---|
| Distro base | "Arch Linux ARM with Denial, the phone apps and Droidloom"; updates via `pacman -Syu` | Verified (manual) |
| Kernel | **Linux Perpetua**, the shared mainline-tracking tree (currently 7.3.7). "Denial doesn't need a port per device, only a working Linux kernel." | Verified |
| Supported kernel versions | Only Perpetua (mainline ≥ 7.x) is used. **No downstream (4.x/5.x) Android kernels are listed** | Verified (absence) |
| Required kernel config | Not documented. Perpetua's `mobile.config` (binder, binderfs, USER_NS, NTSYNC, USB configfs) + `qcom.config` are the de facto requirements | Inferred from source |
| ARM64 userspace | Yes (Arch Linux ARM). "First-party ARM64 packages are not published yet" for desktop; phone image ships prebuilt | Verified |
| Reusable generic rootfs | **Not published.** The release ships `userdata.img` (system) + `init_boot.img` (installer) + per-device `boot.img` | Verified |
| Boot image | Per-device `boot.img`, flashed to `boot`. Installer goes in `init_boot` where present; devices **without** `init_boot` (e.g. Nord CE 2, Pixel 6) flash only `boot.img`. berlna has no `init_boot` | Verified (manual); berlna fit **A** |
| Partitions written | `userdata` (or `denial`) for the system, `boot` for the kernel. "never the partition table, never the other slot" | Verified |
| Firmware | "The kernel loads the modem, audio and sensor firmware from the phone's stock partitions" | Verified |
| Graphics | Droidloom: "requires mainline Linux graphics drivers" and **linux-drm-syncobj**. On Qualcomm this means `DRM_MSM` + Mesa freedreno/turnip | Verified (Droidloom page) |
| Wayland | Denial is a Smithay compositor. Droidloom needs explicit sync (`linux-drm-syncobj-v1`) | Verified |
| Android layer | Droidloom: ART/binder/zygote in namespaces with private binderfs → needs `ANDROID_BINDERFS`, `USER_NS` | Verified |
| Storage | System image written to `userdata` → **wipes Android user data** | Verified (implication) |
| USB debugging | SSH over USB or Wi-Fi, key-only (key installed via `fastboot flash ssh-key`). The USB networking gadget type isn't documented | Partly verified |
| Port process | "Devices need published kernel source and an unlockable bootloader". The maintainer brings up ports on devices in hand. berlna meets both criteria but isn't on the list | Verified |

## Conclusions

1. **Compatibility depends entirely on a mainline (Perpetua) kernel for berlna.** The stock 5.4 kernel can't meet
   the graphics requirements (no `DRM_MSM`) or Droidloom's namespace requirements (no `USER_NS`).
2. The Denial userspace itself is architecture-generic ARM64. Once a Perpetua-compatible kernel boots with KMS, GPU,
   touch, and USB, the published `userdata.img` *may* be usable unmodified. **Unverified**: the image may contain
   per-device assumptions (phonewave device services, firmware paths).
3. The installer model (flashing `boot` + overwriting `userdata`) is destructive to Android data and must not be
   used until the recovery checklist is complete and a human approves.
4. The most sustainable route is to develop the berlna DTS against mainline, then propose it to Perpetua
   (and upstream). This avoids a private kernel fork.

Sources: <https://denialwm.org/mobile/>, <https://denialwm.org/droidloom/>,
<https://manual.denialwm.org/docs/install-on-a-phone/>, <https://github.com/denialwm/linux-perpetua>
(`0c4e7e76fc3d`).
