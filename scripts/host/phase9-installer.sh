#!/usr/bin/env bash
# Host-only build/test of the unactivated physical installer implementation.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
need cc aarch64-linux-gnu-gcc sha256sum
w=$(mktemp -d "$OUT_DIR/standalone-installer.XXXXXXXX")
echo "$w"
cc -Wall -Wextra -Werror -O2 -fsanitize=undefined -I "$REPO_ROOT/tools/standalone" \
    "$REPO_ROOT/tests/install-window.c" -o "$w/install-window" || exit 1
"$w/install-window" || exit 1
cc -Wall -Wextra -Werror -O2 -fsanitize=undefined -I "$REPO_ROOT/tools/standalone" \
    "$REPO_ROOT/tests/install-core.c" "$REPO_ROOT/tools/standalone/install-core.c" \
    "$REPO_ROOT/tools/standalone/sha256.c" -o "$w/install-core" || exit 1
"$w/install-core" || exit 1
aarch64-linux-gnu-gcc -static -Wall -Wextra -Werror -O2 -I "$REPO_ROOT/tools/standalone" \
    "$REPO_ROOT/tools/standalone/install.c" "$REPO_ROOT/tools/standalone/install-core.c" \
    "$REPO_ROOT/tools/standalone/sha256.c" -o "$w/standalone-install-aarch64" || exit 1
sha256sum "$w/standalone-install-aarch64" >"$w/SHA256SUMS"
cat "$w/SHA256SUMS"
echo "PASS bounded physical installer policy and static ARM64 installer compiled; no activation or device access"
