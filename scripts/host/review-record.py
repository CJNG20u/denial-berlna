#!/usr/bin/env python3
"""Verify a P8-1 packaging review record. HOST ONLY; reads files, writes none.

P8-1 review follow-up: the old gate grepped the record for each digest as a
substring anywhere and could not tell who wrote it. This checks:

  * one byte string: RECORD is read once; the parser and OpenSSH see the
    same immutable bytes (the file is never reopened for verification);
  * structure: exactly one "independent-review:" decision line in the whole
    record and its value is exactly "approved" (a record that also rejects,
    or decides anything else, is refused); one "reviewer:"
    and one "signer:" line; one "sha256 KEY HEX" line per expected KEY with
    exactly the expected value (inputs, cmdline AND the derived payload.dtb,
    kernel.gz and payload.itb); no unexpected or repeated sha256 key;
  * authorship: RECORD.sig is an OpenSSH signature (ssh-keygen -Y sign,
    namespace NAMESPACE) by the "signer:" identity listed in an
    allowed-signers file that lives outside the repository, is a regular
    file owned by the caller and is writable by nobody else.

Limits (stated, not solved): the signature binds the record to a key the
owner registered. It does not prove a human typed it if the private key is
reachable from the same shell an agent uses; keep that key off this host or
passphrase-protected. Packaging is never approval to boot (AGENTS.md section 1).

  review-record.py RECORD --allowed-signers FILE --repo DIR KEY=SHA256...
Exit 0 and "PASS review record ..." or exit 1 with the reason.
"""
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

NAMESPACE = "denial-berlna-p8-1-review"
HEX = re.compile(r"[0-9a-f]{64}")


def fail(why):
    sys.exit(f"FAIL review record: {why}")


def parse(text, expect):
    # Any line that mentions the decision key counts, whatever its spacing or
    # case, so a second conflicting decision can never hide beside "approved".
    decisions = [l for l in text.splitlines()
                 if l.strip().lower().startswith("independent-review")]
    if len(decisions) != 1:
        fail("needs exactly one decision line 'independent-review: approved' "
             f"(found {len(decisions)} decision lines; conflicting or repeated decisions are refused)")
    if decisions[0] != "independent-review: approved":
        fail("needs exactly one line 'independent-review: approved'; "
             f"the decision line is {decisions[0]!r}")
    fields = {}
    for name in ("reviewer", "signer"):
        lines = [l for l in text.splitlines() if l.startswith(name + ":")]
        if len(lines) != 1:
            fail(f"needs exactly one '{name}:' line")
        value = lines[0].split(":", 1)[1].strip()
        if len(value) < 3 or not re.fullmatch(r"[\w.@+ -]+", value):
            fail(f"'{name}:' value is missing or malformed")
        fields[name] = value
    seen = {}
    for line in text.splitlines():
        if not line.startswith("sha256"):
            continue
        parts = line.split()
        if len(parts) != 3 or parts[0] != "sha256" or not HEX.fullmatch(parts[2]):
            fail(f"malformed digest line: {line!r}")
        key, value = parts[1], parts[2]
        if key in seen:
            fail(f"digest for {key} appears more than once")
        if key not in expect:
            fail(f"digest for an unexpected key {key}")
        seen[key] = value
    for key, value in expect.items():
        if key not in seen:
            fail(f"no digest line for {key}")
        if seen[key] != value:
            fail(f"{key} is {seen[key]}, expected {value}")
    return fields


def check_allowed_signers(path, repo):
    p = Path(path)
    try:
        st = p.lstat()
    except OSError as e:
        fail(f"allowed-signers file: {e}")
    if not stat.S_ISREG(st.st_mode):
        fail("allowed-signers is not a regular file")
    real = p.resolve()
    if real == repo or repo in real.parents:
        fail("allowed-signers must live outside the repository")
    if st.st_uid != os.getuid() or st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        fail("allowed-signers must be owned by you and writable by nobody else")


def verify_signature(record, data, allowed, signer):
    """Verify DATA, the exact bytes already parsed, never a re-read of RECORD."""
    sig = Path(str(record) + ".sig")
    if not sig.is_file():
        fail(f"no signature {sig.name} next to the record")
    p = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(allowed), "-I", signer,
                        "-n", NAMESPACE, "-s", str(sig)], input=data,
                       capture_output=True)
    if p.returncode != 0:
        msg = (p.stderr or p.stdout).decode(errors="replace").strip().splitlines()[-1:]
        fail(f"signature does not verify for signer {signer!r}: {msg}")


def main(argv):
    args = list(argv)
    try:
        record = Path(args.pop(0))
        allowed = args.pop(args.index("--allowed-signers") + 1)
        args.remove("--allowed-signers")
        repo = Path(args.pop(args.index("--repo") + 1)).resolve()
        args.remove("--repo")
    except (IndexError, ValueError):
        fail("usage: RECORD --allowed-signers FILE --repo DIR KEY=SHA256...")
    expect = {}
    for a in args:
        key, _, value = a.partition("=")
        if not key or not HEX.fullmatch(value) or key in expect:
            fail(f"bad expectation {a!r}")
        expect[key] = value
    if not expect:
        fail("no expected digests")
    real = record.resolve()
    if real == repo or repo in real.parents:
        fail("the record must live outside the repository")
    try:
        with open(record, "rb") as f:
            data = bytes(f.read())  # read once; parse and verify these bytes only
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        fail(f"cannot read record: {e}")
    fields = parse(text, expect)
    check_allowed_signers(allowed, repo)
    verify_signature(record, data, allowed, fields["signer"])
    print(f"PASS review record: {len(expect)} digests exact, signed by {fields['signer']!r}"
          f" (reviewer {fields['reviewer']!r}, namespace {NAMESPACE})")


if __name__ == "__main__":
    main(sys.argv[1:])
