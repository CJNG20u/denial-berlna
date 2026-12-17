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
cea79e13ad50c7b6130346d86e5d6c494f465986e1111865ea092a88b3a4d77e  monitor.py
e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708  phase9_events.py
2cd8675ab48e799b9f775d7fabd25fd2b434e02498bf877f000a7c41a1bc2d61  acm-log.py
PINS
sha256sum -c --quiet SHA256SUMS
printf '%s\n' "$PWD"
