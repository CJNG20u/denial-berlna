#!/usr/bin/env python3
"""EMULATION ONLY (Phase 7): boot the Denial emulation root filesystem in QEMU
and exercise the graphical session. Not berlna hardware; software rendering
(llvmpipe) on QEMU's bochs-display, sized as berlna's 1080x2460 panel.

  PHASE7_ONLY=graphics tests/check-rootfs-transfer.sh

Set PHASE7_SOAK=1 for five more client cycles and a 30 s idle sample.
Only the loopback root transfer server is forwarded to the guest. The test drives the serial console
(root autologin on ttyAMA0, emulation overlay only) and QMP, and records:
boot, failed units, denial.service, deniald's log, screenshots before and
after a Wayland client, touch input reaching the kernel and the compositor,
client exit and cleanup, a compositor crash and systemd's restart, memory.
Prints PASS/FAIL lines; exit status is the number of failures.
"""
import base64
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

PROMPT = "root@berlna"
results = []


def check(ok, what):
    results.append((bool(ok), what))
    print(("PASS " if ok else "FAIL ") + what, flush=True)


class Serial:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        for _ in range(100):
            try:
                self.s.connect(path)
                break
            except OSError:
                time.sleep(0.1)
        self.s.settimeout(1)
        self.buf = ""
        self.log = open(Path(path).with_suffix(".log"), "w")

    def read_until(self, pattern, timeout):
        end = time.time() + timeout
        while time.time() < end:
            m = re.search(pattern, self.buf)
            if m:
                out, self.buf = self.buf[:m.end()], self.buf[m.end():]
                return out
            try:
                chunk = self.s.recv(65536).decode(errors="replace")
                self.log.write(chunk)
                self.log.flush()
                self.buf += chunk
                if not chunk:
                    raise EOFError("serial disconnected")
            except socket.timeout:
                pass
        return None

    def run(self, cmd, timeout=120):
        tag = "__END%d__" % int(time.time() * 1000)
        self.s.sendall((f"echo BEGIN{tag}; " + cmd + (" " if cmd.endswith("&") else "; ") + f"echo {tag} $?\n").encode())
        out = self.read_until(re.escape(tag) + r" (\d+)\r?\n", timeout)
        if out is None:
            raise TimeoutError("guest command timed out")
        rc = int(re.search(re.escape(tag) + r" (\d+)", out).group(1))
        body = out.rsplit(tag, 1)[0].rsplit("BEGIN" + tag, 1)[-1]
        body = body.split("\n", 1)[1] if "\n" in body else ""
        return rc, body.replace("\r", "")


class QMP:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        for _ in range(100):
            try:
                self.s.connect(path)
                break
            except OSError:
                time.sleep(0.1)
        self.s.settimeout(20)
        self.f = self.s.makefile("rw")
        self.f.readline()
        self.cmd("qmp_capabilities")

    def cmd(self, name, **args):
        self.f.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        self.f.flush()
        while True:
            r = json.loads(self.f.readline())
            if "error" in r:
                raise RuntimeError(r)
            if "return" in r:
                return r


def ppm_stats(path):
    data = Path(path).read_bytes()
    parts = data.split(b"\n", 3)
    w, h = map(int, parts[1].split())
    px = parts[3][: w * h * 3]
    colours = len({px[i:i + 3] for i in range(0, len(px), 3 * 97)})
    lit = sum(1 for i in range(0, len(px), 3 * 97) if px[i] | px[i + 1] | px[i + 2]) / (len(px) / (3 * 97))
    return w, h, colours, lit


