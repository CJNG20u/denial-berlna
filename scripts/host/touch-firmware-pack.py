#!/usr/bin/env python3
"""Package the NT36675 touch firmware for an integrated diagnostic kernel.

HOST ONLY, FAIL CLOSED. Nothing here talks to a device, writes a partition or
loads firmware anywhere: it writes one small newc cpio archive (a fragment to
append to a private initramfs) holding

    lib/firmware/novatek/novatek_ts-NT36675-21061805-603a-berlna.bin

after checking the input byte for byte against the pinned SHA-256, the same
digest the driver checks again before any download.

  pack SRC OUT [--fixture SHA256]
        SRC must be a regular file (no symlink) of at most 1 MiB whose SHA-256
        is the pinned digest. OUT must not exist and must lie outside this
        repository. --fixture packs a SYNTHETIC test image instead: its digest
        must be the one given and must not be the pinned one, so fixture mode
        can never carry the production image, and the manifest says so.
  verify OUT [--fixture SHA256]
        re-reads an archive and checks layout, modes and the firmware digest.

The archive and its manifest (OUT.manifest) are private build artifacts:
never commit them. This tool never prints firmware bytes.
"""
import hashlib
import os
import stat
import subprocess
import sys

PINNED = "d7ff2fcb35eda51ea82f1757046593455bc38fd733a33acc6a2f98752239c538"
NAME = "novatek_ts-NT36675-21061805-603a-berlna.bin"
DIRS = ("lib", "lib/firmware", "lib/firmware/novatek")
PATH = "lib/firmware/novatek/" + NAME
LIMIT = 1 << 20


def fail(msg):
    sys.exit("touch-firmware-pack: REFUSED: " + msg)


def repo_root():
    here = os.path.dirname(os.path.realpath(__file__))
    try:
        out = subprocess.run(["git", "-C", here, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        return os.path.realpath(out)
    except (OSError, subprocess.CalledProcessError):
        return os.path.realpath(os.path.join(here, "..", ".."))


def inside(path, root):
    return os.path.commonpath([os.path.realpath(path), root]) == root


def expected(fixture):
    if fixture is None:
        return PINNED
    f = fixture.lower()
    if len(f) != 64 or any(c not in "0123456789abcdef" for c in f):
        fail("--fixture needs a SHA-256 in hex")
    if f == PINNED:
        fail("fixture mode cannot package the pinned production image")
    return f


def read_firmware(src, want):
    try:
        st = os.lstat(src)
    except OSError as e:
        fail(f"cannot stat the input: {e.strerror}")
    if not stat.S_ISREG(st.st_mode):
        fail("the input is not a regular file (symlinks are refused)")
    if not 0 < st.st_size <= LIMIT:
        fail(f"the input size {st.st_size} is outside 1..{LIMIT}")
    fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        data = f.read(LIMIT + 1)
    if len(data) != st.st_size:
        fail("the input changed while it was read")
    digest = hashlib.sha256(data).hexdigest()
    if digest != want:
        fail(f"SHA-256 {digest} is not the expected {want}")
    return data


def entry(name, mode, data=b"", ino=1):
    name_b = name.encode() + b"\0"
    head = b"070701" + b"".join(b"%08X" % v for v in (
        ino, mode, 0, 0, 1 if not stat.S_ISDIR(mode) else 2, 0, len(data),
        0, 0, 0, 0, len(name_b), 0))
    pad = lambda n: b"\0" * (-n % 4)  # noqa: E731
    return head + name_b + pad(110 + len(name_b)) + data + pad(len(data))


def archive(data):
    out = b""
    for i, d in enumerate(DIRS, 1):
        out += entry(d, stat.S_IFDIR | 0o755, ino=i)
    out += entry(PATH, stat.S_IFREG | 0o444, data, ino=len(DIRS) + 1)
    out += entry("TRAILER!!!", 0, ino=0)
    return out + b"\0" * (-len(out) % 512)


def parse(blob):
    """Entries of a newc archive as (name, mode, data); strict."""
    pos, items = 0, []
    while True:
        if blob[pos:pos + 6] != b"070701":
            fail("not a newc archive")
        f = [int(blob[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        mode, size, nlen = f[1], f[6], f[11]
        name_end = pos + 110 + nlen
        name = blob[pos + 110:name_end - 1].decode()
        start = name_end + (-name_end % 4)
        data = blob[start:start + size]
        if len(data) != size:
            fail("truncated archive")
        pos = start + size + (-(start + size) % 4)
        if name == "TRAILER!!!":
            if any(blob[pos:]):
                fail("data after the trailer")
            return items
        items.append((name, mode, data, f[2], f[3], f[5]))


def check_archive(blob, want):
    items = parse(blob)
    names = [i[0] for i in items]
    if names != list(DIRS) + [PATH]:
        fail(f"unexpected entries {names}")
    for name, mode, data, uid, gid, mtime in items:
        if uid or gid or mtime:
            fail(f"{name}: owner or time not zero")
        if name == PATH:
            if mode != stat.S_IFREG | 0o444:
                fail("firmware mode is not 0444")
            if hashlib.sha256(data).hexdigest() != want:
                fail("firmware digest in the archive is wrong")
        elif mode != stat.S_IFDIR | 0o755:
            fail(f"{name}: directory mode is not 0755")


def pack(src, out, fixture):
    want = expected(fixture)
    root = repo_root()
    if inside(src, root):
        fail("the firmware must not be read from inside the repository")
    if inside(out, root) or inside(out + ".manifest", root):
        fail("the archive must be written outside the repository")
    if os.path.lexists(out) or os.path.lexists(out + ".manifest"):
        fail("the output exists: never overwritten")
    if not os.path.isdir(os.path.dirname(os.path.abspath(out))):
        fail("the output directory does not exist")
    data = read_firmware(src, want)
    blob = archive(data)
    check_archive(blob, want)
    tmp = out + ".partial"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(blob)
    os.rename(tmp, out)
    kind = "SYNTHETIC TEST FIXTURE" if fixture else "pinned production image"
    manifest = (f"kind: {kind}\nfirmware: /{PATH}\nfirmware-sha256: {want}\n"
                f"firmware-size: {len(data)}\narchive-sha256: "
                f"{hashlib.sha256(blob).hexdigest()}\n")
    fd = os.open(out + ".manifest", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(manifest)
    print(f"packed {kind}: {len(data)} bytes, archive {len(blob)} bytes")


def verify(out, fixture):
    want = expected(fixture)
    with open(out, "rb") as f:
        blob = f.read(LIMIT * 2)
    check_archive(blob, want)
    print("verified: layout, modes and firmware digest")


def main(argv):
    fixture = None
    if "--fixture" in argv:
        i = argv.index("--fixture")
        if i + 1 >= len(argv):
            fail("--fixture needs a SHA-256")
        fixture = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if len(argv) == 3 and argv[0] == "pack":
        pack(argv[1], argv[2], fixture)
    elif len(argv) == 2 and argv[0] == "verify":
        verify(argv[1], fixture)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
