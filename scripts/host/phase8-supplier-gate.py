#!/usr/bin/env python3
"""Phase 8 display supplier gate. HOST ONLY: reads a DTB, a kernel source tree
and a resolved .config; touches no device.

The stage-1 initramfs is RAM-only and loads no modules. A display node whose
supplier (regulator, clock, power domain, interconnect, PHY, IOMMU, reset,
GPIO or pin controller) has no built-in driver can never probe. The sixth
physical boot (P8-1) showed exactly that: the DSI controller's refgen-supply
names the 0x88e7000 refgen regulator, whose driver was =m, so msm_dsi
deferred for ever and no MSM DRM device appeared (reports/phase-8-sixth-boot.md).

For every enabled node under the display subsystem, each provider referenced
by those properties is resolved through its #*-cells, walked up to the nearest
node with a compatible, and every compatible is mapped to the Kconfig symbols
that build its driver (through the Makefiles, composite objects included).
The provider must be enabled and at least one matching driver must be =y.

  phase8-supplier-gate.py DTB KSRC CONFIG [--expect-missing COMPATIBLE ...]

--expect-missing records a known defect of an already-booted artifact: the
gate then passes only if exactly those provider compatibles fail.
"""
import os, re, struct, subprocess, sys

ROOT = "/soc@0/display-subsystem@ae00000"


def parse_fdt(blob):
    magic, _tot, off_struct, off_strings = struct.unpack_from(">4I", blob, 0)
    if magic != 0xD00DFEED:
        sys.exit("not a DTB")
    nodes, stack, pos = {}, [], off_struct

    def name_at(o):
        return blob[o:blob.index(b"\0", o)].decode()

    while True:
        (tok,) = struct.unpack_from(">I", blob, pos)
        pos += 4
        if tok == 1:  # BEGIN_NODE
            end = blob.index(b"\0", pos)
            name = blob[pos:end].decode()
            pos = (end + 4) & ~3
            stack.append(name)
            path = "/" + "/".join(s for s in stack if s) if any(stack) else "/"
            nodes[path] = {}
        elif tok == 2:  # END_NODE
            stack.pop()
        elif tok == 3:  # PROP
            ln, nameoff = struct.unpack_from(">II", blob, pos)
            pos += 8
            path = "/" + "/".join(s for s in stack if s) if any(stack) else "/"
            nodes[path][name_at(off_strings + nameoff)] = blob[pos:pos + ln]
            pos = (pos + ln + 3) & ~3
        elif tok == 4:
            continue
        elif tok == 9:
            break
        else:
            sys.exit(f"bad FDT token {tok}")
    return nodes


def cells(v):
    return [x for (x,) in struct.iter_unpack(">I", v)] if len(v) % 4 == 0 else []


def strings(v):
    return [s.decode() for s in v.split(b"\0") if s]


def config(path):
    out = {}
    for line in open(path):
        m = re.fullmatch(r"(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set", line.strip())
        if m:
            out[m[1] or m[3]] = m[2] if m[1] else "n"
    return out


def makefile_lines(path):
    if not os.path.exists(path):
        return []
    return open(path).read().replace("\\\n", " ").splitlines()


def kconfig_chain(ksrc, cfile):
    """Kconfig symbols that must all be y for cfile to be built in, or None."""
    d, rel = os.path.dirname(cfile), os.path.basename(cfile)[:-2] + ".o"
    syms = []
    for _ in range(8):
        lines = makefile_lines(os.path.join(ksrc, d, "Makefile"))
        for _ in range(8):
            hit = None
            tok = re.compile(r"(^|[\s=])" + re.escape(rel) + r"(\s|$)")
            for line in lines:
                if ("+=" in line or ":=" in line) and tok.search(line):
                    hit = line
                    break
            if hit is None:
                break
            m = re.match(r"\s*obj-(\$\((CONFIG_\w+)\)|y)\s*[+:]?=", hit)
            if m:
                if m[2]:
                    syms.append(m[2])
                return syms
            m = re.match(r"\s*([\w-]+?)-(\$\((CONFIG_\w+)\)|y|objs)\s*[+:]?=", hit)
            if not m:
                return None
            if m[3]:
                syms.append(m[3])
            rel = m[1] + ".o"
        if not d or d == "drivers":
            return None
        rel = os.path.basename(d) + "/" + rel
        d = os.path.dirname(d)
    return None


