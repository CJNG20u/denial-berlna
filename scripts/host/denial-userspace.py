#!/usr/bin/env python3
"""Phase 6G/6H: resolve the official Denial Mobile image from its signed
repositories. HOST ONLY: reads pacman sync databases; installs nothing,
runs no package code, touches no device.

  resolve DBDIR LISTDIR [--droidloom] [--lock FILE] [--minimal | --emulation | --display]
        Resolve image/packages/base + image/packages/phonewave (phonewave's
        image/build package lists) the way pacman would, with the repository
        order of `image/build --published`:
            denial-phone, core, extra, alarm, aur, denial[, droidloom]
        and report package count, download and installed size, the largest
        packages, every repository's share, and unresolved dependencies.
        --minimal resolves only the graphical core (see MINIMAL) instead.
        --emulation selects the graphical core with software Mesa for QEMU.
        --display selects the berlna display-only milestone set (see DISPLAY).
        --lock writes "repo name version sha256" lines: the pinned set.

DBDIR holds <repo>.db for each repository; signatures are checked by the
runner, not here. Sizes are the databases' %ISIZE% and %CSIZE%: installed
bytes, not resident memory.
"""
import re
import sys
import tarfile
from pathlib import Path

REPOS = ["denial-phone", "core", "extra", "alarm", "aur", "denial"]
# The graphical core of a RAM-only diagnostic session: the base system, the
# compositor (which pulls its engine, seat, input and Wayland), and Mesa for
# the Adreno. phonewave-system is left out: it depends on phonewave-image,
# the meta-package of the whole image.
MINIMAL = ["base", "denial", "mesa-denial", "vulkan-freedreno-denial"]
# EMULATION ONLY: the same core with Arch's Mesa (llvmpipe) and lavapipe in
# place of mesa-denial, which has no software or virtio renderer. For QEMU
# tests and the display-only investigation; never the phone's GPU stack.
EMULATION = ["base", "denial", "mesa", "vulkan-swrast"]
# berlna DISPLAY-ONLY milestone (Phase 8): the emulation set validated in
# Phase 7, so llvmpipe renders while MSM KMS (no GPU) scans out, plus
# diffutils, whose cmp denial-session needs for a root-owned outputs.conf.
DISPLAY = EMULATION + ["diffutils"]
# What denial itself requires that a RAM-only diagnostic session would not
# use; reported, not removed (that would need repackaging).
DIAG_UNUSED = ["git", "xorg-xwayland", "zenity", "xdg-desktop-portal-gtk",
               "adobe-source-han-sans-cn-fonts", "ddcutil", "noto-fonts-emoji"]


def parse_db(path):
    pkgs = {}
    with tarfile.open(path, mode="r:*") as t:
        for m in t.getmembers():
            if not m.name.endswith("/desc"):
                continue
            text = t.extractfile(m).read().decode()
            fields, key = {}, None
            for line in text.splitlines():
                if line.startswith("%") and line.endswith("%"):
                    key = line.strip("%")
                    fields[key] = []
                elif line and key:
                    fields[key].append(line)
            depends_m = m.name[:-4] + "depends"
            try:
                extra = t.extractfile(depends_m)
            except KeyError:
                extra = None
            if extra:
                key = None
                for line in extra.read().decode().splitlines():
                    if line.startswith("%") and line.endswith("%"):
                        key = line.strip("%")
                        fields[key] = []
                    elif line and key:
                        fields[key].append(line)
            name = fields["NAME"][0]
            pkgs[name] = {
                "name": name,
                "version": fields["VERSION"][0],
                "isize": int(fields.get("ISIZE", ["0"])[0]),
                "csize": int(fields.get("CSIZE", ["0"])[0]),
                "sha256": fields.get("SHA256SUM", ["-"])[0],
                "depends": fields.get("DEPENDS", []),
                "provides": fields.get("PROVIDES", []),
                "groups": fields.get("GROUPS", []),
            }
    return pkgs


# ---- pacman's version comparison (alpm_pkg_vercmp / rpmvercmp) ----------

def _rpmvercmp(a, b):
    if a == b:
        return 0
    sa = re.findall(r"\d+|[a-zA-Z]+", a)
    sb = re.findall(r"\d+|[a-zA-Z]+", b)
    for x, y in zip(sa, sb):
        if x.isdigit() and y.isdigit():
            x, y = int(x), int(y)
            if x != y:
                return 1 if x > y else -1
        elif x.isdigit() != y.isdigit():
            return 1 if x.isdigit() else -1
        elif x != y:
            return 1 if x > y else -1
    if len(sa) == len(sb):
        return 0
    rest = (sa if len(sa) > len(sb) else sb)[min(len(sa), len(sb))]
    longer = 1 if len(sa) > len(sb) else -1
    return longer if rest.isdigit() else -longer


def _split(v):
    epoch, _, rest = v.rpartition(":") if ":" in v else ("0", "", v)
    ver, _, rel = rest.partition("-")
    return int(epoch or 0), ver, rel


def vercmp(a, b):
    ea, va, ra = _split(a)
    eb, vb, rb = _split(b)
    if ea != eb:
        return 1 if ea > eb else -1
    c = _rpmvercmp(va, vb)
    if c or not ra or not rb:
        return c
    return _rpmvercmp(ra, rb)


DEP = re.compile(r"^([^<>=:]+)(?:(>=|<=|=|<|>)(.+))?$")


