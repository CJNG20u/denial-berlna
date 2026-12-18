"""Private #26 capture and diskless QEMU tests. Never open a physical port."""
import contextlib
import hashlib
import io
import importlib.util
import os
from pathlib import Path
import pty
import runpy
import subprocess as sp
import sys
import tempfile
import threading
import time

if not sys.flags.isolated or not __debug__:
    sys.exit("requires python3 -I -B with assertions")
repo = Path(__file__).resolve().parents[1]
out = Path(os.environ.get("OUT_DIR", repo.parent / "denial-berlna-out"))
pkg = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else out/"phonewave-berlna/UNSAFE-boot27"
bundle = pkg/"monitor"
capture = out/"milestone-boot26/acm.log"
kernel = out/"p9-fit-r6.hDdp2OoJ/Image"
assert hashlib.sha256(kernel.read_bytes()).hexdigest() == "a7ec77225ed9e43e4d033f11bd3aa85b0382adef32277cf1e2c340a37a61ea51"
assert hashlib.sha256(capture.read_bytes()).hexdigest() == "56865ca14d196a4211d161b3175eb5ce654bff18a2a7e6717154de88f7fc3f6e"
assert hashlib.sha256((bundle/"SHA256SUMS").read_bytes()).hexdigest() == "623659ef2a395f28ce5671dd8aec6fd0d14783f4de58b7ecc0b5bde9f6a9dfe0"
for folder in (pkg, bundle):
    sp.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=folder, check=True)
monitor = runpy.run_path(str(bundle/"monitor.py"))
spec = importlib.util.spec_from_file_location("acm", bundle/"acm-log.py")
logger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(logger)
lines = capture.read_text().splitlines()
state = monitor["Monitor"]()
state.replay = True
for index, line in enumerate(lines, 1):
    state.feed(line, 0)
    if state.errors:
        break
assert index == 161 and state.errors == {"invalid evidence"} and state.ready is None
assert "BERLNA-DIAG: BERLNA-DIAG: SHELL-READY" in lines[149]
assert "sh: ===: not found" in lines[158] and "THERM up=(USB AC===" in line
print("PASS unmodified #26 rejected at mixed thermal/header record", flush=True)

# Retain complete producer records. No repaired log is used for qualification.
bodies = [s.partition("] ")[2] for s in lines]
history = [s for s in bodies[125:152] if s.startswith("BERLNA-DIAG: ") and s.count("BERLNA-DIAG:") == 1]
records = [s for s in bodies[:267] if s.startswith("K[")]
thermal = [s for s in bodies[161:] if s.startswith("BERLNA-DIAG: THERM ")][:5]
assert len(records) == 106 and not any("EXT4-fs" in s for s in bodies)
assert len(thermal) == 5 and "update_rtc" in bodies[285]
archive = sp.check_output(["zstd", "-qdc", pkg/"frame.zst"])
assert (pkg/"frame.zst").read_bytes().ljust(10425678, b"\0") == (pkg/"ramdisk.cpio.zst").read_bytes()


def member(name):
    return sp.check_output(["cpio", "--quiet", "-i", "--to-stdout", name], input=archive)


watch = member("usr/lib/berlna/phonewave-watch")
assert b"exec sh -i" not in member("init") and b"/run/usb-ready" not in watch
bridge = watch[watch.index(b"# Sourced by phonewave-watch"):]
# Run the packaged console code and BusyBox on the unchanged ARM64 kernel.
# Map its tty to a virtual UART. Use RAM files as sysfs, never attach disks.
init = b"""#!/bin/busybox sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
ln -s ttyAMA0 /dev/ttyGS0
(
    usleep 270000
    cat /partial >>/run/kwatch
    usleep 140000
    cat /rest >>/run/kwatch
    if [ -f /rtc ]; then
        while [ ! -f /run/probe-started ]; do usleep 20000; done
        sleep 1
        cat /rtc >>/run/kwatch
    fi
    for f in /thermal*; do
        sleep 1
        cat "$f" >>/run/markers
    done
) &
""" + bridge


def fixture(root, mode):
    fs = root/"fs"
    fs.mkdir()
    (fs/"dev").mkdir()
    (fs/"run").mkdir()
    (fs/"bin").mkdir()
    (fs/"bin/busybox").write_bytes(member("bin/busybox"))
    (fs/"bin/busybox").chmod(0o755)
    (fs/"init").write_bytes(init)
    (fs/"init").chmod(0o755)
    (fs/"run/markers").write_text("\n".join(history)+"\n")
    (fs/"run/kwatch").write_text("\n".join(records[:-1])+"\n")
    (fs/"partial").write_text(records[-1][:22])
    extra = ""
    if mode == "complete":
        extra = "K[    2.400000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem\n"
    elif mode in ("rtc", "early-rtc"):
        fault = bodies[284]+"\n"+bodies[285]+"\n"
        if mode == "rtc":
            (fs/"rtc").write_text(fault)
        else:
            with (fs/"run/kwatch").open("a") as stream:
                stream.write(fault)
    (fs/"rest").write_text(records[-1][22:]+"\n"+extra)
    for i, sample in enumerate(thermal):
        (fs/f"thermal{i}").write_text(sample+"\n")
    battery = fs/"sys/class/power_supply/qcom-battmgr-bat/status"
    battery.parent.mkdir(parents=True)
    battery.write_text("Charging\n")
    disk = fs/"sys/devices/platform/soc@0/1d84000.ufshc/host0/target0:0:0/0:0:0:4/block/sdb"
    (disk/"queue").mkdir(parents=True)
    (disk/"sdb27").mkdir()
    (fs/"sys/class/block").mkdir()
    (fs/"sys/class/block/sdb27").symlink_to("/"+str((disk/"sdb27").relative_to(fs)))
    for key, value in {"size":"494845952", "queue/logical_block_size":"4096", "ro":"1",
                       "sdb27/start":"31229952", "sdb27/size":"463615960", "sdb27/ro":"1",
                       "sdb27/dev":"65:11", "sdb27/uevent":"MAJOR=65 MINOR=11 DEVNAME=sdb27 "
                       "DEVTYPE=partition PARTN=27 PARTNAME=userdata "
                       "PARTUUID=11111111-2222-3333-4444-555555555555"}.items():
        (disk/key).write_text(value+"\n")
    names = "".join(f"{p.relative_to(fs)}\n" for p in fs.rglob("*"))
    (root/"test.cpio").write_bytes(sp.check_output(
        ["cpio", "--quiet", "-o", "-H", "newc", "--owner=0:0"], input=names.encode(), cwd=fs))


