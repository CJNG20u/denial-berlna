#!/usr/bin/env python3
"""Host-only tests for Phase 9 review pins and Git provenance."""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
tool = repo_root / "scripts/host/phase9-review-pins.py"


def digest(data):
    return hashlib.sha256(data).hexdigest()


with tempfile.TemporaryDirectory(prefix="p9-review-pins.") as tmp:
    root = Path(tmp)
    repo = root / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True,
            check=True,
        ).stdout.strip()

    git("init", "-q")
    git("config", "user.name", "Phase 9 pin test")
    git("config", "user.email", "phase9-pin-test@example.invalid")
    (repo / "packager.py").write_text("reviewed packaging code\n")
    pin = repo / "kernel/phase9/discovery-r5-gate.pins"
    pin.parent.mkdir(parents=True)
    pin.write_text("source pending\nrecord pending\nreview pending\n")
    report = repo / "reports/phase-9-r5-independent-review.md"
    report.parent.mkdir(parents=True)
    git("add", "packager.py", str(pin.relative_to(repo)))
    git("commit", "-qm", "reviewed source fixture")
    source = git("rev-parse", "HEAD")

    record = root / "REVIEW-RECORD"
    record.write_bytes(b"signed owner record fixture\n")
    report.write_bytes(b"Kimi K3.1 Pro independent review fixture\n")
    pin.write_text(
        f"source {source}\nrecord {digest(record.read_bytes())}\n"
        f"review {digest(report.read_bytes())}\n"
    )
    git("add", str(pin.relative_to(repo)), str(report.relative_to(repo)))
    git("commit", "-qm", "pin review fixtures")

    def run():
        return subprocess.run(
            [
                sys.executable, "-I", str(tool), str(pin), str(record), str(report),
                "--repo", str(repo),
                "--pin-path", "kernel/phase9/discovery-r5-gate.pins",
                "--report-path", "reports/phase-9-r5-independent-review.md",
                "--source-path", "packager.py",
            ],
            capture_output=True, text=True,
        )

    result = run()
    assert result.returncode == 0 and source in result.stdout, result
    print("PASS committed source, review and owner record pins")

    record.write_bytes(b"changed record\n")
    result = run()
    assert result.returncode != 0 and "record digest mismatch" in result.stderr, result
    print("PASS changed owner record refused")

    record.write_bytes(b"signed owner record fixture\n")
    report.write_bytes(b"changed review\n")
    result = run()
    assert result.returncode != 0 and "review digest mismatch" in result.stderr, result
    print("PASS changed independent report refused")

    git("checkout", "--", "reports/phase-9-r5-independent-review.md")
    (repo / "packager.py").write_text("unreviewed packaging change\n")
    git("add", "packager.py")
    git("commit", "-qm", "unreviewed source change")
    result = run()
    assert result.returncode != 0 and "differs from the independently reviewed" in result.stderr, result
    print("PASS later packaging-code change refused")

    (repo / "packager.py").write_text("dirty uncommitted change\n")
    result = run()
    assert result.returncode != 0 and "tracked worktree must be clean" in result.stderr, result
    print("PASS dirty tracked worktree refused")

    (repo / "packager.py").write_text("reviewed packaging code\n")
    git("checkout", "--", "packager.py")
    pin.write_text("source pending\nrecord pending\nreview pending\n")
    result = run()
    assert result.returncode != 0 and "source pin" in result.stderr, result
    print("PASS pending source pin refused")

    pin.write_text(
        f"source {source} \nrecord {digest(record.read_bytes())}\n"
        f"review {digest(report.read_bytes())}\n"
    )
    git("add", str(pin.relative_to(repo)))
    result = run()
    assert result.returncode != 0 and "tracked worktree must be clean" in result.stderr, result
    print("PASS uncommitted review pins refused")

    pending = root / "publish-pending"
    existing = root / "package"
    pending.mkdir()
    existing.mkdir()
    result = subprocess.run(
        ["mv", "-Tn", "--", str(pending), str(existing)],
        capture_output=True, text=True,
    )
    assert result.returncode == 0 and pending.is_dir() and existing.is_dir(), result
    print("PASS concurrent package destination is not replaced")

    pending.rename(root / "publish-ready")
    result = subprocess.run(
        ["mv", "-Tn", "--", str(root / "publish-ready"), str(root / "package-new")],
        capture_output=True, text=True,
    )
    assert result.returncode == 0 and not (root / "publish-ready").exists()
    assert (root / "package-new").is_dir(), result
    print("PASS absent package destination is published atomically")
