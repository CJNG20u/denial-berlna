# Parse dtc -O dts output into {path: {prop: raw}} and phandle -> path.
import re, subprocess
def load(dtb):
    src = subprocess.run(["dtc","-q","-I","dtb","-O","dts",dtb],check=True,capture_output=True,text=True).stdout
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
