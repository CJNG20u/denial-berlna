#!/usr/bin/env python3
"""Tiny parser for `dtc -I dtb -O dts` output: prints `path<TAB>prop<TAB>value` lines.

Usage: dtc -I dtb -O dts -q x.dtb | python3 -I tests/dtbinfo.py
"""
import re
import sys

stack = []
node_re = re.compile(r'^\s*(?:[\w,.-]+:\s*)?([\w,.@+-]+|/)\s*\{\s*$')
prop_re = re.compile(r'^\s*([\w,.#?+-]+)\s*(?:=\s*(.*?))?;\s*$')

for line in sys.stdin:
    if line.strip().startswith('/dts-v1/'):
        continue
    m = node_re.match(line)
    if m:
        name = m.group(1)
        stack.append('' if name == '/' else name)
        path = '/' + '/'.join(s for s in stack if s)
        print(f"{path}\t__node__\t")
        continue
    if line.strip() == '};':
        if stack:
            stack.pop()
        continue
    m = prop_re.match(line)
    if m and stack:
        path = '/' + '/'.join(s for s in stack if s)
        print(f"{path}\t{m.group(1)}\t{(m.group(2) or '').strip()}")
