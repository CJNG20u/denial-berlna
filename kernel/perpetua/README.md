# berlna on linux-perpetua

The Motorola edge 2021 as a linux-perpetua device, following Denial's own
porting instructions (linux-perpetua `devices/README`, phonewave
`devices/README.md`): the kernel boots its own device tree in place of the
bootloader's (`ARM64_FDT_HANDOFF`), drivers the boot userspace does not need
are modules, and the boot image is written with `devices/boot/android-gki`
from the phone's own version 3 boot image, with Denial's shared early
userspace as its ramdisk and the modules and firmware in the tail.

Apply on `perpetua/v7.3` at `538e1ecdc`:

    git am kernel/perpetua/*.patch

Then build as `devices/README` describes (`devices/config berlna OBJ`,
`make Image modules dtbs`, `devices/check berlna OBJ`) and pack with
`denial/phonewave/devices/berlna/boot/build-boot.sh`.

What carried over from the U-Boot chain kernel (`p10-radios`): the display
reset deferral, the Tianma panel, the NT36675 touch variant, the ADC7
timeout fix and the chg-skin critical-trip holdoff. What did not: the UFS
write confinement (`kernel/phase9`) and the diagnostic logging.
