"""Host-only PTY/replay test for the adapted Phonewave monitor bundle."""
import hashlib
import importlib.util
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import tempfile
import threading
import time

if not sys.flags.isolated or not __debug__:
    sys.exit("requires isolated Python with assertions enabled")
ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / 'scripts/host/phonewave_monitor.py'


def make_bundle(directory):
    subprocess.run([sys.executable, '-I', '-B', str(GENERATOR), str(directory)], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run(['sha256sum', '-c', '--quiet', 'SHA256SUMS'], cwd=directory, check=True)


def load_bundle(bundle):
    sys.path.insert(0, str(bundle))
    import monitor
    from phase9_events import EXPECTED
    spec = importlib.util.spec_from_file_location('logger', bundle / 'acm-log.py')
    logger = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(logger)
    return monitor, EXPECTED, logger


def thermal(up, **changes):
    fields = {
        'qcom-battmgr-bat': 27000, 'gpuss0-thermal': 34100, 'gpuss1-thermal': 32900,
        'pm7325-thermal': 37000, 'xo-thermal': 31217, 'quiet-thermal': 28066,
        'sdm-skin-thermal': 32673, 'chg-skin-thermal': 32923,
    }
    fields.update(changes)
    body = ' '.join(f'{k}={v}' for k, v in fields.items())
    return f'BERLNA-DIAG: THERM up={up:.2f} {body} cdev=0,0,0,0,0'


def lifecycle(root, bundle, monitor, EXPECTED, logger):
    root.mkdir()
    log = root / 'acm.log'
    boot, first = pty.openpty()
    master, slave = pty.openpty()
    ports = [os.ttyname(first), os.ttyname(slave)]
    logger.usb_identity = dict(zip(ports, ('18d1:4ee0', '1d6b:0104'))).__getitem__
    logger.candidates = lambda: ports[:1]
    status = []

    def capture():
        status.append(logger.main(['--phase9', '--reconnect', '--log', str(log),
                                   '--cmd-fifo', str(root / 'acm.cmd')]))

    def wait_for(text):
        for _ in range(300):
            if log.exists() and text in log.read_text():
                return
            time.sleep(.01)
        raise AssertionError(text)

    thread = threading.Thread(target=capture, daemon=True)
    thread.start()
    wait_for('usb=18d1:4ee0')
    baseline = time.monotonic()
    os.write(boot, b'Starting kernel ...\n')
    wait_for('Starting kernel ...')
    ports.pop(0)
    os.close(boot)
    os.close(first)
    wait_for('usb=1d6b:0104')
    cmd = [sys.executable, '-I', '-B', str(bundle / 'monitor.py'), str(root), str(baseline)]
    with subprocess.Popen(cmd, cwd=bundle, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True) as proc:
        try:
            assert proc.stdout.readline().strip() == 'armed'
            os.write(master, (
                "BERLNA-DIAG: KERNEL-OK 7.3.7-berlna-stage1 on 'Motorola Edge (2021)'\n"
                "BERLNA-DIAG: DIAG-SUMMARY errors=0 (phonewave early userspace)\n"
                + thermal(1.57) + "\n"
                + "BERLNA-DIAG: USB-CONFIGURED host enumerated the gadget\n"
                + "BERLNA-DIAG: SHELL-READY ttyGS0 (USB ACM)\n"
                + "=== BERLNA kernel watch (since boot) ===\n"
                + 'K[    0.502778] ' + monitor.SUPPLIES[0] + '\n'
                + 'K[    0.502779] ' + monitor.SUPPLIES[1] + '\n'
                + "K[    0.900000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem\n"
                + '\n'.join('K[    0.990000] ' + msg for msg in EXPECTED) + '\n'
            ).encode())

            def receive(expected):
                assert select.select([master], [], [], 5)[0], log.read_text()[-400:]
                assert os.read(master, 4096) == (expected + '\n').encode()

            receive(monitor.PROBE)
            os.write(master, (monitor.PROBE + '\nP9BAT Charging\n' +
                              'P9MAP /sys/devices/platform/soc@0/1d84000.ufshc/host0/'
                              'target0:0:0/0:0:0:4/block/sdb/sdb27 494845952 4096 1 '
                              '31229952 463615960 1 65:11 MAJOR=65 MINOR=11 DEVNAME=sdb27 '
                              'DEVTYPE=partition PARTN=27 PARTNAME=userdata '
                              'PARTUUID=11111111-2222-3333-4444-555555555555\nP9END\n').encode())
            deadline = time.monotonic() + 6
            up = 1.57
            while time.monotonic() < deadline:
                ready, _, _ = select.select([master], [], [], .5)
                if ready:
                    assert os.read(master, 4096) == (monitor.RETURN + '\n').encode()
                    break
                up += .8
                os.write(master, (thermal(up) + '\n').encode())
            else:
                raise AssertionError('missing return request')
            os.write(master, (monitor.RETURN + '\n').encode())
            time.sleep(.12)
        finally:
            os.close(master)
            os.close(slave)
        thread.join(2)
        assert status == [0], status
        output = proc.communicate(timeout=6)[0]
        assert proc.returncode == 0, output
        assert 'console return' in output, output
    return log.read_text()


def replay(bundle, root, data, success=False):
    (root / 'acm.log').write_text(data)
    result = subprocess.run([sys.executable, '-I', '-B', str(bundle / 'monitor.py'),
                             str(root), '--replay'], cwd=bundle,
                            capture_output=True, timeout=4)
    assert (result.returncode == 0) == success, result
    assert b'Traceback' not in result.stderr, result.stderr


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    bundle = tmp / 'monitor'
    make_bundle(bundle)
    monitor, EXPECTED, logger = load_bundle(bundle)
    assert hashlib.sha256((bundle / 'phase9_events.py').read_bytes()).hexdigest() == (
        'e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708')
    root = tmp / 'live'
    good = lifecycle(root, bundle, monitor, EXPECTED, logger)
    replay(bundle, root, good, True)
    ext4_body = "K[    0.900000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem"
    assert good.count('EXT4-fs') == 1
    lines = good.splitlines(True)
    ext4_idx = next(i for i, line in enumerate(lines) if ext4_body in line)
    no_ext4 = ''.join(line for i, line in enumerate(lines) if i != ext4_idx)
    replay(bundle, root, no_ext4)
    replay(bundle, root, ''.join(lines[:ext4_idx + 1] + [lines[ext4_idx]] + lines[ext4_idx + 1:]))
    replay(bundle, root, good.replace("Can't find ext4 filesystem",
                                      "EXT4-fs error: bad superblock"))
    replay(bundle, root, good.replace(ext4_body, ext4_body.replace('sdb27', 'sdz27')))
    replay(bundle, root, good.replace('31229952 463615960 1', '31229952 463615960 0'))
    replay(bundle, root, good.replace('PARTNAME=userdata', 'PARTNAME=other'))
    replay(bundle, root, good.replace('qcom-battmgr-bat=27000', 'qcom-battmgr-bat=40000'))
    replay(bundle, root, good.replace('gpuss0-thermal=34100', 'gpuss0-thermal=55000'))
    replay(bundle, root, good.replace(EXPECTED[0], 'missing'))
    replay(bundle, root, good + 'unexpected\n')
    replay(bundle, root, good.replace('# device disappeared', '# lost'))
    print('PASS Phonewave monitor PTY lifecycle, replay and fail-closed refusals')
