# Development Roadmap (prioritized)

Every phase ends at a **review gate**: an independent agent review (Codex CLI) plus human owner approval.
Steps marked ⚠ modify or reboot the phone and need explicit per-operation approval.

## Phase 1: Research (this commit) ✅
Hardware audit, upstream analysis, strategy, compatibility matrix, recovery plan.

**Review gate R1:** independent review of all `docs/`, using `reports/initial-audit.md` §Review checklist.

## Phase 2: Host-side kernel development (no device interaction)
1. Install `lld`, `bc`, `dtc` (owner approval for host packages).
2. Clone mainline (or `linux-perpetua@perpetua/v7.3`) and the Moto downstream tag `MMI-T1RM33.1-110-17-8-2` outside this repo.
3. Extract from downstream into a reviewed data sheet: reserved-memory, PMIC regulator constraints, GPIOs (touch, panel reset, keys), panel timings/init, board-id.
4. Write `sm7325-motorola-berlna.dts` (start: copy dubai-common structure; swap PMIC includes; disable everything except UFS, USB, keys, simple-framebuffer, pstore).
5. `make dtbs_check` clean; kernel builds with `LLVM=1`.
6. Research and document the boot packaging (blockers B1/B2), then pack a header-v3 boot image **on the host only**.

**Review gate R2:** DTS diff + regulator table + boot packaging reviewed independently.

## Phase 3: Recovery readiness ⚠
Complete the checklist in `recovery-plan.md` (stock firmware, getvar, fastboot reachability).

## Phase 4: First RAM boot ⚠
Single `fastboot boot` of a minimal initramfs kernel (USB NCM + pstore). Nothing is flashed, but this is still a hardware-risk experiment (`boot-blockers.md` P3), and it is currently impossible without writing `vendor_boot` (P1). Success = the host sees a USB gadget.

## Phase 5: Incremental bring-up ⚠
ADSP + pmic_glink (USB-C role, battery) → GPU (freedreno, zap from device firmware) → Wi-Fi/BT → panel driver
(NT36672E berlna variant + WLED/LCDB) → SPI touch → audio → modem.

## Phase 6: Denial Mobile userspace ⚠
Boot Arch Linux ARM + Denial from a non-destructive location first. Then propose the berlna DTS/config to Linux
Perpetua and mainline.

## Later
Cameras (CAMSS + sensor drivers), sensors via SSC, fingerprint, suspend tuning.
