#!/usr/bin/env python3
"""Tests for scripts/host/acm-log.py using a pseudo-terminal."""

import os
import pty
import select
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/host/acm-log.py"
STAMP = re.compile(r"^\[\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z\] ")


class AcmLogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_logs_lines_with_timestamps(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        device = os.ttyname(slave)
        log = self.root / "acm.log"
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", str(SCRIPT), "--device", device,
             "--log", str(log), "--idle-timeout", "1.5"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        time.sleep(0.5)
        os.write(master, b"BERLNA-DIAG: KERNEL-OK\nsecond line\n")
        process.wait(timeout=10)
        self.assertEqual(process.returncode, 0)
        text = log.read_text()
        lines = [line for line in text.splitlines()
                 if line.startswith("[")]
        self.assertEqual(len(lines), 2, text)
        self.assertTrue(STAMP.match(lines[0]), lines[0])
        self.assertIn("BERLNA-DIAG: KERNEL-OK", lines[0])
        self.assertIn("second line", lines[1])

    def test_refuses_to_write_inside_the_working_tree(self):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), "--log", "acm.log"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("inside the working tree", result.stderr)

    def test_forward_stdin_writes_and_logs_input(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        device = os.ttyname(slave)
        log = self.root / "acm.log"
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", str(SCRIPT), "--device", device,
             "--log", str(log), "--idle-timeout", "2", "--forward-stdin"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE)
        time.sleep(0.4)
        process.stdin.write(b"cat /run/markers\n")
        process.stdin.flush()
        time.sleep(0.3)
        ready, _, _ = select.select([master], [], [], 5)
        self.assertTrue(ready, "logger did not forward the typed line")
        self.assertEqual(os.read(master, 1024), b"cat /run/markers\n")
        os.write(master, b"BERLNA-DIAG: KERNEL-OK\n")
        time.sleep(0.3)
        process.stdin.close()
        process.wait(timeout=10)
        text = log.read_text()
        self.assertIn(">>> cat /run/markers", text)
        self.assertIn("BERLNA-DIAG: KERNEL-OK", text)

    def test_ctrl_bracket_stops_the_logger(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        device = os.ttyname(slave)
        log = self.root / "acm.log"
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", str(SCRIPT), "--device", device,
             "--log", str(log), "--idle-timeout", "30", "--forward-stdin"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE)
        time.sleep(0.4)
        process.stdin.write(b"\x1d")
        process.stdin.flush()
        process.wait(timeout=10)
        self.assertEqual(process.returncode, 0)
        self.assertIn("quit on Ctrl-]", log.read_text())

    def test_cmd_fifo_sends_and_logs_commands(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        device = os.ttyname(slave)
        log = self.root / "acm.log"
        fifo = self.root / "acm.cmd"
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", str(SCRIPT), "--device", device,
             "--log", str(log), "--idle-timeout", "2", "--cmd-fifo", str(fifo)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE)
        for _ in range(50):
            if fifo.exists():
                break
            time.sleep(0.05)
        for command in (b"cat /run/markers\n", b"berlna-kms-test\n"):
            with open(fifo, "wb") as writer:  # each writer closes, like `printf > fifo`
                writer.write(command)
            time.sleep(0.3)
        got = b""
        while select.select([master], [], [], 1)[0]:
            got += os.read(master, 1024)
            if got.count(b"\n") >= 2:
                break
        self.assertEqual(got, b"cat /run/markers\nberlna-kms-test\n")
        process.wait(timeout=10)
        text = log.read_text()
        self.assertIn(">>> cat /run/markers", text)
        self.assertIn(">>> berlna-kms-test", text)

    def test_write_all_waits_while_the_port_is_full(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("acm_log", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        os.set_blocking(writer, False)
        while True:  # fill the pipe until the next write would raise EAGAIN
            try:
                os.write(writer, b"x" * 4096)
            except BlockingIOError:
                break
        drained = []

        def drain():
            time.sleep(0.3)
            while select.select([reader], [], [], 0.2)[0]:
                drained.append(os.read(reader, 65536))

        import threading
        thread = threading.Thread(target=drain)
        thread.start()
        module.write_all(writer, b"reboot -f\n", timeout=5)
        thread.join()
        self.assertTrue(b"".join(drained).endswith(b"reboot -f\n"))

    def test_idle_timeout_without_a_device(self):
        log = self.root / "acm.log"
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT),
             "--device", str(self.root / "missing"),
             "--log", str(log), "--idle-timeout", "0.2"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot open", log.read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
