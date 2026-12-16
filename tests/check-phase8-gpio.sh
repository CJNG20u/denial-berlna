#!/usr/bin/env bash
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp kernel/phase8/berlna-adc-diag.h "$work/"
patch -s --batch --fuzz=0 -d "$work" -p1 <kernel/phase8/0003-berlna-gpio2.patch
cc -std=c11 -Wall -Wextra -Werror -I"$work" -Ikernel/phase8 tests/phase8-gpio.c -o "$work/probe"
"$work/probe"
