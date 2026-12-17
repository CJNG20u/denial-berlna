#!/usr/bin/env bash
# Stage only a private host monitor. The reviewed r6 package remains immutable.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
package="$OUT_DIR/UNSAFE-chainload-phase9-discovery-r6"
(
    cd "$package"
    echo '1f84b71e6a888949566b54aab266c3c20edafc65e326f18a79127bddd9407193  SHA256SUMS' | sha256sum -c --quiet -
    sha256sum -c --quiet SHA256SUMS
    (cd monitor && sha256sum -c --quiet SHA256SUMS)
)
cd "$REPO_ROOT"
cmp scripts/host/phase9_events.py "$package/monitor/phase9_events.py"
dir=$(mktemp -d /tmp/berlna-p9-monitor.XXXXXXXX)
mkdir "$dir/monitor"
cp scripts/host/{monitor.py,phase9_events.py,acm-log.py} "$dir/monitor/"
cd "$dir/monitor"
cat >SHA256SUMS <<'PINS'
0771664644b228821e86e8e1a57711074fa481f8fdec90fc1d61964dcd7c04c6  monitor.py
e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708  phase9_events.py
2954f68737f5efc038faeb33230f0402a87f2cd12b8e7dc85a47a2de0ef39268  acm-log.py
PINS
sha256sum -c --quiet SHA256SUMS
printf '%s\n' "$PWD"
