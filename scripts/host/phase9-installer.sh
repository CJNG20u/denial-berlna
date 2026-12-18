#!/usr/bin/env bash
# Host-only build/test of the physical installer and thermal witness.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
need cc aarch64-linux-gnu-gcc sha256sum
gate_arg=${1:-}
w=$(mktemp -d "$OUT_DIR/standalone-installer.XXXXXXXX")
echo "$w"
mkdir -p "$w/include"
if [[ -n $gate_arg ]]; then
    gate=$(realpath -e "$gate_arg")
    [[ -f $gate && ! -L $gate && $(stat -c %s "$gate") == 64 ]]
    token=$(cat "$gate")
else
    token=$(printf 'a%.0s' {1..64})
fi
[[ ${#token} == 64 && -z $(printf '%s' "$token" | tr -d '0-9a-f') ]]
printf '#define BERLNA_PHYSICAL_GATE_TOKEN "%s"\n' "$token" >"$w/include/physical-gate.h"
python3 -I -B - "$REPO_ROOT" "$OUT_DIR" "$w/include" <<'GEN'
import re, sys
from pathlib import Path
repo, out, inc = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo / 'scripts/host'))
import phase9_target as t
ref = t.pinned(out / 'device-backup/partitions.txt', t.REFERENCE)
with (inc / 'inventory.h').open('w') as f:
    print('static const struct entry reference[] = {', file=f)
    for line in ref.decode('ascii').splitlines():
        name, node, size = line.split()
        disk, index = re.fullmatch(r'/dev/block/sd([a-f])([0-9]*)', node).groups()
        print(f"""{{'{disk}', {int(index or 0)}, "{name}", {int(size)}ULL}},""", file=f)
    print('};', file=f)
GEN
cc -Wall -Wextra -Werror -O2 -fsanitize=undefined -I "$REPO_ROOT/tools/standalone" \
    "$REPO_ROOT/tests/install-window.c" -o "$w/install-window" || exit 1
"$w/install-window" || exit 1
cc -Wall -Wextra -Werror -O2 -fsanitize=undefined -I "$REPO_ROOT/tools/standalone" \
    "$REPO_ROOT/tests/install-core.c" "$REPO_ROOT/tools/standalone/install-core.c" \
    "$REPO_ROOT/tools/standalone/sha256.c" -o "$w/install-core" || exit 1
"$w/install-core" || exit 1
cc -Wall -Wextra -Werror -O2 -fsanitize=undefined -I "$REPO_ROOT/tools/standalone" \
    "$REPO_ROOT/tests/install-end-to-end.c" "$REPO_ROOT/tools/standalone/install-core.c" \
    "$REPO_ROOT/tools/standalone/sha256.c" -o "$w/install-end-to-end" || exit 1
"$w/install-end-to-end" || exit 1
aarch64-linux-gnu-gcc -static -Wall -Wextra -Werror -O2 -DINSTALL_BIND \
    -I "$w/include" -I "$REPO_ROOT/tools/standalone" \
    "$REPO_ROOT/tools/standalone/install.c" "$REPO_ROOT/tools/standalone/install-core.c" \
    "$REPO_ROOT/tools/standalone/sha256.c" -o "$w/standalone-install-aarch64" || exit 1
aarch64-linux-gnu-gcc -static -Wall -Wextra -Werror -O2 \
    -I "$w/include" -I "$REPO_ROOT/tools/standalone" \
    "$REPO_ROOT/tools/standalone/thermal-witness.c" -o "$w/thermal-witness-aarch64" || exit 1
sha256sum "$w/standalone-install-aarch64" "$w/thermal-witness-aarch64" >"$w/SHA256SUMS"
cat "$w/SHA256SUMS"
echo "PASS bounded installer policy, actual installer and thermal witness compiled; no activation or device access"
