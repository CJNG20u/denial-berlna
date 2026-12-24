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
