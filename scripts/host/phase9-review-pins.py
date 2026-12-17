#!/usr/bin/env python3
"""Verify exact source-commit, signed-record, and review-report pins."""
import hashlib
import argparse
import re
import stat
import subprocess
import sys
from pathlib import Path

HEX = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


def fail(message):
    raise SystemExit(f"FAIL Phase 9 review pins: {message}")


def regular_bytes(path):
    path = Path(path)
    try:
        info = path.lstat()
    except OSError as exc:
        fail(f"{path.name}: {exc}")
    if not stat.S_ISREG(info.st_mode):
        fail(f"{path.name}: expected a regular non-symlink file")
    try:
        return path.read_bytes()
    except OSError as exc:
        fail(f"{path.name}: {exc}")


def parse(path):
    try:
        text = regular_bytes(path).decode("ascii")
    except UnicodeDecodeError:
        fail("pin file must contain ASCII")
    lines = text.splitlines()
    if len(lines) != 3:
        fail("pin file must contain exactly three lines")
    result = {}
    for line, expected in zip(lines, ("source", "record", "review")):
        fields = line.split()
        valid = (COMMIT.fullmatch(fields[1]) if expected == "source"
                 else HEX.fullmatch(fields[1])) if len(fields) == 2 else False
        if len(fields) != 2 or fields[0] != expected or not valid:
            fail(f"{expected} pin is missing, malformed, or pending")
        result[expected] = fields[1]
    return result


def git(repo, *args):
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True,
    )
    if result.returncode:
        fail(f"git {' '.join(args)} failed")
    return result.stdout.strip()


def verify_provenance(repo, pin_path, report_path, source_commit, source_paths):
    repo = Path(repo).resolve()
    if git(repo, "status", "--porcelain", "--untracked-files=no"):
        fail("tracked worktree must be clean before packaging")
    if git(repo, "rev-parse", "--verify", f"{source_commit}^{{commit}}") != source_commit:
        fail("source pin is not an exact commit")
    git(repo, "merge-base", "--is-ancestor", source_commit, "HEAD")
    tracked = [pin_path, report_path, *source_paths]
    git(repo, "ls-files", "--error-unmatch", "--", *tracked)
    diff = subprocess.run(
        ["git", "-C", str(repo), "diff", "--quiet", source_commit, "HEAD",
         "--", *source_paths],
        capture_output=True,
    )
    if diff.returncode == 1:
        fail("packaging source differs from the independently reviewed commit")
    if diff.returncode:
        fail("could not compare reviewed source commit")


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("pin_file")
    parser.add_argument("signed_record")
    parser.add_argument("independent_review")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pin-path", required=True)
    parser.add_argument("--report-path", required=True)
    parser.add_argument("--source-path", action="append", required=True)
    args = parser.parse_args(argv)
    pins = parse(args.pin_file)
    for key, path in (("record", args.signed_record), ("review", args.independent_review)):
        actual = hashlib.sha256(regular_bytes(path)).hexdigest()
        if actual != pins[key]:
            fail(f"{key} digest mismatch")
    verify_provenance(args.repo, args.pin_path, args.report_path,
                      pins["source"], args.source_path)
    print(f"PASS Phase 9 review pins and Git provenance; source={pins['source']}")


if __name__ == "__main__":
    main(sys.argv[1:])
