# Shared helpers for denial-berlna scripts. Source, don't execute.
# shellcheck shell=bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Large checkouts and build outputs live OUTSIDE the repository.
SRC_DIR="${SRC_DIR:-$(dirname "$REPO_ROOT")/denial-berlna-src}"
OUT_DIR="${OUT_DIR:-$(dirname "$REPO_ROOT")/denial-berlna-out}"
LOCK_FILE="$REPO_ROOT/scripts/sources.lock"

KERNEL_SRC="$SRC_DIR/linux-perpetua"

# Optional user-local tool prefix (official Arch packages, signature-verified and
# extracted without root; see docs/BUILDING.md). System tools work too.
TOOLS_PREFIX="${TOOLS_PREFIX:-$SRC_DIR/tools/root}"
if [[ -d "$TOOLS_PREFIX/usr/bin" ]]; then
	export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
	# Private libraries of prefix binaries (liblld*, qemu deps). Appended last so
	# they never shadow system libraries.
	export DENIAL_TOOLS_LIBDIR="$TOOLS_PREFIX/usr/lib"
	export LD_LIBRARY_PATH="${LD_LIBRARY_PATH:+$LD_LIBRARY_PATH:}$DENIAL_TOOLS_LIBDIR"
fi
DTB_NAME="sm7325-motorola-berlna"
# Kernel command line carried in the payload DTB (/chosen/bootargs). Defined
# once so packaging and validation cannot drift apart.
#  rdinit=/init           diagnostic initramfs
#  clk/pd_ignore_unused   do not switch off what ABL left running
#  panic=30               a panic reboots after 30 s (back to stock boot)
#  panic_on_oops=1        an oops is fatal too, instead of a half-dead kernel
#  loglevel=8, initcall_debug   ramoops keeps the last initcall before a hang
BERLNA_CMDLINE="rdinit=/init loglevel=8 printk.devkmsg=on clk_ignore_unused pd_ignore_unused panic=30 panic_on_oops=1 initcall_debug"
# Phase 5H diagnostic payload only (package-chainload.sh -diag-5h), which also
# enables /chosen/framebuffer@e1000000 in its payload DTB:
#  console=tty0 fbcon=font:TER16x32   kernel log on the panel via simpledrm
#  berlna.breadcrumb=1                six-band codes 33-44 through early boot
#  panic=45                           a reset ~45 s after "Starting kernel"
#                                     means a panic; ~30 s means something else
BERLNA_DIAG_CMDLINE="${BERLNA_CMDLINE/panic=30/panic=45} console=tty0 fbcon=font:TER16x32 berlna.breadcrumb=1"

# Reproducibility knobs
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1765584000}"   # 2025-12-13T00:00:00Z
export KBUILD_BUILD_TIMESTAMP="${KBUILD_BUILD_TIMESTAMP:-@$SOURCE_DATE_EPOCH}"
export KBUILD_BUILD_USER="${KBUILD_BUILD_USER:-denial-berlna}"
export KBUILD_BUILD_HOST="${KBUILD_BUILD_HOST:-builder}"
export KBUILD_BUILD_VERSION="${KBUILD_BUILD_VERSION:-1}"
# Empty but set: stops setlocalversion appending "+" for the patched tree.
export LOCALVERSION="${LOCALVERSION:-}"
export LC_ALL=C
export TZ=UTC

log()  { printf '\033[1;34m[%s]\033[0m %s\n' "$(basename "$0")" "$*" >&2; }
die()  { printf '\033[1;31m[%s] ERROR:\033[0m %s\n' "$(basename "$0")" "$*" >&2; exit 1; }

need() {
	local missing=()
	for t in "$@"; do command -v "$t" >/dev/null 2>&1 || missing+=("$t"); done
	((${#missing[@]} == 0)) || die "missing host tools: ${missing[*]}"
}

# lock_get <name> <field>  (fields: url ref sha)
lock_get() {
	awk -v n="$1" -v f="$2" '
		/^[[:space:]]*#/ || NF < 4 { next }
		$1 == n { if (f=="url") print $2; else if (f=="ref") print $3; else if (f=="sha") print $4; found=1 }
		END { if (!found) exit 1 }' "$LOCK_FILE" || die "no '$1' in sources.lock"
}

# Evidence-directory suffix: "-dirty" for a non-zero change count, else empty.
# Always succeeds, so `x=$(dirty_suffix N)` is safe under `set -e` on a clean
# checkout (P8-1 review L1: `$( ((n)) && echo -dirty)` failed there).
dirty_suffix() {
	if (($1)); then echo -dirty; fi
	return 0
}

# EXIT-trap cleanup of a host background process (QEMU or a local server).
# Safe under `set -euo pipefail` when the PID is empty, unset or already
# reaped, so the trap can never fail and skip the rest of the cleanup
# (P8-1 re-review: `kill ""` returned 1 after the VM had exited).
stop_pid() {
	local pid=${1:-}
	[[ $pid =~ ^[0-9]+$ ]] || return 0
	kill "$pid" 2>/dev/null || true
	wait "$pid" 2>/dev/null || true
	return 0
}

# Refuse to run anything that could talk to a phone.
assert_no_device_ops() {
	if [[ "${DENIAL_BERLNA_ALLOW_DEVICE:-}" != "" ]]; then
		die "DENIAL_BERLNA_ALLOW_DEVICE is set, but these scripts never touch devices. Unset it."
	fi
}

# Match tests/qemu-chainload.sh, including the absence of a network device.
dump_qemu_virt_dtb() {
	timeout 30 qemu-system-aarch64 -M "virt,dumpdtb=$1" -cpu max -smp 2 -m 2048 \
		-nographic -nic none
}
