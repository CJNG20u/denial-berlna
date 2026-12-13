"""Parse dtc -O dts output into {path: {prop: raw}} and phandle -> path."""
import re, subprocess
def load(dtb):
    # -f: Motorola ABL's live FDT has /chosen property names dtc rejects
    # (e.g. under mmi,bl_sigs); libfdt and the kernel accept them.
    r = subprocess.run(["dtc", "-q", "-f", "-I", "dtb", "-O", "dts", dtb], capture_output=True, text=True)
    src = r.stdout
    if not src.startswith("/dts-v1/"):
        raise RuntimeError(f"dtc could not decompile {dtb}: {r.stderr[:200]}")
    nodes = {}; stack = []; ph = {}
    for line in src.splitlines():
        s = line.strip()
        m = re.match(r'^(?:[\w-]+: )*([^\s{}]+) \{$', s)
        if m:
            stack.append(m.group(1) if m.group(1) != '/' else ''); nodes['/'.join(stack) or '/'] = {}; continue
        if s == '};':
            stack.pop(); continue
        m = re.match(r'^([^\s=]+)(?: = (.*))?;$', s)
        if m and stack is not None:
            p = '/'.join(stack) or '/'; nodes.setdefault(p, {})[m.group(1)] = m.group(2)
            if m.group(1) == 'phandle': ph[int(m.group(2).strip('<>'), 16)] = p
    return nodes, ph
def cells(v): return [int(x, 16) for x in v.strip('<>').split()] if v else []
