#!/usr/bin/env python3
"""Download exactly the packages a userspace lock names. HOST ONLY.

  fetch-locked.py LOCK DBDIR CACHEDIR [REUSEDIR]

For every "repo name version sha256" line of LOCK, finds the file name in
DBDIR/<repo>.db (the snapshot whose digests the lock records), downloads the
package and its detached signature into CACHEDIR unless already there, and
refuses any file whose SHA-256 differs from the lock. Signatures are checked
afterwards by pacman (and the runner), against the pinned keys.
"""
import hashlib
import subprocess
import sys
import tarfile
from pathlib import Path

BASE = {
    "denial-phone": "https://packages.denialwm.org/phone/aarch64/",
    "denial": "https://packages.denialwm.org/arch/aarch64/",
    "droidloom": "https://denialwm.github.io/droidloom/aarch64/",
}
ALARM = "http://mirror.archlinuxarm.org/aarch64/{repo}/"


def filenames(db):
    out = {}
    with tarfile.open(db, "r:*") as t:
        for m in t.getmembers():
            if m.name.endswith("/desc"):
                txt = t.extractfile(m).read().decode()
                name = txt.split("%NAME%\n")[1].split("\n")[0]
                out[name] = txt.split("%FILENAME%\n")[1].split("\n")[0]
    return out


def main(lock, dbdir, cache, reuse=None):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    entries = [l.split() for l in Path(lock).read_text().splitlines() if l and not l.startswith("#")]
    dbs, fetched = {}, 0
    for repo, name, version, sha in entries:
        if repo not in dbs:
            dbs[repo] = filenames(Path(dbdir) / f"{repo}.db")
        fname = dbs[repo][name]
        url = BASE.get(repo, ALARM.format(repo=repo)) + fname
        path = cache / fname
        for target, src in ((path, url), (Path(str(path) + ".sig"), url + ".sig")):
            if not target.exists() and reuse and (Path(reuse) / target.name).exists():
                (Path(reuse) / target.name).link_to(target) if hasattr(Path, "link_to") else \
                    target.hardlink_to(Path(reuse) / target.name)
            if not target.exists():
                subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(target) + ".part", src], check=True)
                Path(str(target) + ".part").rename(target)
                fetched += 1
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            path.unlink()
            sys.exit(f"fetch-locked: REFUSED {fname}: SHA-256 differs from the lock")
    print(f"PASS fetched {fetched} files; {len(entries)} packages match the lock's SHA-256")


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    main(*sys.argv[1:])