def main():
    args = sys.argv[1:]
    expect = set()
    if "--expect-missing" in args:
        i = args.index("--expect-missing")
        expect = set(args[i + 1:])
        args = args[:i]
    if len(args) != 3:
        sys.exit(__doc__)
    dtb, ksrc, cfgpath = args
    nodes = parse_fdt(open(dtb, "rb").read())
    cfg = config(cfgpath)
    by_phandle = {}
    for p, props in nodes.items():
        if "phandle" in props:
            by_phandle[cells(props["phandle"])[0]] = p

    def enabled(p):
        while p:
            if nodes.get(p, {}).get("status", b"okay\0").rstrip(b"\0") not in (b"okay", b"ok"):
                return False
            p = p.rsplit("/", 1)[0]
        return True

    def provider(p):
        while p:
            if "compatible" in nodes.get(p, {}):
                return p
            p = p.rsplit("/", 1)[0]
        return None

    specs = {"clocks": "#clock-cells", "power-domains": "#power-domain-cells",
             "interconnects": "#interconnect-cells", "phys": "#phy-cells",
             "iommus": "#iommu-cells", "resets": "#reset-cells"}
    refs = {}  # provider node -> set of "consumer:prop"
    for p, props in nodes.items():
        if not (p == ROOT or p.startswith(ROOT + "/")) or not enabled(p):
            continue
        for k, v in props.items():
            c = cells(v)
            targets = []
            if k.endswith("-supply") and c:
                targets = [c[0]]
            elif re.fullmatch(r"pinctrl-\d+", k):
                targets = c
            elif k in specs or k.endswith("-gpios") or k == "gpios":
                cellprop = specs.get(k, "#gpio-cells")
                i = 0
                while i < len(c):
                    t = by_phandle.get(c[i])
                    if t is None:
                        sys.exit(f"FAIL {p}:{k}: unresolved phandle {c[i]:#x}")
                    n = cells(nodes[t].get(cellprop, b""))
                    if not n:
                        sys.exit(f"FAIL {p}:{k}: provider {t} has no {cellprop}")
                    targets.append(c[i])
                    i += 1 + n[0]
            for ph in targets:
                t = by_phandle.get(ph)
                if t is None:
                    sys.exit(f"FAIL {p}:{k}: unresolved phandle {ph:#x}")
                pv = provider(t)
                if pv is None:
                    sys.exit(f"FAIL {p}:{k}: {t} has no compatible ancestor")
                refs.setdefault(pv, set()).add(f"{p.rsplit('/', 1)[1]}:{k}")

    failures, ok = {}, 0
    for pv in sorted(refs):
        compats = strings(nodes[pv]["compatible"])
        if pv == ROOT or pv.startswith(ROOT + "/"):
            # Providers inside the display subsystem are msm itself (DSI PHY
            # clocks, MDSS interrupt/interconnect); they share its build.
            files = [("drivers/gpu/drm/msm", ["CONFIG_DRM_MSM"])]
        else:
            files = []
            for c in compats:
                r = subprocess.run(["grep", "-rlF", "--include=*.c", f'"{c}"', "drivers"],
                                   cwd=ksrc, capture_output=True, text=True)
                for f in r.stdout.split():
                    files.append((f, kconfig_chain(ksrc, f)))
        users = ", ".join(sorted(refs[pv]))
        if not enabled(pv):
            failures[pv] = (compats, f"provider disabled (used by {users})")
            continue
        built = [f for f, s in files if s is not None and all(cfg.get(x, "n") == "y" for x in s)]
        if built:
            ok += 1
            print(f"ok   {pv} [{compats[0]}] built in: {built[0]} (used by {users})")
        else:
            why = "; ".join(f"{f}: {'/'.join(f'{x}={cfg.get(x, chr(110))}' for x in s) if s else 'Kconfig not found'}"
                            for f, s in files) or "no driver in tree"
            failures[pv] = (compats, f"{why} (used by {users})")
    for pv, (compats, why) in failures.items():
        tag = "KNOWN-DEFECT" if expect & set(compats) else "FAIL"
        print(f"{tag} {pv} {compats}: {why}")
    hit = {c for compats, _ in failures.values() for c in compats if c in expect}
    unexpected = [pv for pv, (compats, _) in failures.items() if not expect & set(compats)]
    if unexpected:
        sys.exit(f"FAIL supplier gate: {len(unexpected)} display supplier(s) without a built-in driver")
    if expect and not hit:
        sys.exit(f"FAIL supplier gate: expected known defect {sorted(expect)} is not present")
    print(f"PASS supplier gate: {ok} display supplier(s) built in"
          + (f"; known defect reproduced: {sorted(hit)}" if hit else ""))


main()
