# berlna-update

Updates the phone without losing its fixes. Install as root:

    install -m755 berlna-update /usr/local/bin/berlna-update
    install -Dm644 -t /usr/local/share/berlna/patches/dmail     ../../../../services/modem/dmail/*.patch
    install -Dm644 -t /usr/local/share/berlna/patches/callaudio ../../../../services/audio/callaudio/*.patch

| Command | Does |
|---|---|
| `berlna-update --check` | Shows the plan: pending updates, held packages with newer builds, whether the denial shell updates. Refreshes pacman's package lists (`pacman -Sy`), changes nothing installed. |
| `berlna-update` | Shows the plan, asks, runs `pacman -Su`, rebuilds the held packages, restarts dmail/callaudio (not during a call), runs the checks. Stops when the denial shell is in the update unless `--allow-denial`. |
| `berlna-update --rebuild` | Rebuilds the held packages only. |
| `berlna-update --health` | The checks only: dmail, VoLTE, mobile data, callaudio, the Voice Call profile, the berlna files, the hold, failed units, `.pacnew` files. |

How a held package is rebuilt: Denial versions phonewave packages as
`<date of the last commit to the service>.r<number of commits to it>`, so the
script clones github.com/denialwm/phonewave, takes the commit with that count,
checks its date, applies the berlna patches, runs `cargo test`, and installs
the result as a package with pkgrel 1.1. A patch that does not apply or a
failing test keeps the installed build.

**Trust:** Denial's packages are signed; the git source is not. A rebuild runs
and installs code from GitHub as it is at that moment. Review the upstream
changes to dmail and callaudio before a rebuild if that matters.

**Status (2026-12-21):** `--check` tested on the phone (pending: 60-odd
packages including the denial shell; dmail 2026.12.20.r54 and callaudio
2026.12.19.r10 to rebuild). The rebuild and full update have not been run yet.

The denial shell is not rebuilt automatically: after a `denial` update, redo
the lock-screen shortcuts plugin (`denial/phonewave/shell/lock-shortcuts/`).
