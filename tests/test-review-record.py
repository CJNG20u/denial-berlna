#!/usr/bin/env python3
"""Tests of scripts/host/review-record.py (P8-1 packaging digest gate).

Usage: test-review-record.py REPO. Uses a throwaway ed25519 key in a private
temporary directory; nothing is packaged, nothing touches a device.
"""
import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
tool = repo / "scripts/host/review-record.py"
H = lambda c: c * 64
expect = {"image": H("1"), "dtb": H("2"), "initrd": H("3"), "uboot": H("4"), "ubootcf": H("5"),
          "control": H("6"), "ablfdt": H("7"), "cmdline": H("8"), "payload.dtb": H("9"),
          "kernel.gz": H("a"), "payload.itb": H("b")}
base = ["independent-review: approved", "reviewer: Codex CLI", "signer: owner@berlna-test",
        "scope: P8-1 package"] + [f"sha256 {k} {v}" for k, v in expect.items()]
w = Path(tempfile.mkdtemp(prefix="rr."))
try:
    key = w / "key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(key)], check=True)
    other = w / "other"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "x", "-f", str(other)], check=True)
    allowed = w / "allowed_signers"
    allowed.write_text(f"owner@berlna-test {(w / 'key.pub').read_text().split(' ', 2)[0]} "
                       f"{(w / 'key.pub').read_text().split(' ', 2)[1]}\n")
    allowed.chmod(0o600)

    def record(lines, signkey=key, sign=True, name="rec"):
        r = w / name
        r.write_text("\n".join(lines) + "\n")
        sig = Path(str(r) + ".sig")
        sig.unlink(missing_ok=True)
        if sign:
            subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", str(signkey), "-n",
                            "denial-berlna-p8-1-review", str(r)], check=True, capture_output=True)
        return r

    def run(r, allowed_path=allowed, exp=expect):
        p = subprocess.run([sys.executable, "-I", str(tool), str(r), "--allowed-signers", str(allowed_path),
                            "--repo", str(repo), *[f"{k}={v}" for k, v in exp.items()]],
                           capture_output=True, text=True)
        return p.returncode, (p.stdout + p.stderr).strip()

    rc, out = run(record(base))
    assert rc == 0 and out.startswith("PASS review record: 11 digests exact"), out
    print("PASS signed record naming all 11 digests (inputs, cmdline, derived) is accepted")

    def refused(name, r, needle, **kw):
        rc, out = run(r, **kw)
        assert rc != 0 and needle in out, (name, rc, out)
        print(f"PASS refused: {name}")

    good = record(base, name="good")
    tampered = w / "tampered"
    shutil.copy(good, tampered)
    shutil.copy(str(good) + ".sig", str(tampered) + ".sig")
    tampered.write_text(tampered.read_text().replace("Codex CLI", "Codex CLJ"))
    refused("record changed after signing", tampered, "signature does not verify")
    refused("unsigned record", record(base, sign=False), "no signature")
    refused("signed by an unlisted key", record(base, signkey=other), "signature does not verify")
    refused("signer identity not in allowed-signers",
            record([l if not l.startswith("signer:") else "signer: someone-else" for l in base]),
            "signature does not verify")
    no_derived = [l for l in base if not l.startswith("sha256 payload.itb")]
    refused("derived FIT digest missing", record(no_derived), "no digest line for payload.itb")
    wrong = [l.replace(H("a"), H("c")) for l in base]
    refused("derived kernel.gz digest differs", record(wrong), "kernel.gz is")
    # The old gate accepted any line containing the digest; this must not.
    loose = [l for l in base if not l.startswith("sha256 image")] + [f"# note {H('1')}"]
    refused("digest only mentioned in free text", record(loose), "no digest line for image")
    swapped = [l.replace("sha256 image", "sha256 imagex") for l in base]
    refused("digest under an unexpected key", record(swapped), "unexpected key imagex")
    refused("repeated key", record(base + [f"sha256 image {H('1')}"]), "more than once")
    refused("not approved", record([l for l in base if not l.startswith("independent-review")]),
            "independent-review: approved")
    refused("two reviewer lines", record(base + ["reviewer: Someone"]), "exactly one 'reviewer:'")
    # Re-review H1 (a): one signed record that both approves and rejects.
    refused("conflicting decisions in one signed record",
            record(base + ["independent-review: rejected"]), "conflicting or repeated decisions")
    refused("conflicting decision with altered spacing",
            record(base + ["Independent-Review :rejected"]), "conflicting or repeated decisions")
    refused("single decision that is not approval",
            record([l.replace("approved", "approved-pending") if l.startswith("independent-review")
                    else l for l in base]), "the decision line is")

    # Re-review H1 (b): the parser and OpenSSH must see the same bytes. Load
    # the unmodified gate in-process and make the file change between reads.
    rejection = [l.replace("approved", "rejected") if l.startswith("independent-review") else l
                 for l in base]
    signed_rej = record(rejection, name="rej")          # rej + rej.sig signed by the valid key
    approved_text = "\n".join(base) + "\n"
    spec = importlib.util.spec_from_file_location("review_record", tool)

    def in_process(target, patch):
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        err = io.StringIO()
        with patch(mod), contextlib.redirect_stdout(err), contextlib.redirect_stderr(err):
            try:
                mod.main([str(target), "--allowed-signers", str(allowed), "--repo", str(repo),
                          *[f"{k}={v}" for k, v in expect.items()]])
                return 0, err.getvalue()
            except SystemExit as e:
                return (e.code if isinstance(e.code, int) else 1), f"{err.getvalue()}{e.code}"

    # Codex's model: a text read returns the approved fixture while the file
    # holds a rejection signed by the valid key. The gate must not trust it.
    @contextlib.contextmanager
    def mock_read_text(mod):
        orig = Path.read_text
        Path.read_text = lambda self, *a, **k: approved_text if self == signed_rej else orig(self, *a, **k)
        try:
            yield
        finally:
            Path.read_text = orig
    rc, out = in_process(signed_rej, mock_read_text)
    assert rc != 0 and "PASS" not in out, ("read_text mock", rc, out)
    print("PASS refused: parsed text differs from the signed file (read_text mock)")

    # The file is approved when parsed, then replaced by the signed rejection
    # before OpenSSH runs. The bytes already parsed must fail that signature.
    swap = w / "swap"
    swap.write_text(approved_text)
    shutil.copy(str(signed_rej) + ".sig", str(swap) + ".sig")

    @contextlib.contextmanager
    def swap_before_verify(mod):
        real_run = mod.subprocess.run
        def run_after_swap(cmd, *a, **k):
            if cmd[:3] == ["ssh-keygen", "-Y", "verify"]:
                shutil.copy(signed_rej, swap)
            return real_run(cmd, *a, **k)
        mod.subprocess.run = run_after_swap
        try:
            yield
        finally:
            mod.subprocess.run = real_run
    rc, out = in_process(swap, swap_before_verify)
    assert rc != 0 and "signature does not verify" in out, ("swap between reads", rc, out)
    print("PASS refused: record replaced between parse and signature check")

    allowed.chmod(0o622)
    refused("allowed-signers writable by others", good, "writable by nobody else")
    allowed.chmod(0o600)
    inside = repo / ".rr-allowed-signers-test"
    try:
        shutil.copy(allowed, inside)
        inside.chmod(0o600)
        refused("allowed-signers inside the repository", good, "outside the repository", allowed_path=inside)
    finally:
        inside.unlink(missing_ok=True)
    print("PASS review-record gate: exact digests, signature and signer file checks")
finally:
    shutil.rmtree(w)