def entry_target(path):
    """Locate the focused GTK entry by its blue horizontal borders."""
    _, size, _, pixels = Path(path).read_bytes().split(b"\n", 3)
    w, h = map(int, size.split())

    def focus(x, y):
        offset = 3 * (y * w + x)
        r, g, b = pixels[offset:offset + 3]
        return b > 160 and b - g > 20 and g - r > 20

    rows = [y for y in range(h // 5, 4 * h // 5)
            if all(focus(x, y) for x in (w * 2 // 5, w // 2, w * 3 // 5))]
    if not rows or not h // 40 < rows[-1] - rows[0] < h // 5:
        raise ValueError("no focused GTK entry in screenshot")
    mid = (rows[0] + rows[-1]) / (2 * h)
    # Clipped dialogs have the blue focus outline spanning both screen edges.
    fits = not any(focus(x, y) for x in (0, w - 1) for y in rows)
    return mid, fits


def client_fits(trace):
    """Compare the GTK content rectangle (excluding shadows) in logical units."""
    bounds = re.findall(r"xdg_toplevel#\d+\.configure_bounds\((\d+), (\d+)\)", trace)
    windows = re.findall(r"xdg_surface#\d+\.set_window_geometry\(-?\d+, -?\d+, (\d+), (\d+)\)", trace)
    if not bounds or not windows:
        return False
    width, height = map(int, windows[-1])
    max_width, max_height = map(int, bounds[-1])
    return 0 < width <= max_width and 0 < height <= max_height


def main(kernel, initrd, outdir, port):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    ser, qmp = str(out / "serial.sock"), str(out / "qmp.sock")
    qemu = subprocess.Popen([
        "qemu-system-aarch64", "-M", "virt", "-cpu", "max", "-smp", "8", "-m", "4096",
        "-kernel", kernel, "-append",
        "console=ttyAMA0 rdinit=/init fetchtest=phone panic=-1 systemd.firstboot=off",
        "-initrd", initrd,
        "-netdev", f"user,id=n0,restrict=on,guestfwd=tcp:10.0.2.100:8080-cmd:socat - TCP:127.0.0.1:{int(port)}",
        "-device", "virtio-net-pci,netdev=n0",
        "-device", "bochs-display,xres=1080,yres=2460,romfile=",
        "-device", "virtio-multitouch-pci",
        "-display", "none", "-no-reboot",
        "-serial", f"unix:{ser},server=on,wait=off", "-qmp", f"unix:{qmp},server=on,wait=off",
    ], stdout=open(out / "qemu.log", "w"), stderr=subprocess.STDOUT)
    t0 = time.time()
    time.sleep(2)
    if qemu.poll() is not None:
        print("FAIL QEMU exited:", (out / "qemu.log").read_text().strip())
        return 1
    try:
        s = Serial(ser)
        q = QMP(qmp)
        boot = s.read_until(PROMPT, 600)
        if not boot:
            raise RuntimeError("serial login missing")
        check("SHA-256 verified" in boot and "root ready" in boot and "systemd[1]: systemd" in boot,
              "verified RAM transfer, extraction and systemd handoff")
        print(f"INFO serial login at {time.time() - t0:.0f} s (TCG)", flush=True)
        s.s.sendall(b"export TERM=dumb; stty -echo cols 200\n")
        rc, failed = s.run("systemctl --failed --no-legend --plain | awk '{print $1}'")
        (out / "failed-units.txt").write_text(failed)
        check(rc == 0 and not failed.strip(), "no failed system units at login")
        active = False
        for _ in range(12):
            rc, o = s.run("systemctl is-active denial; pidof deniald")
            if rc == 0 and re.fullmatch(r"active\s+\d+", o.strip()):
                initial_pid = o.split()[-1]
                active = True
                break
            time.sleep(10)
        check(active, "denial.service active with deniald running (%.0f s after boot start)" % (time.time() - t0))
        if not active:
            raise RuntimeError("deniald never started")
        rc, o = s.run("runuser -u denial -- env DENIAL_SHELL_PROFILE=mobile XDG_RUNTIME_DIR=/run/user/1000 denial-session --check 2>&1")
        (out / "session-check.txt").write_text(o)
        check(rc == 0 and "bochs-drm" in o and "mobile" in o
              and "LIBGL_ALWAYS_SOFTWARE=1" in o and "line 137" not in o,
              "official launcher --check on the Bochs card (software GLES)")

        def wait_frame(name, seconds):
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                time.sleep(3)
                q.cmd("screendump", filename=str(out / name))
                w, h, colours, lit = ppm_stats(out / name)
                if (w, h) == (1080, 2460) and colours > 100 and lit > 0.2:
                    print(f"INFO {name} at {time.time()-t0:.0f} s ({colours} sampled colours, {lit:.0%} lit)", flush=True)
                    return True
            return False

        check(wait_frame("home.ppm", 90), "mobile shell drew on 1080x2460 output")

        # Touch: the device enumerates as a touchscreen, and injected
        # contacts reach the kernel input device the compositor opened.
        rc, o = s.run("for e in /sys/class/input/event*; do n=$(cat $e/device/name); "
                      "case $n in *MultiTouch*) echo ${e##*/};; esac; done")
        ev = o.strip()
        if not re.fullmatch(r"event\d+", ev):
            raise RuntimeError("missing touch event")
        rc, o = s.run(f"udevadm info /dev/input/{ev} | grep -E 'ID_INPUT_TOUCHSCREEN=1|WL_OUTPUT'")
        check(ev and "ID_INPUT_TOUCHSCREEN=1" in o, f"virtio multi-touch is a touchscreen ({ev})")
        rc, o = s.run(f"ls -l /proc/$(pidof deniald)/fd 2>/dev/null | grep -c /dev/input/{ev}")
        check(rc == 0 and o.strip() not in ("", "0"), "deniald holds the touchscreen open")
        s.run(f"(timeout 8 cat /dev/input/{ev} | wc -c > /tmp/touch-bytes) & reader=$!")
        time.sleep(2)

        def tap(x, y):
            # QEMU 11.1 stalled on QMP mtt. Inject Linux input_event records
            # into the emulated touchscreen inside the isolated ARM64 VM.
            def frame(events):
                raw = b"".join(struct.pack("<qqHHi", 0, 0, *e) for e in events + [(0, 0, 0)])
                data = base64.b64encode(raw).decode()
                rc, _ = s.run(f"echo {data} | base64 -d > /dev/input/{ev}")
                if rc != 0:
                    raise RuntimeError("guest evdev injection failed")
            frame([(3, 47, 0), (3, 57, 1), (3, 53, int(x * 32767)),
                   (3, 54, int(y * 32767)), (1, 330, 1)])
            time.sleep(0.1)
            frame([(3, 47, 0), (3, 57, -1), (1, 330, 0)])

        tap(0.5, 0.5)
        rc, o = s.run('wait "$reader"; test -s /tmp/touch-bytes && cat /tmp/touch-bytes')
        check(rc == 0 and re.search(r"(?m)^[1-9][0-9]*$", o), "touch contacts reached the input device")

        # Client lifecycle: a GTK Wayland client connects, draws, exits.
        rc, sock = s.run("ls /run/user/1000 | grep -E '^wayland-[0-9]+$' | head -1")
        sock = sock.strip()
        if not re.fullmatch(r"wayland-\d+", sock):
            raise RuntimeError("missing Wayland socket")
        rc, journal = s.run("journalctl -b _COMM=deniald --no-pager -o cat | tail -100; cat /home/denial/.local/state/denial/outputs.conf; cat /proc/$(pidof deniald)/task/*/comm | sort -u")
        (out / "startup.txt").write_text(journal)
        check("llvmpipe-" in journal and "scale=Virtual-1,2.75" in journal
              and "transform=Virtual-1,normal" in journal, "llvmpipe workers and portrait scale")
        rc, baseline = s.run("free -m; ps -o rss=,comm= -C deniald,Xwayland; systemctl show denial -p NRestarts")
        (out / "baseline.txt").write_text(baseline)
        check(rc == 0 and "NRestarts=0" in baseline, "no automatic restarts before client launch")
        rc, fd0 = s.run("ls /proc/$(pidof deniald)/fd | wc -l")

        soak = os.environ.get("PHASE7_SOAK") == "1"
        if soak:
            def sample(stage):
                rc, stats = s.run("p=$(pidof deniald); echo SAMPLE $p $(ls /proc/$p/fd | wc -l) "
                                  "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo) "
                                  "$(awk '/^VmRSS:/{print $2}' /proc/$p/status) "
                                  "$(awk '/^RssAnon:/{print $2}' /proc/$p/status)")
                m = re.search(r"^SAMPLE (\d+) (\d+) (\d+) (\d+) (\d+)$", stats, re.M)
                if rc or not m or m[1] != initial_pid:
                    raise RuntimeError(f"invalid compositor sample at {stage}")
                line = stage + "," + ",".join(m.groups())
                print("INFO", line, flush=True)
                with (out / "samples.csv").open("a") as f:
                    print(line, file=f)

            (out / "samples.csv").write_text("stage,pid,fds,available_kib,rss_kib,anon_kib\n")
            sample("before-first")

        # The mobile shell fills portrait space with a fixed-aspect dialog.
        # Size only the test client's window, leaving other GTK apps alone.
        rc, _ = s.run("mkdir -p /tmp/entry/gtk-4.0 && "
                      "echo 'window { min-height: 800px; }' >/tmp/entry/gtk-4.0/gtk.css")
        if rc:
            raise RuntimeError("cannot set the test dialog height")

        def launch():
            s.run("runuser -u denial -- env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY="
                  f"{sock} XDG_CONFIG_HOME=/tmp/entry GDK_SCALE=1 GDK_BACKEND=wayland GSK_RENDERER=cairo WAYLAND_DEBUG=client "
                  "zenity --entry --title=Denial --text=Input >/tmp/zenity.log 2>&1 &")

        launch()
        time.sleep(15)
        rc, o = s.run("pidof zenity")
        check(rc == 0 and o.strip(), f"Wayland client (zenity, GTK4) connected and running on {sock}")
        q.cmd("screendump", filename=str(out / "shot-2.ppm"))
        changed = Path(out / "home.ppm").read_bytes() != Path(out / "shot-2.ppm").read_bytes()
        check(changed, "the screen changed with the client mapped")
        rc, geometry = s.run("grep -E 'set_window_geometry|preferred_scale|set_destination|"
                             "create_buffer|xdg_toplevel.*configure' /tmp/zenity.log | head -20")
        (out / "geometry-1.txt").write_text(geometry)
        check(rc == 0 and client_fits(geometry), "GTK content fits the Wayland output bounds")
        y, visible = entry_target(out / "shot-2.ppm")
        check(visible, "GTK focus outline clears both panel edges")
        tap(0.5, y)
        time.sleep(5)
        q.cmd("screendump", filename=str(out / "keyboard.ppm"))
        tap(0.25, 0.79)
        time.sleep(3)
        q.cmd("screendump", filename=str(out / "typed.ppm"))
        rc, trace = s.run("grep -m1 ack_configure /tmp/zenity.log; grep -m1 'attach(wl_buffer' /tmp/zenity.log; grep -E 'text_input|wl_touch' /tmp/zenity.log | tail -50")
        (out / "client.txt").write_text(trace)
        check("ack_configure" in trace and "attach" in trace, "Wayland configure and buffer attach")
        check("zwp_text_input_v3" in trace and ".enable()" in trace, "client enabled Wayland text input")
        check(re.search(r"wl_touch#\d+\.down", trace) and ".up(" in trace, "touch delivered to Wayland client")
        check(".show_input_panel()" in trace and 'set_surrounding_text("s", 1, 1)' in trace,
              "Denial keyboard entered s into GTK")
        rc, _ = s.run("pkill -TERM zenity")
        check(rc == 0, "client alive until requested termination")
        time.sleep(2)
        rc, o = s.run("pidof zenity")
        check(rc == 1, "client exited on SIGTERM")
        time.sleep(5)
        rc, fd1 = s.run("ls /proc/$(pidof deniald)/fd | wc -l")
        check(fd1.strip().isdigit() and fd0.strip().isdigit() and int(fd1) <= int(fd0) + 2,
              f"compositor file descriptors back after the client ({fd0.strip()} -> {fd1.strip()})")

        # Memory with the session up.
        rc, o = s.run("free -m | awk 'NR==2{print $2, $3, $7}'; ps -o rss=,comm= -C deniald,Xwayland,zenity")
        (out / "memory.txt").write_text(o)
        print("INFO memory (total used available MiB; then RSS KiB):", " ".join(o.split()))

        if soak:
            sample("after-first")
            for i in range(2, 7):
                launch()
                time.sleep(10)
                rc, geometry = s.run("grep -E 'ack_configure|attach\\(wl_buffer|set_window_geometry|"
                                     "preferred_scale|set_destination|create_buffer|xdg_toplevel.*configure' "
                                     "/tmp/zenity.log | head -50")
                (out / f"geometry-{i}.txt").write_text(geometry)
                check(rc == 0 and "ack_configure" in geometry and "attach(wl_buffer" in geometry,
                      f"cycle {i} configured and attached a buffer")
                q.cmd("screendump", filename=str(out / f"client-{i}.ppm"))
                check(client_fits(geometry), f"cycle {i} fits the Wayland output bounds")
                _, visible = entry_target(out / f"client-{i}.ppm")
                check(visible, f"cycle {i} entry clears both panel edges")
                sample(f"open-{i}")
                rc, _ = s.run("pkill -TERM zenity")
                time.sleep(6)
                gone, _ = s.run("pidof zenity")
                check(rc == 0 and gone == 1, f"cycle {i} closed")
                sample(f"closed-{i}")
            time.sleep(30)
            sample("idle")
            rc, fds = s.run("ls /proc/$(pidof deniald)/fd | wc -l")
            check(rc == 0 and fds.strip().isdigit() and int(fds) <= int(fd0) + 2,
                  f"file descriptors after idle ({fd0.strip()} -> {fds.strip()})")

        # Failure handling: the compositor is killed; systemd restarts it.
        rc, pid0 = s.run("pidof deniald")
        check(active and pid0.strip() == initial_pid, "same compositor PID through client lifecycle (%.0f s from boot)" % (time.time() - t0))
        s.run("kill -9 $(pidof deniald)")
        restarted = False
        for _ in range(30):
            time.sleep(10)
            rc, pid1 = s.run("systemctl is-active denial >/dev/null && pidof deniald")
            if rc == 0 and pid1.strip() and pid1.strip() != pid0.strip():
                restarted = True
                break
        check(restarted, "deniald killed: systemd restarted the session")
        rc, o = s.run("journalctl -b -u denial --no-pager -o cat | tail -60")
        (out / "denial-journal.txt").write_text(o)
        rc, _ = s.run("systemctl is-active --quiet denial && grep -Eq '/run/user/1000/wayland-[0-9]+$' /proc/net/unix")
        check(rc == 0, "Wayland socket and service available after restart")
        s.s.sendall(b"systemctl poweroff\n")
        # Drain the socket so shutdown logs cannot block the console.
        try:
            s.read_until("reboot: Power down", 150)
        except EOFError:
            pass
        qemu.wait(timeout=30)
        check(qemu.returncode == 0 and "Power down" in (out / "serial.log").read_text(errors="replace"), "clean poweroff")
    finally:
        if qemu.poll() is None:
            qemu.kill()
            qemu.wait()
    fails = sum(1 for ok, _ in results if not ok)
    print(f"{'PASS' if not fails else 'FAIL'} emulated graphical session: {len(results) - fails}/{len(results)}")
    return fails


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
