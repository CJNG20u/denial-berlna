#!/usr/bin/env python3
"""Timestamped host-side logger for the berlna USB ACM diagnostic console.

The first-boot image exposes exactly one interface: a USB CDC ACM serial port.
This tool reads it, prefixes every line with a timestamp, and writes the result
to a private log file outside the repository. It opens the port read-only by
default. FIFO and stdin modes transmit commands to the selected console.

The gadget re-enumerates when U-Boot hands over to Linux, and the kernel may
create a different ttyACM number. Use --reconnect to keep following whichever
ttyACM appears. U-Boot's gadget and Linux's gadget also have different USB IDs;
--list shows the candidates and their USB identity.

Usage:
    scripts/host/acm-log.py --log /path/outside/repo/acm.log
    scripts/host/acm-log.py --list
    scripts/host/acm-log.py --device /dev/ttyACM0 --log ... --idle-timeout 600
    scripts/host/acm-log.py --log ... --reconnect --cmd-fifo /private/acm.cmd &
    printf '%s\n' 'cat /run/markers' > /private/acm.cmd

--cmd-fifo lets a background capture take commands without a terminal: each
line written to the FIFO is sent to the port and logged as a >>> line.

No root is needed if the user is in the dialout group. ModemManager must not be
probing the port; the procedure requires it to be stopped first.
"""

from __future__ import annotations

import argparse
import glob
import os
import select
import sys
import termios
import time
from datetime import datetime, timezone
from pathlib import Path

ACM_GLOB = "/dev/ttyACM*"


def candidates() -> list[str]:
    return sorted(glob.glob(ACM_GLOB))


def usb_identity(device: str) -> str:
    """Read the USB IDs for a ttyACM device from sysfs (read-only)."""
    link = Path("/sys/class/tty") / Path(device).name / "device"
    try:
        path = link.resolve()
    except OSError:
        return "unknown"
    for _ in range(8):
        vid, pid = path / "idVendor", path / "idProduct"
        if vid.is_file() and pid.is_file():
            return f"{vid.read_text().strip()}:{pid.read_text().strip()}"
        path = path.parent
    return "unknown"


def open_port(device: str, writable: bool = False) -> int:
    flags = os.O_RDWR if writable else os.O_RDONLY
    fd = os.open(device, flags | os.O_NOCTTY | os.O_NONBLOCK)
    attrs = termios.tcgetattr(fd)
    attrs[0] = 0  # iflag: raw
    attrs[1] = 0  # oflag
    attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
    attrs[3] = 0  # lflag
    attrs[4] = attrs[5] = termios.B115200
    attrs[6][termios.VMIN] = 0
    attrs[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    return fd


def write_all(fd: int, data: bytes, timeout: float = 5.0) -> None:
    """Write all of data to a non-blocking port, waiting while it is full.

    The ACM port is opened O_NONBLOCK, so a full gadget buffer raises EAGAIN.
    Boot #12 lost its interactive input to exactly that; wait for POLLOUT.
    """
    deadline = time.monotonic() + timeout
    view = memoryview(data)
    while view:
        try:
            written = os.write(fd, view)
            view = view[written:]
            continue
        except BlockingIOError:
            pass
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"port stayed full for {timeout:.0f}s")
        select.select([], [fd], [], min(remaining, 0.2))


def open_fifo(path: Path) -> int:
    if not path.exists():
        os.mkfifo(path, 0o600)
    # O_RDWR keeps a writer open, so the FIFO never reports EOF between commands.
    return os.open(path, os.O_RDWR | os.O_NONBLOCK)


