# iOS-style app icons

App icons in the iOS style for the Denial desktop. They are not Apple's files.

Denial's launcher looks for icons in `~/.local/share/icons/hicolor/scalable/apps`
before the system folders, so these replace the look of an app without changing
any package. Denial updates leave them alone.

- **Install, or restore after a wipe:** set up SSH to the phone
  (`docs/phone-access.md`), unlock the phone, and run `./restore.sh`.
- **Undo:** delete the files listed below from
  `~/.local/share/icons/hicolor/scalable/apps` on the phone and restart it.

Icons for Android apps and other apps with their own logos are not here: those
logos belong to their owners.

## New apps: the icon service

`service/` holds a user service that gives a newly installed app's icon the
same rounded shape. `berlna-icon-style.path` watches the lists of apps, and
`berlna-icon-style` writes the shaped icon to the folder above. It keeps the
app's own picture, follows the app's icon updates, and leaves alone any icon
it did not make. It needs only librsvg and Python. An icon it cannot read
stays as it is.

The berlna image has these icons and the service by default, in
`/usr/local/share/icons` (release v1.1 and earlier do not). To go back to
Denial's own icons there: as root, delete
`/usr/local/share/icons/hicolor/scalable/apps`; as the desktop user, run
`systemctl --user mask --now berlna-icon-style.path berlna-icon-style.service`
and delete the icons the service made in the folder above.

## Sources

The PNGs in `icons/` are 512x512 renders (`rsvg-convert`) of the SVGs in
`source/`. Unless marked, the SVGs are from
[MacTahoe-icon-theme](https://github.com/vinceliuice/MacTahoe-icon-theme) by
Vince Liuice, branch `main`, commit `839848b9a8a38a92a6936e30c4abe35cc6f2546d`.
Everything in this folder is under GPL-3.0 (`COPYING`).

| Icon | Source |
|---|---|
| `chromium` | `chromium.svg` |
| `htop` | `htop.svg` |
| `kitty` | `kitty.svg` |
| `mpv` | `mpv.svg` |
| `org.denialwm.Camera` | `accessories-camera.svg` |
| `org.denialwm.Clock` | `preferences-system-time.svg` |
| `org.denialwm.Gallery` | `shotwell.svg` |
| `org.denialwm.Settings` | `preferences-system.svg` |
| `org.denialwm.Packages` | `softwarecenter.svg` |
| `org.denialwm.Sensors` | `utilities-system-monitor.svg` |
| `org.gnome.Nautilus` | `file-manager.svg` |
| `qv4l2` | `cheese.svg` |
| `qvidcap` | `cheese.svg` |
| `org.denialwm.Calls` | `org.denialwm.Calls.svg` (drawn for this repo) |
| `org.denialwm.Messages` | `org.denialwm.Messages.svg` (drawn for this repo) |
| `org.denialwm.Files` | `org.denialwm.Files.svg` (drawn for this repo) |
