# berlna boot ramdisk additions

boot-31 adds Denial's boot animation to the berlna boot ramdisk (the
`rtc-only` ramdisk of boot-28..30, `~/denial-berlna-out/p11-perpetua/rtc-only.*/ramdisk.lz4`).

- `boot-animation.c`: phonewave `image/fastboot/boot-animation.c` at
  phonewave `0e793453f0e4` (MIT; upstream sha256
  `e8d600ba052edd3fece18aa624b96b994022e52532359a8a9f33500a52c1f9f5`), with one
  berlna change: `attach()` also requires the framebuffer's line length to hold
  `xres + xoffset` pixels, since rows are drawn from `xoffset` on (review M2).
  It draws the Denial logo on /dev/fb0 from the early userspace until a DRM
  master (Denial) holds the display; it touches only /dev/fb0, the
  framebuffer console's vtconsole bind and the FIFO /run/boot-animation.
- `init-boot-animation.patch`: starts it right after the init's output goes
  to /dev/kmsg; the rescue stops it before fastboot draws, waiting at most 2 s
  and then killing it without waiting (upstream waits without a bound; review H1).

Build, as upstream's image/init-boot does:

    aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror \
      -o bin/boot-animation boot-animation.c -lm

then repack the ramdisk (`find . | LC_ALL=C sort | cpio -o -H newc -R 0:0
--reproducible`, `lz4 -l -12 --favor-decSpeed`) and pass it to build-boot.sh as
PHONEWAVE_RAMDISK.
