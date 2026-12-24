# berlna lock-screen shortcuts and home row

Flashlight (bottom left) and camera (bottom right) on the phone lock screen.
Denial's lock-screen plugin widgets are drawn under `IgnorePointer`, so the
buttons live in a renamed copy of the built-in `denial_desktop` plugin,
`berlna_desktop`, built with Denial's own plugin manager (denial 0.7.5).

The flashlight toggles while locked. deniald drops the shell's flashlight
writes (and app launches) while the session is locked, so the button writes
`/sys/class/leds/white:flash/brightness` itself (the desktop user is in the
`video` group), then invalidates `flashlightProvider` so the quick-settings tile
reads the LED back. The camera opens the unlock prompt and
starts the Camera app once the session unlocks (up to 60 s); Denial shows only
the calls app over the lock screen.

## Home: five apps across

`make-plugin.py` also changes the home page of the same copy, on the phone in
portrait only:

- Five columns instead of four. Icons keep their size; the space between
  columns is 9 instead of 22. Rows keep their height, so home keeps its rows.
- No names under the bottom row. Screen readers still get them.
- A clock four columns wide is centered over the five.
- The app drawer keeps four columns and its names.

Home saves its layout (`~/.config/denia-home/layout.json`) as one list of
cells, row by row. A layout made with four columns shows its icons in other
cells with five, so move them once. Until the desktop is built, and for a few
seconds after each unlock, Denial's own four-column home shows.

Built and run on the phone with denial 0.7.10.

## In the berlna image: automatic

The image ships `denial-plugin-manager`, `make-plugin.py` and
`lock_shortcuts.dart` (in `/usr/local/share/berlna/lock-shortcuts`), and a
user service, `berlna-lock-shortcuts.service`
(`devices/berlna/rootfs-extras/lock/`). On each session start the service
checks a stamp (the denial and plugin-manager versions, plus a hash of the
two sources). When the stamp is stale, it does steps 1-4 below with
`make-plugin.py` and applies them. The first build needs a network: it
downloads Flutter packages from pub.dev. Without one, the service retries
every 5 minutes. Denial's setup account is skipped. After a `denial` update
the stamp no longer matches, so the next session rebuilds. To turn it off:
`denial-plugins undo`, then `systemctl --user mask berlna-lock-shortcuts`.

## Build on the phone by hand (as the desktop user)

1. `sudo pacman -S denial-plugin-manager` (must match the `denial` version), then
   `denial-plugins prepare`.
2. Copy `<kit>/runtime/plugins/denial_desktop` to `~/plugins/berlna_desktop`:
   - rename the package to `berlna_desktop`, and every `package:denial_desktop/`
     import to `package:berlna_desktop/`;
   - make the relative `path:` dependencies absolute, pointing into the kit's
     runtime.
3. Copy `lock_shortcuts.dart` into `lib/src/widgets/lock/`:
   - in `lock_screen_layer.dart`, add `part 'lock_shortcuts.dart';` and
     `import '../../state/reference_shell_controller.dart';`, and add
     `FileSystemException` to the `dart:io` show list;
   - in `lock_screen_pane.dart`, right after the `_LockPluginWidgets` block,
     add:
     `if (!widget.desktop && !_authenticationVisible) _AmbientHidden(opacity: _ambientHidden, child: _LockShortcuts(onUnlockRequested: _showAuthentication)),`
   - also in `lock_screen_pane.dart`, replace the three
     `showSystemStatus: lockSettings.showSystemStatus,` arguments of the clock
     blocks with `showSystemStatus: false,`. That hides the battery/charging
     line under the clock, while `if (lockSettings.showSystemStatus)` keeps the
     status bar. The `lockScreen.showSystemStatus` setting hides both.
   - in `lock_screen_pane.dart`'s sibling `lock_pin_stage.dart`, enlarge the
     mobile PIN keys: in the stage's `keySize`, use `maxWidth * 0.29`,
     `maxHeight * 0.125` and `.clamp(64.0, 112.0)` (stock 0.25, 0.11 and
     64-92), and in the pad use `columnGap = keySize * 0.16` (stock 0.3).
   - for the five-app home row, use the edits under "Home" in
     `make-plugin.py`.
4. Run `denial-plugins add ~/plugins/berlna_desktop`,
   `denial-plugins remove denial_desktop`, then `denial-plugins apply` from
   inside the session. To go back: `denial-plugins undo`.

Redo after a `denial` update: the copy is pinned to the kit it came from.