def run(root, mode):
    fixture(root, mode)
    fake = root/"query"
    fake.write_text("#!/bin/sh\ncase \"$2\" in\n" + "".join(
        f"{k}) echo '{k}: {v}' ;;\n" for k, v in monitor["EXPECTED_QUERIES"])+"*) exit 1 ;;\nesac\n")
    fake.chmod(0o700)
    log = root/"acm.log"
    master, slave = pty.openpty()
    boot, first = pty.openpty()
    ports = [os.ttyname(first), os.ttyname(slave)]
    logger.usb_identity = dict(zip(ports, ("18d1:4ee0", "1d6b:0104"))).__getitem__
    logger.candidates = lambda: ports[:1]

    def wait_for(text):
        for _ in range(300):
            if log.exists() and text in log.read_text():
                return
            time.sleep(.01)
        raise AssertionError(text)

    status = []
    def collect():
        status.append(logger.main(["--phase9", "--reconnect", "--log", str(log),
                                   "--cmd-fifo", str(root/"acm.cmd")]))
    thread = threading.Thread(target=collect, daemon=True)
    baseline = time.monotonic()
    thread.start()
    wait_for("usb=18d1:4ee0")
    os.write(boot, b"Starting kernel ...\n")
    wait_for("Starting kernel ...")
    ports.pop(0)
    os.close(boot)
    os.close(first)
    wait_for("usb=1d6b:0104")
    command = [sys.executable, "-I", "-B", str(bundle/"monitor.py"), str(root)]
    env = dict(os.environ, PHONEWAVE_FASTBOOT=str(fake))
    proc = sp.Popen(command+[str(baseline)], stdout=sp.PIPE, stderr=sp.STDOUT, env=env)
    assert proc.stdout.readline().strip() == b"armed"
    (root/"owner.ok").write_text("SCREEN-OK\n")
    guest = sp.Popen(["qemu-system-aarch64", "-machine", "virt", "-cpu", "cortex-a72",
                      "-m", "1024", "-smp", "2", "-nodefaults", "-display", "none", "-nic", "none",
                      "-monitor", "none", "-serial", "stdio", "-no-reboot", "-kernel", kernel,
                      "-initrd", root/"test.cpio", "-append", "rdinit=/init console=ttyAMA0 loglevel=0 panic=-1"],
                     stdin=master, stdout=master)
    os.close(master)
    os.close(slave)
    try:
        if mode == "early-rtc":
            output = proc.communicate(timeout=10)[0]
            assert proc.returncode and b"abort before verified shell" in output
            assert ">>> " not in log.read_text()
            guest.kill()
            guest.wait()
            thread.join(2)
            assert not thread.is_alive()
            return
        guest.wait(timeout=14)
        thread.join(2)
        output = proc.communicate(timeout=4)[0]
    finally:
        for child in (guest, proc):
            if child.poll() is None:
                child.kill()
                child.wait()
    assert status == [0] and guest.returncode == 0
    data = log.read_text()
    assert "sh: ===: not found" not in data and "BERLNA-DIAG: BERLNA-DIAG:" not in data
    assert data.count("SHELL-READY") == 1 and data.count(">>> "+monitor["PROBE"]) == 1
    assert data.count("P9BAT Charging") == 1 and data.count("] P9END\n") == 1
    assert data.count(">>> reboot -f") == 1 and data.count("] Rebooting.\n") == 1
    assert [s.partition("] ")[2] for s in data.splitlines() if "] K[" in s][:len(records)] == records
    replay = sp.run(command+["--replay"], capture_output=True, env=env, timeout=4)
    assert (replay.returncode == 0) == (proc.returncode == 0) == (mode == "complete"), output
    if mode != "complete":
        assert b"return confirmation and disconnect observed" in output, output
        assert (b"storage abort" if mode == "rtc" else b"missing evidence") in output, output



for scenario in ("missing-ext4", "complete", "rtc", "early-rtc"):
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        run(Path(tmp), scenario)
    print("PASS", scenario, "no command" if scenario == "early-rtc" else
          "verified shell, one acknowledged return and disconnect", flush=True)
