# Phase 6G · Mesa, Freedreno and Wayland for berlna

**Scope.** This report covers host-side work only. Evidence comes from the official
Denial Mobile packages, which were verified and inspected but never executed, and
from the pinned sources. No device was touched. Nothing below demonstrates GPU
acceleration on berlna. **Recovery remains NO-GO.** Claude Code wrote all of it,
so none of it is independently reviewed.

## Decision: use Denial's own graphics stack

Denial Mobile already ships its graphics userspace:
- `mesa-denial` (Mesa `98a55f45` with freedreno, Turnip, panfrost and PanVK),
- `deniald`, a Smithay compositor running a Flutter shell,
- Wayland 1.25.

They come from the signed `[denial]` and `[denial-phone]` repositories. A
parallel Mesa or compositor build would make a different OS, so this phase pins
and verifies the official stack instead. Its sources are in
[`userspace/SOURCES`](../userspace/SOURCES) and its package set in
[`userspace/denial-mobile.lock`](../userspace/denial-mobile.lock).

## Verified (host, static: signed packages inspected, never run)

Runner: [`tests/check-denial-userspace.sh`](../tests/check-denial-userspace.sh).

| Requirement | Evidence |
|---|---|
| Adreno 642L device support | Mesa `98a55f45` `freedreno_devices.py` serves the whole `0x06030500` family as A6xx gen4: named fuses `0xbe`, `0x75`, `0x60`, `0xac` (FD643), plus a wildcard. Perpetua reports the speed bin in chip-ID bits 32+, which these entries key on. Both `libgallium` (freedreno) and `libvulkan_freedreno` (Turnip) in the signed `mesa-denial` carry the table |
| No hidden software fallback | `mesa-denial` has no llvmpipe, softpipe or lavapipe ("Denial never renders in software") |
| GBM/EGL, KMS | `msm_dri.so`, `libgbm`, `libEGL_mesa` and the Turnip ICD are present. `deniald` links gbm, libseat, libinput and udev |
| Explicit sync | `deniald` implements `wp_linux_drm_syncobj_manager_v1` and the timeline protocol (Droidloom's requirement), and uses atomic `IN_FENCE_FD` |
| Buffers and presentation | `zwp_linux_dmabuf_v1`, `wp_presentation`, `wp_fractional_scale_manager_v1` |
| On-screen keyboard | `zwp_text_input_manager_v3` and `zwp_input_method` |
| Package integrity | The four inspected packages match the signed `[denial-phone]`/`[denial]` database SHA-256 and carry the pinned Denial key's signatures |
| Timeline syncobj kernel path | `msm-gpu-diag syncobj` passes on the build host's GPU (amdgpu). This shows the diagnostic is correct on real DRM, not that msm works ([6F](phase-6f-progress.md)) |
| Touch transform | Touch 1080×2460 equals the panel mode 1080×2460, with no swap or inversion, so the transform is identity |
| Display configuration | `outputs.conf` (`DSI-1`, scale 2.75 for about 395 ppi, an **Assumption**) in the phonewave-format device |

`deniald` takes the display card and the GPU render node as separate paths
(`--device`, `--render-device`). On berlna that needs
`msm.separate_gpu_kms=1` ([6F F4](phase-6f-progress.md)). The node names
`platform-ae01000.display-controller-card` and `platform-3d00000.gpu-render`
are an **Assumption** until a boot shows them.

## Not done

| Item | Why |
|---|---|
| Running `deniald`, Mesa or a Wayland client on the host | The packages are third-party aarch64 binaries. Project rules forbid executing them without the owner's approval. A host compositor such as Weston is not installed, and installing host packages also needs approval. Denial ships no software renderer, so a host run would test a different Mesa anyway |
| Offscreen GLES readback, fence completion, GPU activity | Needs the GPU on berlna (6F hardware step) |
| Building Mesa | Not needed: the signed `mesa-denial` already supports the A642L |

## Memory and dependencies

The minimal graphical core is `base`, `denial`, `mesa-denial` and
`vulkan-freedreno-denial`: 303 packages, 332 MiB download and 1,392 MiB
installed. `denial` itself requires parts a RAM-only diagnostic session would
not use:
- git, 48.9 MiB;
- CJK fonts, 56 MiB;
- emoji fonts, 10.2 MiB;
- Xwayland, zenity, the GTK portal and ddcutil.

Removing them would need repackaging. See [6H](phase-6h-progress.md) for the
full image and the RAM-only analysis.