def satisfies(version, op, want):
    if not op:
        return True
    c = vercmp(version, want)
    return {"=": c == 0, ">=": c >= 0, "<=": c <= 0, ">": c > 0, "<": c < 0}[op]


class Resolver:
    def __init__(self, dbdir, repos):
        self.repos = [(r, parse_db(Path(dbdir) / f"{r}.db")) for r in repos]
        self.chosen, self.unresolved = {}, []
        self.providers = {}
        for repo, pkgs in self.repos:
            for p in pkgs.values():
                for prov in p["provides"]:
                    self.providers.setdefault(DEP.match(prov).group(1), []).append((repo, p, prov))

    def find(self, dep):
        m = DEP.match(dep.split(":", 1)[0].strip() if ": " in dep else dep.strip())
        name, op, want = m.group(1), m.group(2), m.group(3)
        if name in self.chosen:
            return self.chosen[name]
        for repo, pkgs in self.repos:      # a package with that name first
            p = pkgs.get(name)
            if p and satisfies(p["version"], op, want):
                return repo, p
        for repo, p, prov in self.providers.get(name, []):   # then a provider
            pm = DEP.match(prov)
            if not op or satisfies(pm.group(3) or p["version"], op, want):
                return repo, p
        return None

    def target(self, name):
        """An explicit target joins the transaction before any dependency,
        so what it provides satisfies later dependencies (pacman -S)."""
        hit = self.find(name)
        if not hit:
            return
        repo, p = hit
        self.chosen.setdefault(p["name"], (repo, p))
        for prov in p["provides"]:
            self.chosen.setdefault(DEP.match(prov).group(1), (repo, p))

    def add(self, dep, why):
        if dep in self.chosen and why != "image list":
            return
        group = [(r, p) for r, pkgs in self.repos for p in pkgs.values() if dep in p["groups"]]
        if group and not self.find(dep):
            for _, p in group:
                self.add(p["name"], dep)
            return
        hit = self.find(dep)
        if not hit:
            self.unresolved.append((dep, why))
            return
        repo, p = hit
        if p["name"] in self.chosen and why != "image list":
            return
        if getattr(self, "_done", None) is None:
            self._done = set()
        if p["name"] in self._done:
            return
        self._done.add(p["name"])
        self.chosen[p["name"]] = (repo, p)
        for prov in p["provides"]:
            self.chosen.setdefault(DEP.match(prov).group(1), (repo, p))
        for d in p["depends"]:
            self.add(d, p["name"])


def read_list(path):
    return [l.strip() for l in Path(path).read_text().splitlines()
            if l.strip() and not l.lstrip().startswith("#")]


def mib(n):
    return n / (1 << 20)


def main(argv):
    if len(argv) < 3 or argv[0] != "resolve":
        sys.exit(__doc__)
    dbdir, listdir = argv[1], argv[2]
    droidloom = "--droidloom" in argv
    minimal = "--minimal" in argv
    emulation = "--emulation" in argv
    display = "--display" in argv
    lock = argv[argv.index("--lock") + 1] if "--lock" in argv else None
    repos = REPOS + (["droidloom"] if droidloom else [])
    res = Resolver(dbdir, repos)
    wanted = (DISPLAY if display else EMULATION if emulation else MINIMAL if minimal else
              read_list(Path(listdir) / "base") + read_list(Path(listdir) / "phonewave"))
    if droidloom:
        wanted += ["droidloom-runtime", "droidloom-image"]
    for w in wanted:
        res.target(w)
    for w in wanted:
        res.add(w, "image list")
    unique = {p["name"]: (r, p) for r, p in res.chosen.values()}
    isize = sum(p["isize"] for _, p in unique.values())
    csize = sum(p["csize"] for _, p in unique.values())
    label = ("berlna display-only software-rendering core" if display
             else "EMULATION ONLY software-rendering core" if emulation else "minimal graphical core" if minimal
             else "full image" + (" + Droidloom" if droidloom else ""))
    print(f"selection={label}")
    print(f"requested={len(wanted)} packages={len(unique)}")
    print(f"download_mib={mib(csize):.1f} installed_mib={mib(isize):.1f}")
    per = {}
    for r, p in unique.values():
        n, s = per.get(r, (0, 0))
        per[r] = (n + 1, s + p["isize"])
    for r in repos:
        if r in per:
            print(f"repo {r}: {per[r][0]} packages, {mib(per[r][1]):.1f} MiB installed")
    for r, p in sorted(unique.values(), key=lambda x: -x[1]["isize"])[:15]:
        print(f"largest {mib(p['isize']):8.1f} MiB  {p['name']} {p['version']} [{r}]")
    if minimal:
        for name in DIAG_UNUSED:
            if name in unique:
                print(f"diag-unused {mib(unique[name][1]['isize']):7.1f} MiB  {name} (required by denial)")
    for dep, why in res.unresolved:
        print(f"unresolved {dep} (needed by {why})")
    if lock:
        with open(lock, "w") as f:
            import hashlib
            f.write(f"# Resolved {label}: {len(unique)} packages. repo name version sha256\n")
            for r in repos:
                digest = hashlib.sha256((Path(dbdir) / f"{r}.db").read_bytes()).hexdigest()
                f.write(f"# db {r} {digest}\n")
            for name in sorted(unique):
                r, p = unique[name]
                f.write(f"{r} {name} {p['version']} {p['sha256']}\n")
    return 1 if res.unresolved else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
