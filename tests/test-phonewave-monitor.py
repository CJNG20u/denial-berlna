"""Host-only PTY/replay tests for the adapted Phonewave monitor bundle."""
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


def make_fake_fastboot(directory):
    path = directory / 'fake-fastboot'
    path.write_text("""#!/usr/bin/env python3
import os, sys, time
mode = os.environ.get('FAKE_FASTBOOT_MODE', 'good')
name = sys.argv[2] if len(sys.argv) > 2 else ''
values = {
    'denial-install': 'yes',
    'product': 'Motorola Edge (2021)',
    'partition-size:userdata': '0x37446fb000',
    'max-download-size': '0x40000000',
}
if mode == 'timeout':
    time.sleep(5)
    sys.exit(0)
if mode == 'slow':
    time.sleep(0.4)
if mode == 'incomplete' and name == 'partition-size:userdata':
    values[name] = '0x0'
if mode == 'no_identity' and name == 'denial-install':
    values[name] = 'no'
print(f"{name}: {values.get(name, 'unknown')}")
""")
    path.chmod(0o755)
    return path


def lifecycle(root, bundle, monitor, EXPECTED, logger, fake_fastboot, *,
              fastboot='/usr/bin/false', fastboot_mode='good', scenario='good'):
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
        for _ in range(400):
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
    env = os.environ.copy()
    env['PHONEWAVE_FASTBOOT'] = fastboot if fastboot != '/usr/bin/false' else str(fake_fastboot)
    env['FAKE_FASTBOOT_MODE'] = fastboot_mode
    if scenario == 'missing_fastboot':
        env['PHONEWAVE_FASTBOOT'] = str(root / 'no-such-fastboot')
    cmd = [sys.executable, '-I', '-B', str(bundle / 'monitor.py'), str(root), str(baseline)]
    returning = False
    output = ''
    got_return = False
    with subprocess.Popen(cmd, cwd=bundle, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True) as proc:
        try:
            assert proc.stdout.readline().strip() == 'armed'
            initial = (
                "BERLNA-DIAG: KERNEL-OK 7.3.7-berlna-stage1 on 'Motorola Edge (2021)'\n"
                "BERLNA-DIAG: DIAG-SUMMARY errors=0 (phonewave early userspace)\n"
                + thermal(1.57) + "\n"
                + "BERLNA-DIAG: USB-CONFIGURED host enumerated the gadget\n"
                + "BERLNA-DIAG: SHELL-READY ttyGS0 (USB ACM)\n"
                + "=== BERLNA kernel watch (since boot) ===\n"
                + 'K[    0.502778] ' + monitor.SUPPLIES[0] + '\n'
                + 'K[    0.502779] ' + monitor.SUPPLIES[1] + '\n'
            )
            if scenario != 'delayed_ext4':
                initial += "K[    0.900000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem\n"
            initial += '\n'.join('K[    0.990000] ' + msg for msg in EXPECTED) + '\n'
            os.write(master, initial.encode())

            assert select.select([master], [], [], 5)[0], log.read_text()[-400:]
            assert os.read(master, 4096) == (monitor.PROBE + '\n').encode()
            if scenario == 'delayed_shell':
                time.sleep(1.0)
            if scenario != 'no_owner':
                token = 'SCREEN-OK\n' if scenario != 'bad_owner' else 'WRONG\n'
                (root / 'owner.ok').write_text(token)
            if scenario != 'shell_timeout':
                os.write(master, (
                    monitor.PROBE + '\nP9BAT Charging\n' +
                    'P9MAP /sys/devices/platform/soc@0/1d84000.ufshc/host0/'
                    'target0:0:0/0:0:0:4/block/sdb/sdb27 494845952 4096 1 '
                    '31229952 463615960 1 65:11 MAJOR=65 MINOR=11 DEVNAME=sdb27 '
                    'DEVTYPE=partition PARTN=27 PARTNAME=userdata '
                    'PARTUUID=11111111-2222-3333-4444-555555555555\nP9END\n'
                ).encode())
            if scenario == 'delayed_ext4':
                os.write(master, (
                    "K[    1.100000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem\n"
                ).encode())
            up = 1.57
            deadline = time.monotonic() + 7
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                ready, _, _ = select.select([master], [], [], .25)
                if ready:
                    chunk = os.read(master, 4096)
                    if chunk == (monitor.RETURN + '\n').encode():
                        got_return = True
                        returning = True
                        if scenario != 'unconfirmed_return':
                            os.write(master, (monitor.RETURN + '\n').encode())
                        time.sleep(.12)
                        break
                up += .4
                temp = thermal(up)
                if scenario == 'thermal_abort' and up > 2.3:
                    temp = thermal(up, **{'gpuss0-thermal': 55000})
                if scenario != 'shell_timeout' and scenario != 'delayed_shell':
                    os.write(master, (temp + '\n').encode())
                elif scenario == 'delayed_shell' and 'P9BAT' in log.read_text():
                    os.write(master, (temp + '\n').encode())
            if scenario == 'shell_timeout':
                deadline = time.monotonic() + 6
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.05)
        finally:
            os.close(master)
            os.close(slave)
        thread.join(2)
        assert status == [0], status
        output = proc.communicate(timeout=6)[0]
    return log.read_text(), output, proc.returncode, got_return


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
    fake = make_fake_fastboot(tmp)

    good_log, good_out, good_rc, got_return = lifecycle(
        tmp / 'good', bundle, monitor, EXPECTED, logger, fake)
    assert good_rc == 0 and got_return, good_out
    assert 'console return' in good_out, good_out
    replay(bundle, tmp / 'good', good_log, True)

    delayed_log, delayed_out, delayed_rc, delayed_ret = lifecycle(
        tmp / 'delayed', bundle, monitor, EXPECTED, logger, fake, scenario='delayed_shell')
    assert delayed_rc == 0 and delayed_ret, delayed_out
    replay(bundle, tmp / 'delayed', delayed_log, True)

    ext4_log, ext4_out, ext4_rc, ext4_ret = lifecycle(
        tmp / 'delayed_ext4', bundle, monitor, EXPECTED, logger, fake, scenario='delayed_ext4')
    assert ext4_rc == 0 and ext4_ret, ext4_out
    replay(bundle, tmp / 'delayed_ext4', ext4_log, True)

    slow_log, slow_out, slow_rc, slow_ret = lifecycle(
        tmp / 'slow_queries', bundle, monitor, EXPECTED, logger, fake, fastboot_mode='slow')
    assert slow_rc == 0 and slow_ret, slow_out
    replay(bundle, tmp / 'slow_queries', slow_log, True)

    for name, kwargs, has_return in [
        ('missing_fastboot', {'scenario': 'missing_fastboot'}, True),
        ('incomplete', {'fastboot_mode': 'incomplete'}, True),
        ('no_identity', {'fastboot_mode': 'no_identity'}, True),
        ('timeout', {'fastboot_mode': 'timeout'}, True),
        ('thermal', {'scenario': 'thermal_abort'}, True),
        ('bad_owner', {'scenario': 'bad_owner'}, True),
        ('no_owner', {'scenario': 'no_owner'}, True),
        ('unconfirmed_return', {'scenario': 'unconfirmed_return'}, True),
    ]:
        log, out, rc, ret = lifecycle(tmp / name, bundle, monitor, EXPECTED, logger, fake, **kwargs)
        assert rc != 0 and ret == has_return, (name, rc, ret, out)
        replay(bundle, tmp / name, log)

    shell_log, shell_out, shell_rc, shell_ret = lifecycle(
        tmp / 'shell_timeout', bundle, monitor, EXPECTED, logger, fake, scenario='shell_timeout')
    assert shell_rc != 0 and not shell_ret, (shell_rc, shell_ret, shell_out)
    assert 'no verified shell console' in shell_out, shell_out

    # Replay mutations against the good capture and qualification evidence.
    root = tmp / 'good'
    replay(bundle, root, good_log, True)
    ext4_body = "K[    0.900000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem"
    lines = good_log.splitlines(True)
    ext4_idx = next(i for i, line in enumerate(lines) if ext4_body in line)
    replay(bundle, root, ''.join(lines[:ext4_idx] + lines[ext4_idx + 1:]))
    replay(bundle, root, ''.join(lines[:ext4_idx + 1] + [lines[ext4_idx]] + lines[ext4_idx + 1:]))
    replay(bundle, root, good_log.replace("Can't find ext4 filesystem",
                                          "EXT4-fs error: bad superblock"))
    replay(bundle, root, good_log.replace('0:0:0:4/block', '0:0:0:2/block'))
    replay(bundle, root, good_log.replace('31229952 463615960 1', '31229952 463615960 0'))
    replay(bundle, root, good_log.replace('PARTNAME=userdata', 'PARTNAME=other'))
    replay(bundle, root, good_log.replace('qcom-battmgr-bat=27000', 'qcom-battmgr-bat=40000'))
    replay(bundle, root, good_log.replace('gpuss0-thermal=34100', 'gpuss0-thermal=55000'))
    replay(bundle, root, good_log.replace(EXPECTED[0], 'missing'))
    rtc = ("K[   11.241255] <3> ufshcd-qcom 1d84000.ufshc: ufshcd_query_attr: "
           "opcode 0x04 for idn 15 failed, index 0, err = -1")
    prefix = lines[ext4_idx].split('] ', 1)[0] + '] '
    replay(bundle, root, good_log.replace(lines[ext4_idx], lines[ext4_idx] + prefix + rtc + '\n'))
    poweroff = "BERLNA-DIAG: POWEROFF-REQUEST from the kernel (orderly_poweroff)"
    replay(bundle, root, good_log.replace(lines[ext4_idx],
                                          lines[ext4_idx] + prefix + poweroff + '\n'))
    replay(bundle, root, good_log + 'unexpected\n')
    replay(bundle, root, good_log.replace('# device disappeared', '# lost'))
    return_lines = [line for line in lines if line.rstrip().endswith('] reboot -f')]
    assert return_lines
    replay(bundle, root, good_log.replace(return_lines[-1], ''))
    for mutation in ('missing_qual', 'bad_query', 'bad_session', 'missing_owner'):
        moved = tmp / f'q-{mutation}'
        moved.mkdir()
        for name in ('acm.log', 'owner.ok', 'rescue-qualification.txt'):
            src = root / name
            if src.exists():
                (moved / name).write_text(src.read_text())
        q = moved / 'rescue-qualification.txt'
        if mutation == 'missing_qual':
            q.unlink()
        elif mutation == 'bad_query':
            q.write_text(q.read_text().replace('partition-size:userdata=0x37446fb000',
                                               'partition-size:userdata=0x0'))
        elif mutation == 'bad_session':
            q.write_text(q.read_text().replace('session=', 'session=other-'))
        else:
            (moved / 'owner.ok').unlink()
        replay(bundle, moved, good_log)
    print('PASS Phonewave monitor PTY lifecycle, queries, owner handshake, replay and refusals')
