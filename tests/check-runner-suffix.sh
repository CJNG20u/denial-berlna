#!/usr/bin/env bash
# P8-1 review L1 regression: evidence naming must work on a clean checkout
# under `set -e` (scripts/lib.sh), and no runner may reintroduce the failing
# `$( ((n)) && echo ...)` form. Host only, seconds.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
x="run$(dirty_suffix 0)"
[[ $x == run ]] || die "clean suffix: $x"
x="run$(dirty_suffix 3)"
[[ $x == run-dirty ]] || die "dirty suffix: $x"
# The old form, in a child shell with the same options, must still fail:
# proof that this test detects the defect it guards against.
if bash -c 'set -euo pipefail; n=0; x="run$( ((n)) && echo -dirty)"; true' 2>/dev/null; then
	die "the shell no longer fails on the old form; re-check this test"
fi
if grep -rnE --exclude=check-runner-suffix.sh '\$\( *\(\([^)]*\)\) *&& *echo [^|)]*\)' tests scripts tools | grep -v "^[^:]*:[0-9]*:#"; then
	die "an arithmetic test without a success fallback inside a command substitution"
fi
echo "PASS evidence suffix on clean and dirty trees; no failing form left in runners"
