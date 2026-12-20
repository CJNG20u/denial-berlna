# berlna USB and media extras (installed by hand on 2026-12-19)

| File | Installed at | Purpose |
|---|---|---|
| `berlna-usb-notify` + `.service` | `/usr/local/bin`, `/etc/systemd/user` (global, graphical-session) | Notification "Connected to a computer" while the UDC state is `configured` |
| `umtprd.conf` | `/etc/umtprd/` | uMTP-Responder (github.com/viveris/uMTP-Responder @2727e78, built with `gcc -O2 -I./inc src/*.c src/mtp_operations/*.c -lpthread -lrt -s` → `/usr/local/bin/umtprd`) |
| `berlna-mtp-gadget`, `berlna-mtp.service` | `/usr/local/bin`, `/etc/systemd/system` | Adds `ffs.mtp` beside Denial's ACM+ECM gadget after boot (one USB reconnect); removes it on stop |
| `berlna-mtp-lock`, `berlna-mtp-lock.service` | same | Storage `/home/xphone` is `locked`; follows logind `LockedHint` (`umtprd -cmd:unlock/lock`) |
| `ffmpeg-screen-record-wrapper` | `/usr/local/bin/ffmpeg` | Only for screen-record's rawvideo/libx264 call: 4 threads, CRF 16 |

Also by hand: `/usr/local/lib/libx265.so.217` (x265 4.3, `X265_BUILD 217`) with
`/etc/ld.so.conf.d/berlna-x265-compat.conf`, because ffmpeg-denial 2:9.1-4 links
`.so.217` and the system has x265 4.4.
