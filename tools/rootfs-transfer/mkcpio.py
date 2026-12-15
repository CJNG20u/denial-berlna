#!/usr/bin/env python3
"""mkcpio.py DIR OUT.gz: a newc initramfs of DIR, owned by root, with
/dev/console (c 5 1) added. For the emulation test only: an unprivileged
host cannot mknod, and the kernel needs the node for init's console."""
import gzip
import os
import stat
import sys

def entry(out, name, mode, data=b"", rdev=(0, 0), ino=[0]):
    ino[0] += 1
    name_b = name.encode() + b"\0"
    hdr = "070701" + "".join("%08X" % v for v in (
        ino[0], mode, 0, 0, 1, 0, len(data), 0, 0, rdev[0], rdev[1], len(name_b), 0))
    out.write(hdr.encode() + name_b)
    out.write(b"\0" * ((4 - (110 + len(name_b)) % 4) % 4))
    out.write(data)
    out.write(b"\0" * ((4 - len(data) % 4) % 4))

root, dst = sys.argv[1:]
with gzip.GzipFile(dst, "wb", mtime=0) as out:
    for d, dirs, files in sorted(os.walk(root)):
        dirs.sort()
        rel = os.path.relpath(d, root)
        for n in sorted(dirs + files):
            p = os.path.join(d, n)
            name = os.path.normpath(os.path.join(rel, n))
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                entry(out, name, st.st_mode, os.readlink(p).encode())
            elif stat.S_ISREG(st.st_mode):
                entry(out, name, st.st_mode, open(p, "rb").read())
            elif stat.S_ISDIR(st.st_mode):
                entry(out, name, st.st_mode)
    entry(out, "dev/console", stat.S_IFCHR | 0o600, rdev=(5, 1))
    entry(out, "TRAILER!!!", 0)
