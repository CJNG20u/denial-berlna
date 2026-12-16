#!/usr/bin/env bash
# P8-1 re-review regression: a runner's EXIT trap must succeed and remove its
# work directory when the background PID is empty, unset, already exited or
# still running, under the same `set -euo pipefail` as scripts/lib.sh.
# Host only, seconds; starts only `sleep` children.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
lib="$REPO_ROOT/scripts/lib.sh"
case_rc() { # $1 setup run before a clean exit; prints "rc leftover"
	local d
	d=$(mktemp -d "${TMPDIR:-/tmp}/trap.XXXXXX")
	bash -c 'source "$1"; work=$2; trap '"'"'stop_pid "${vm:-}"; rm -rf -- "$work"'"'"' EXIT; '"$1"'; true' \
		_ "$lib" "$d" >/dev/null 2>&1 && rc=0 || rc=$?
	if [[ -e $d ]]; then echo "$rc leftover"; rm -rf -- "$d"; else echo "$rc clean"; fi
}
for setup in 'vm=' 'unset vm' 'sleep 0 & vm=$!; wait "$vm"' 'sleep 0 & vm=$!; wait "$vm"; vm=' \
	'sleep 30 & vm=$!' 'vm=999999999'; do
	got=$(case_rc "$setup")
	[[ $got == "0 clean" ]] || die "EXIT trap after '$setup': $got (want 0 clean)"
	echo "PASS EXIT trap after '$setup': rc 0, work directory removed"
done
# The old form must still fail in a child shell: proof this test detects it.
if bash -c 'set -euo pipefail; trap '"'"'kill "${vm:-}" 2>/dev/null'"'"' EXIT; vm=; true' 2>/dev/null; then
	die "the shell no longer fails on the old trap; re-check this test"
fi
if grep -rnE --exclude=check-runner-trap.sh "trap '[^']*kill " tests scripts tools; then
	die "an EXIT trap calls kill directly; use stop_pid"
fi
echo "PASS runner EXIT traps: empty, exited and live PIDs cleaned up with rc 0"
