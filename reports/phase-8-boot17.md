# Boot #17 · Denial Mobile on Adreno 642L

**Verified** on XT2141-2 berlna on 2026-12-17 UTC. The owner described the
desktop as “extremely responsive”. The private serial recording independently
ties GPU execution to the running compositor. Boot #16 established working
touch. Boot #17 recorded touch activity during rendering. No measured
frame rate, latency comparison or sustained stress result is available.

## Reproduction record

- [Independent review](phase-8-p8-g2-r4-independent-review.md) of 1401165,
  packet f2a3ef2, physical trial at 4ca714a, first results e33537a.
  See [progress](phase-4-progress.md) for the exact gates and timings.
- Owner signature valid for all 11 [pins](../kernel/phase8/p8-g2.inputs).
  One separately approved RAM boot. SHA-256 of the v3 image was
  `cfaf1cfd281dff0d36fa7af5dc9a89a271e53ac9d4c3c4edc12c7f852861e718`.
  USB root SHA-256 was
  `6cea47662c27d42aebc5ae5f55af7039aacae7267b4b4586a6a668892a806e97`.
- Initial cool check failed. At the successful preflight battery was
  100% at 25 °C, charger 29.580 °C and XO 29.197 °C. Slot A confirmed.
- Root ready to probe PASS took 0.622 s by ACM receipt timestamps.
  The guard reported all eight zones ready within four seconds of switch.
  The early DPU message reporting no GPU preceded successful initialization.

## Renderer evidence

**Verified** by checking the saved GPU-DIAG and GPU-PROBE records,
`/proc/<deniald>/fd`, fdinfo and NVT rows of `/proc/interrupts`.
GPU ID 0x06030500, 512 KiB GMEM. CP_MEM_WRITE returned 0xb0d1e5ed,
with a 336 µs fence and zero change in the fault count. The probe's
bracketed kernel scan passed. No devcoredump was present when checked.

| Sample | GPU execution on fd 39 (ns) | Touch IRQ count |
|---|---:|---:|
| Initial fdinfo | 1,736,120,325 | — |
| Start of paired samples | 5,414,297,247 | 1,333 |
| After interaction | 12,818,187,065 | 5,035 |
| Final | 29,504,567,127 | 9,667 |

The same descriptor resolved to `/dev/dri/renderD128`, driver `msm`,
client 6. Duplicate descriptors for that client were excluded. The
counter rose by 7.404 GPU seconds during the first observed interaction.
This establishes hardware work in deniald. The journal filter returned
no renderer string. Observed clocks were 315 and 450 MHz.

**Verified** through guard t=190 s. Sampled GPU maxima were 38.0 and
36.8 °C, ending at 34.9 and 33.7 °C. Battery reached 28 °C in Linux.
Android returned on slot A with the same vbmeta digest and battery at
100%, 29 °C. No persistent installation was attempted.

The private read-only milestone-boot17 archive retains the package, pins,
signed record and matching RAM root. Keep boot #16 separately. Neither
image supports UFS repair. Raw recordings and firmware stay outside Git.