def stamp() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def run(device: str | None, log: Path, idle_timeout: float, reconnect: bool,
        forward_stdin: bool = False, cmd_fifo: Path | None = None, phase9: bool = False) -> int:
    log.parent.mkdir(parents=True, exist_ok=True)
    buffer = b""
    input_buffer = b""
    fifo_buffer = b""
    fifo_fd = open_fifo(cmd_fifo) if cmd_fifo is not None else None
    writable = forward_stdin or fifo_fd is not None
    last = time.monotonic()
    stdin_fd = sys.stdin.fileno() if forward_stdin else None
    saved_term = None
    if stdin_fd is not None and sys.stdin.isatty():
        saved_term = termios.tcgetattr(stdin_fd)
        raw = termios.tcgetattr(stdin_fd)
        raw[0] = 0
        raw[1] = 0
        raw[2] = termios.CS8
        raw[3] = 0
        raw[6][termios.VMIN] = 1
        raw[6][termios.VTIME] = 0
        termios.tcsetattr(stdin_fd, termios.TCSANOW, raw)
    with log.open("a", buffering=1) as out:
        if phase9:
            out.write("# phase9 single Linux session\n")
        out.write(f"# acm-log start {stamp()} device={device or 'auto'}\n")
        fd = None
        try:
            while True:
                if fd is None:
                    target = device
                    if target is None:
                        found = candidates()
                        if not found:
                            if time.monotonic() - last > idle_timeout:
                                out.write(f"# no ttyACM within {idle_timeout:.0f}s\n")
                                return 1
                            time.sleep(0.25)
                            continue
                        if phase9 and len(found) != 1:
                            out.write("# ambiguous ACM devices\n")
                            return 1
                        target = found[-1]
                    try:
                        fd = open_port(target, writable=writable)
                    except OSError as error:
                        if not reconnect:
                            out.write(f"# cannot open {target}: {error}\n")
                            return 1
                        time.sleep(0.5)
                        continue
                    identity = usb_identity(target)
                    out.write(f"# opened {target} usb={identity} {stamp()}\n")
                    if phase9 and identity not in ("18d1:4ee0", "1d6b:0104"):
                        return 1
                    last = time.monotonic()

                watch = [fd] + ([stdin_fd] if stdin_fd is not None else [])
                if fifo_fd is not None and (not phase9 or identity == "1d6b:0104"):
                    watch.append(fifo_fd)
                ready, _, _ = select.select(watch, [], [], 0.5)
                if fifo_fd is not None and fifo_fd in ready:
                    try:
                        fifo_buffer += os.read(fifo_fd, 4096)
                    except BlockingIOError:
                        pass
                    while b"\n" in fifo_buffer:
                        line, fifo_buffer = fifo_buffer.split(b"\n", 1)
                        text = line.decode("utf-8", "replace").rstrip()
                        try:
                            write_all(fd, line.rstrip(b"\r") + b"\n")
                        except (OSError, TimeoutError) as error:
                            out.write(f"[{stamp()}] # cmd NOT sent ({error}): {text}\n")
                            continue
                        out.write(f"[{stamp()}] >>> {text}\n")
                        last = time.monotonic()
                if stdin_fd is not None and stdin_fd in ready:
                    typed = os.read(stdin_fd, 256)
                    if b"\x1d" in typed:  # Ctrl-] leaves the logger
                        out.write(f"# quit on Ctrl-] {stamp()}\n")
                        return 0
                    if typed:
                        try:
                            write_all(fd, typed)
                        except (OSError, TimeoutError) as error:
                            # Keep stdin attached: one failed write must not
                            # end interactive control of the session.
                            out.write(f"# write error: {error}\n")
                            continue
                        last = time.monotonic()
                        input_buffer += typed
                        while b"\n" in input_buffer:
                            line, input_buffer = input_buffer.split(b"\n", 1)
                            out.write(f"[{stamp()}] >>> "
                                      f"{line.decode('utf-8', 'replace').rstrip()}\n")
                    else:
                        stdin_fd = None  # EOF on stdin: stop watching it
                if fd not in ready:
                    if time.monotonic() - last > idle_timeout:
                        out.write(f"# idle timeout after {idle_timeout:.0f}s\n")
                        return 0
                    continue
                try:
                    chunk = os.read(fd, 4096)
                except BlockingIOError:
                    continue
                except OSError as error:
                    out.write(f"# read error: {error}\n")
                    chunk = b""
                if not chunk:
                    os.close(fd)
                    fd = None
                    if phase9:
                        # Never join fragments across the bootloader/Linux boundary.
                        if buffer and identity == "1d6b:0104":
                            out.write(f"[{stamp()}] # incomplete ACM record\n")
                        buffer = b""
                    out.write(f"# device disappeared {stamp()}\n")
                    if not reconnect or (phase9 and identity == "1d6b:0104"):
                        return 0
                    last = time.monotonic()
                    continue
                last = time.monotonic()
                buffer += chunk
                eol = "\r\n" if saved_term is not None else "\n"
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    text = line.decode("utf-8", "replace").rstrip()
                    out.write(f"[{stamp()}] {text}\n")
                    sys.stdout.write(text + eol)
        finally:
            if saved_term is not None:
                termios.tcsetattr(stdin_fd, termios.TCSANOW, saved_term)
            if fd is not None:
                os.close(fd)
            if fifo_fd is not None:
                os.close(fifo_fd)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--device")
    parser.add_argument("--log", type=Path, required=False)
    parser.add_argument("--idle-timeout", type=float, default=900.0)
    parser.add_argument("--phase9", action="store_true",
                        help="one Linux session, reject ambiguous ports and flag truncated records")
    parser.add_argument("--reconnect", action="store_true")
    parser.add_argument("--forward-stdin", action="store_true",
                        help="forward typed input to the port (logged as >>> lines)")
    parser.add_argument("--cmd-fifo", type=Path,
                        help="FIFO whose lines are sent to the port (logged as >>> lines)")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)

    if args.list:
        found = candidates()
        if not found:
            print("no /dev/ttyACM* present")
            return 1
        for device in found:
            print(f"{device} usb={usb_identity(device)}")
        return 0

    if args.log is None:
        print("--log is required (keep it outside the repository)", file=sys.stderr)
        return 2
    for private in [args.log] + ([args.cmd_fifo] if args.cmd_fifo else []):
        if Path(private).resolve().is_relative_to(Path.cwd().resolve()):
            print("refusing to write the log inside the working tree", file=sys.stderr)
            return 2
    if args.phase9 and (args.forward_stdin or not args.cmd_fifo or not args.reconnect
                        or args.device or args.log.exists() or args.cmd_fifo.exists()):
        parser.error("phase9 requires fresh log and FIFO, auto discovery, reconnect and no stdin")
    return run(args.device, args.log, args.idle_timeout, args.reconnect,
               args.forward_stdin, args.cmd_fifo, args.phase9)


if __name__ == "__main__":
    sys.exit(main())
