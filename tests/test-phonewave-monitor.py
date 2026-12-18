"""Host-only PTY/replay tests for the adapted Phonewave monitor bundle."""
import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import pty
import re
import select
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone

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
import os, subprocess, sys, time
mode = os.environ.get('FAKE_FASTBOOT_MODE', 'good')
name = sys.argv[2] if len(sys.argv) > 2 else ''
values = {
    'denial-install': 'yes',
    'product': 'Motorola Edge (2021)',
    'partition-size:userdata': '0x37446fb000',
    'max-download-size': '0x40000000',
}
if mode in ('spawn_child', 'leader_exit'):
    child = subprocess.Popen(['sleep', '30'])
    open(os.environ['FAKE_CHILD_PID'], 'w').write(str(child.pid))
    if mode == 'leader_exit':
        print('denial-install: yes')
        sys.exit(0)
    time.sleep(5)
if mode == 'timeout':
    time.sleep(5)
    sys.exit(0)
if mode == 'expired':
    time.sleep(0.755)
if mode == 'slow':
    time.sleep(0.4)
if mode in ('incomplete', 'no_identity', 'contradictory', 'no_device'):
    time.sleep(0.5)
if mode == 'prefixed_contradictory' and name == os.environ.get('FAKE_QUERY_TARGET'):
    print(f"{name}: {values.get(name, 'unknown')}")
    print(f"(bootloader) {name}: no")
    sys.exit(0)
if mode == 'timing_contradictory' and name == os.environ.get('FAKE_QUERY_TARGET'):
    print(f"{name}: {values.get(name, 'unknown')}")
    print(f"Finished. Total time: 0.001s FAILED {name}: no")
    sys.exit(0)
if mode == 'failed_timing_contradictory':
    print(f"Finished. Total time: 0.001s FAILED {name}: no")
    sys.exit(1)
if mode == 'no_device':
    print('fastboot: error: no devices found')
    sys.exit(1)
if mode == 'incomplete' and name == 'partition-size:userdata':
    values[name] = '0x0'
if mode == 'no_identity' and name == 'denial-install':
    values[name] = 'no'
if mode == 'contradictory' and name == 'denial-install':
    print('denial-install: no')
print(f"{name}: {values.get(name, 'unknown')}")
""")
    path.chmod(0o755)
    return path


def lifecycle(root, bundle, monitor, EXPECTED, logger, fake_fastboot, *,
              fastboot_mode='good', scenario='good'):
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
    env['PHONEWAVE_FASTBOOT'] = str(fake_fastboot)
    env['FAKE_FASTBOOT_MODE'] = fastboot_mode
    if scenario == 'missing_fastboot':
        env['PHONEWAVE_FASTBOOT'] = str(root / 'no-such-fastboot')
    cmd = [sys.executable, '-I', '-B', str(bundle / 'monitor.py'), str(root), str(baseline)]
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
            )
            if scenario != 'abort_before_hint':
                initial += "BERLNA-DIAG: SHELL-READY ttyGS0 (USB ACM)\n"
            initial += (
                "=== BERLNA kernel watch (since boot) ===\n"
                + 'K[    0.502778] ' + monitor.SUPPLIES[0] + '\n'
                + 'K[    0.502779] ' + monitor.SUPPLIES[1] + '\n'
            )
            if scenario != 'delayed_ext4':
                initial += "K[    0.900000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem\n"
            initial += '\n'.join('K[    0.990000] ' + msg for msg in EXPECTED) + '\n'
            if scenario == 'abort_before_hint':
                initial += "BERLNA-DIAG: POWEROFF-REQUEST from the kernel (test)\n"
            os.write(master, initial.encode())
            if scenario in ('abort_before_hint', 'missing_fastboot'):
                deadline = time.monotonic() + 2
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.05)
                assert proc.poll() is not None, 'early abort did not exit'
                extra = b''
                while select.select([master], [], [], .05)[0]:
                    extra += os.read(master, 4096)
                assert monitor.RETURN.encode() not in extra
                output = proc.communicate(timeout=2)[0]
                return log.read_text(), output, proc.returncode, False
            assert select.select([master], [], [], 5)[0], log.read_text()[-400:]
            assert os.read(master, 4096) == (monitor.PROBE + '\n').encode()
            warning = "BERLNA-DIAG: POWEROFF-REQUEST from the kernel (test)\n"
            response = (
                monitor.PROBE + '\nP9BAT Charging\n' +
                'P9MAP /sys/devices/platform/soc@0/1d84000.ufshc/host0/'
                'target0:0:0/0:0:0:4/block/sdb/sdb27 494845952 4096 1 '
                '31229952 463615960 1 65:11 MAJOR=65 MINOR=11 DEVNAME=sdb27 '
                'DEVTYPE=partition PARTN=27 PARTNAME=userdata '
                'PARTUUID=11111111-2222-3333-4444-555555555555\nP9END\n'
            )
            if scenario == 'abort_after_hint':
                os.write(master, warning.encode())
                deadline = time.monotonic() + 2
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.05)
                assert proc.poll() is not None, 'hint abort did not exit'
                extra = b''
                while select.select([master], [], [], .05)[0]:
                    extra += os.read(master, 4096)
                assert monitor.RETURN.encode() not in extra
                output = proc.communicate(timeout=2)[0]
                return log.read_text(), output, proc.returncode, False
            if scenario == 'abort_same_read_before_shell':
                os.write(master, (warning + response).encode())
                deadline = time.monotonic() + 2
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.05)
                assert proc.poll() is not None, 'same-read abort did not exit'
                extra = b''
                while select.select([master], [], [], .05)[0]:
                    extra += os.read(master, 4096)
                assert monitor.RETURN.encode() not in extra
                output = proc.communicate(timeout=2)[0]
                return log.read_text(), output, proc.returncode, False
            up = 1.57
            if scenario == 'delayed_shell':
                end = time.monotonic() + 3.2
                while time.monotonic() < end:
                    up += .4
                    os.write(master, (thermal(up) + '\n').encode())
                    time.sleep(.2)
            if scenario == 'late_shell':
                end = time.monotonic() + 4.25
                while time.monotonic() < end and proc.poll() is None:
                    up += .4
                    os.write(master, (thermal(up) + '\n').encode())
                    time.sleep(.15)
            if scenario == 'abort_same_read_after_shell':
                os.write(master, (response + warning).encode())
            elif scenario not in ('shell_timeout', 'late_shell'):
                os.write(master, response.encode())
            p9_time = time.monotonic()
            if scenario == 'delayed_ext4':
                os.write(master, (
                    "K[    1.100000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem\n"
                ).encode())
            owner_written = False
            if scenario not in ('no_owner', 'late_owner', 'late_shell'):
                token = 'SCREEN-OK\n' if scenario != 'bad_owner' else 'WRONG\n'
                time.sleep(.05)
                (root / 'owner.ok').write_text(token)
                owner_written = True
            removed = wrote_root = False
            if scenario == 'write_fail':
                root.chmod(0o500)
                wrote_root = True
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                if scenario == 'late_owner' and not owner_written:
                    if time.monotonic() - p9_time >= 3.05:
                        (root / 'owner.ok').write_text('SCREEN-OK\n')
                        owner_written = True
                if scenario == 'removed_owner' and not removed and time.monotonic() - p9_time >= 1.0:
                    (root / 'owner.ok').unlink()
                    removed = True
                ready, _, _ = select.select([master], [], [], .1)
                if ready:
                    chunk = os.read(master, 4096)
                    if chunk == (monitor.RETURN + '\n').encode():
                        got_return = True
                        if scenario == 'post_return_tamper_qual':
                            (root / 'rescue-qualification.txt').write_text('invalid\n')
                        elif scenario == 'post_return_tamper_owner':
                            (root / 'owner.ok').unlink()
                        if scenario != 'unconfirmed_return':
                            os.write(master, (monitor.RETURN + '\n').encode())
                        time.sleep(.12)
                        break
                up += .4
                temp = thermal(up)
                if scenario == 'thermal_abort' and up > 2.3:
                    temp = thermal(up, **{'gpuss0-thermal': 55000})
                if scenario != 'delayed_shell' or 'P9BAT' in log.read_text():
                    os.write(master, (temp + '\n').encode())
            if scenario == 'shell_timeout':
                deadline = time.monotonic() + 6
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.05)
            if wrote_root:
                root.chmod(0o700)
        except BaseException:
            if proc.poll() is None:
                proc.kill()
            raise
        finally:
            os.close(master)
            os.close(slave)
        thread.join(2)
        assert status == [0], status
        try:
            output = proc.communicate(timeout=6)[0]
        except subprocess.TimeoutExpired:
            proc.kill()
            output = proc.communicate()[0]
    return log.read_text(), output, proc.returncode, got_return


def replay(bundle, root, data, success=False):
    (root / 'acm.log').write_text(data)
    result = subprocess.run([sys.executable, '-I', '-B', str(bundle / 'monitor.py'),
                             str(root), '--replay'], cwd=bundle,
                            capture_output=True, timeout=4)
    assert (result.returncode == 0) == success, result
    assert b'Traceback' not in result.stderr, result.stderr


def stamp_prefix(ts):
    dt = datetime.fromtimestamp(ts, timezone.utc)
    return dt.strftime('%Y-%m-%dT%H:%M:%S.') + f'{dt.microsecond // 1000:03d}Z'


def line_stamp(line):
    return datetime.fromisoformat(line[1:line.index(']')]).timestamp()


def child_gone(pid, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        try:
            state = Path(f'/proc/{pid}/stat').read_text().split()[2]
            if state == 'Z':
                return True
        except OSError:
            return True
        time.sleep(.02)
    return False


def synthetic_monitor(monitor, EXPECTED, *, replay=False, shell_offset=0.2, base=1800000000.0):
    m = monitor.Monitor()
    m.replay = replay

    def line(ts, body):
        return f'[{stamp_prefix(ts)}] {body}'

    m.feed(line(base, 'Starting kernel ...'), 0)
    m.feed(f'# opened /dev/pts/1 usb=1d6b:0104 {stamp_prefix(base)}', 0)
    for body in (
            "BERLNA-DIAG: KERNEL-OK 7.3.7-berlna-stage1 on 'Motorola Edge (2021)'",
            'BERLNA-DIAG: DIAG-SUMMARY errors=0 (phonewave early userspace)',
            thermal(1.57),
            'BERLNA-DIAG: USB-CONFIGURED host enumerated the gadget',
            'BERLNA-DIAG: SHELL-READY ttyGS0 (USB ACM)',
            '=== BERLNA kernel watch (since boot) ===',
            'K[    0.502778] ' + monitor.SUPPLIES[0],
            'K[    0.502779] ' + monitor.SUPPLIES[1],
            *['K[    0.990000] ' + msg for msg in EXPECTED]):
        m.feed(line(base, body), 0)
    m.feed(line(base + 0.1, '>>> ' + monitor.PROBE), 0)
    if shell_offset is not None:
        m.feed(line(base + shell_offset, 'P9BAT Charging'), 0)
    return m, base


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    bundle = tmp / 'monitor'
    make_bundle(bundle)
    monitor, EXPECTED, logger = load_bundle(bundle)
    assert hashlib.sha256((bundle / 'phase9_events.py').read_bytes()).hexdigest() == (
        'e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708')
    # A FIFO command can wait in the logger across either absolute cutoff.
    from types import SimpleNamespace
    for mono, wall, partial in ((60.1, 59.9, False), (59.9, 60.1, False),
                                (60.0, 60.0, True)):
        now = [59.9, 59.9]
        writes = []

        def blocked_write(fd, data):
            writes.append(bytes(data))
            if len(writes) > 1:
                raise AssertionError('late serial write')
            now[:] = [mono, wall]
            if partial:
                return 1
            raise BlockingIOError

        saved = logger.os, logger.time, logger.select
        try:
            logger.os = SimpleNamespace(write=blocked_write)
            logger.time = SimpleNamespace(monotonic=lambda: now[0], time=lambda: now[1])
            logger.select = SimpleNamespace(select=lambda *args: None)
            try:
                logger.write_all(0, b'command', cutoff=(60, 60))
            except TimeoutError:
                assert writes == [b'command']
            else:
                raise AssertionError('serial cutoff ignored')
        finally:
            logger.os, logger.time, logger.select = saved

    fake = make_fake_fastboot(tmp)

    good_log, good_out, good_rc, good_ret = lifecycle(
        tmp / 'good', bundle, monitor, EXPECTED, logger, fake)
    assert good_rc == 0 and good_ret, good_out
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
        ('incomplete', {'fastboot_mode': 'incomplete'}, True),
        ('no_identity', {'fastboot_mode': 'no_identity'}, True),
        ('contradictory', {'fastboot_mode': 'contradictory'}, True),
        ('no_functionfs', {'fastboot_mode': 'no_device'}, True),
        ('expired_query', {'fastboot_mode': 'expired'}, True),
        ('timeout', {'fastboot_mode': 'timeout'}, True),
        ('thermal', {'scenario': 'thermal_abort'}, True),
        ('bad_owner', {'scenario': 'bad_owner'}, True),
        ('no_owner', {'scenario': 'no_owner'}, True),
        ('late_owner', {'scenario': 'late_owner'}, True),
        ('removed_owner', {'scenario': 'removed_owner'}, True),
        ('write_fail', {'scenario': 'write_fail'}, True),
        ('post_return_tamper_qual', {'scenario': 'post_return_tamper_qual'}, True),
        ('post_return_tamper_owner', {'scenario': 'post_return_tamper_owner'}, True),
        ('abort_same_read_after_shell', {'scenario': 'abort_same_read_after_shell'}, True),
        ('unconfirmed_return', {'scenario': 'unconfirmed_return'}, True),
    ]:
        log, out, rc, ret = lifecycle(tmp / name, bundle, monitor, EXPECTED, logger, fake, **kwargs)
        assert rc != 0 and ret == has_return, (name, rc, ret, out)
        replay(bundle, tmp / name, log)

    for name, scenario in [('abort_before_hint', 'abort_before_hint'),
                           ('abort_after_hint', 'abort_after_hint'),
                           ('abort_same_read_before_shell', 'abort_same_read_before_shell'),
                           ('missing_fastboot', 'missing_fastboot')]:
        log, out, rc, ret = lifecycle(tmp / name, bundle, monitor, EXPECTED, logger, fake,
                                      scenario=scenario)
        assert rc != 0 and not ret, (name, rc, ret, out)
        assert 'OWNER POWER REQUIRED' in out, (name, out)
        replay(bundle, tmp / name, log)

    shell_log, shell_out, shell_rc, shell_ret = lifecycle(
        tmp / 'shell_timeout', bundle, monitor, EXPECTED, logger, fake, scenario='shell_timeout')
    assert shell_rc != 0 and not shell_ret, (shell_rc, shell_ret, shell_out)
    assert 'no verified shell console' in shell_out, shell_out
    late_log, late_out, late_rc, late_ret = lifecycle(
        tmp / 'late_shell', bundle, monitor, EXPECTED, logger, fake, scenario='late_shell')
    assert late_rc != 0 and not late_ret, (late_rc, late_ret, late_out)
    assert 'no verified shell console' in late_out, late_out

    # Process-group cleanup: kill a running leader and a surviving child,
    # and kill a child left after its leader exited.
    for mode in ('spawn_child', 'leader_exit'):
        pidfile = tmp / f'child-{mode}.pid'
        env = os.environ.copy()
        env.update({'PHONEWAVE_FASTBOOT': str(fake), 'FAKE_FASTBOOT_MODE': mode,
                    'FAKE_CHILD_PID': str(pidfile)})
        old = {k: os.environ.get(k) for k in ('PHONEWAVE_FASTBOOT', 'FAKE_FASTBOOT_MODE',
                                              'FAKE_CHILD_PID')}
        os.environ.update({k: env[k] for k in old})
        runner = None
        try:
            runner = monitor.QueryRunner()
            start = time.monotonic()
            runner.tick(start)
            for _ in range(100):
                if pidfile.exists() and pidfile.read_text().strip():
                    break
                time.sleep(.01)
            pid = int(pidfile.read_text())
            if mode == 'spawn_child':
                time.sleep(.8)
                runner.tick(time.monotonic())
            else:
                time.sleep(.2)
                runner.tick(time.monotonic())
            assert child_gone(pid), (mode, pid)
            assert not runner.errors, (mode, runner.errors)
        finally:
            if runner is not None:
                runner.stop()
            if 'pid' in locals():
                try:
                    os.kill(pid, 9)
                except OSError:
                    pass
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    # Prefixed contradictory response must fail for every query name.
    query_names = ('denial-install', 'product', 'partition-size:userdata', 'max-download-size')
    for name, expected in monitor.EXPECTED_QUERIES:
        good = f'{name}: {expected}\n'
        assert monitor.parse_query_output(good, name, expected) == (name, expected)
        assert monitor.parse_query_output(
            f'(bootloader) {name}: {expected}\n', name, expected) == (name, expected)
        assert monitor.parse_query_output(
            good + 'Finished. Total time: 0.002s\n', name, expected) == (name, expected)
        for bad in (
                good + 'FAILED (remote: nope)\n',
                good + f'Finished. Total time: 0.001s FAILED {name}: no\n',
                good + f'Finished. Total time: 0.001s {name}: no\n',
                good + f'Finished. Total time: 0.001s (bootloader) {name}: no\n',
                good + f'{name}: no\n',
                good + f'(bootloader) {name}: no\n',
                good + f'other: {expected}\n',
                good + 'Finished. Total time: 0.001s\nFinished. Total time: 0.002s\n',
                good + 'Finished. Total time: oops\n'):
            assert monitor.parse_query_output(bad, name, expected) is None, bad
    for mode in ('prefixed_contradictory', 'timing_contradictory',
                 'failed_timing_contradictory'):
        for target in query_names:
            saved = {k: os.environ.get(k) for k in (
                'PHONEWAVE_FASTBOOT', 'FAKE_FASTBOOT_MODE', 'FAKE_QUERY_TARGET')}
            os.environ.update({'PHONEWAVE_FASTBOOT': str(fake),
                               'FAKE_FASTBOOT_MODE': mode,
                               'FAKE_QUERY_TARGET': target})
            runner = None
            try:
                runner = monitor.QueryRunner()
                for _ in range(100):
                    runner.tick(time.monotonic())
                    if runner.done or runner.errors:
                        break
                    time.sleep(.01)
                assert runner.errors and runner.done, (mode, target, runner.errors, runner.values)
            finally:
                if runner is not None:
                    runner.stop()
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

    # Query timing uses the internal monotonic clock, including at completion
    # and observation deadline boundaries despite stale caller timestamps.
    saved = {k: os.environ.get(k) for k in ('PHONEWAVE_FASTBOOT', 'FAKE_FASTBOOT_MODE')}
    os.environ.update({'PHONEWAVE_FASTBOOT': str(fake), 'FAKE_FASTBOOT_MODE': 'good'})
    clock = [0.0]
    try:
        stale = monitor.QueryRunner()
        stale.clock = lambda: clock[0]
        stale.tick(0.0)
        for _ in range(100):
            if stale.proc.poll() is not None:
                break
            time.sleep(.01)
        clock[0] = 0.8
        stale.tick(0.749)
        assert stale.index == 0 and not stale.values, (stale.index, stale.values)
        assert not stale.errors and not stale.done, stale.errors
        stale.stop()

        stale_obs = monitor.QueryRunner()
        stale_obs.clock = lambda: clock[0]
        clock[0] = 0.0
        stale_obs.tick(0.0, observation_deadline=0.5)
        for _ in range(100):
            if stale_obs.proc.poll() is not None:
                break
            time.sleep(.01)
        clock[0] = 0.6
        stale_obs.tick(0.0, observation_deadline=0.5)
        assert stale_obs.index == 0 and not stale_obs.values, stale_obs.values
        stale_obs.stop()

        late_launch = monitor.QueryRunner()
        late_launch.clock = lambda: clock[0]
        clock[0] = 0.8
        late_launch.tick(0.0, observation_deadline=0.75)
        assert late_launch.proc is None and late_launch.index == 0
        late_launch.stop()

        # Final observation callback crossing the command deadline must not
        # allow any of the four query positions to commit.
        for idx, (name, expected) in enumerate(monitor.EXPECTED_QUERIES):
            final_race = monitor.QueryRunner()
            final_race.index = idx
            final_race.identity = idx > 0
            final_race.clock = lambda: clock[0]
            clock[0] = 0.0
            final_race.tick(0.0, window_check=lambda: True)
            for _ in range(100):
                if final_race.proc.poll() is not None:
                    break
                time.sleep(.01)
            clock[0] = 0.749
            calls = [0]

            def racing_check():
                calls[0] += 1
                if calls[0] == 3:
                    clock[0] = 0.751
                return True

            final_race.tick(0.0, window_check=racing_check)
            assert calls[0] >= 3, calls
            assert final_race.index == idx and name not in final_race.values, (
                idx, name, final_race.values)
            final_race.stop()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # Live monotonic observation deadline, shell-response timeout, return
    # dispatch and confirmation timing, and qualification file validation.
    late_live, base = synthetic_monitor(monitor, EXPECTED)
    late_line = (f'[{stamp_prefix(base + 0.7)}] K[    0.900000] <3> EXT4-fs (sdb27): '
                 "VFS: Can't find ext4 filesystem")
    late_live.feed(late_line, 3.05)
    assert 'late evidence' in late_live.errors, late_live.errors
    assert late_live.abort_shell_ready is True and late_live.ext4 == 0

    late_probe, _ = synthetic_monitor(monitor, EXPECTED)
    late_probe.feed(f'[{stamp_prefix(base + 0.2)}] ignored', 3.05)
    assert 'late evidence' in late_probe.errors, late_probe.errors

    # Wall-clock observation expiry rejects buffered qualification evidence
    # while the monotonic window is still open and still allows THERM safety lines.
    old_time = monitor.time

    class WallLateClock:
        def monotonic(self):
            return 2.95

        def time(self):
            return base + 3.30

    try:
        monitor.time = WallLateClock()
        wall_late, _ = synthetic_monitor(monitor, EXPECTED)
        wall_ext4 = (f'[{stamp_prefix(base + 2.9)}] K[    0.900000] <3> '
                     "EXT4-fs (sdb27): VFS: Can't find ext4 filesystem")
        wall_late.feed(wall_ext4, 2.95)
        assert 'late evidence' in wall_late.errors, wall_late.errors
        assert wall_late.ext4 == 0
        wall_therm, _ = synthetic_monitor(monitor, EXPECTED)
        wall_therm.feed(f'[{stamp_prefix(base + 2.95)}] ' + thermal(1.97), 2.95)
        assert not wall_therm.errors, wall_therm.errors
    finally:
        monitor.time = old_time

    replay_late_shell, base = synthetic_monitor(
        monitor, EXPECTED, replay=True, shell_offset=None)
    replay_late_shell.stamp = base + 1.5
    replay_late_shell.feed(f'[{stamp_prefix(base + 4.3)}] P9BAT Charging', 0)
    assert 'shell response timeout' in replay_late_shell.errors, replay_late_shell.errors
    assert replay_late_shell.shell_ready is None

    for offset, reason in ((2.96, 'early return'), (9.0, 'late return')):
        m, base = synthetic_monitor(monitor, EXPECTED)
        m.stamp = base + 0.2 + offset - 1.0
        m.feed(f'[{stamp_prefix(base + 0.2 + offset)}] >>> reboot -f', offset)
        assert reason in m.errors, (offset, m.errors)

    confirm_late, base = synthetic_monitor(monitor, EXPECTED)
    confirm_late.sent = True
    confirm_late.return_line_stamp = base + 0.2 + 3.0
    confirm_late.stamp = base + 0.2 + 3.0 + 5.01 - 1.0
    confirm_late.feed(f'[{stamp_prefix(base + 0.2 + 3.0 + 5.01)}] reboot -f', 8.3)
    assert 'confirmation timing' in confirm_late.errors, confirm_late.errors

    # Qualification temporary-file cleanup ownership and live content validation.
    qdir = tmp / 'qual-test'
    qdir.mkdir()
    qstate, base = synthetic_monitor(monitor, EXPECTED)
    qstate.queries_complete_at = base + 1.0
    qstate.owner_mtime = base + 1.0
    qstate.qual_values = {name: expected for name, expected in monitor.EXPECTED_QUERIES}
    monitor.record_queries(qdir, qstate)
    pre_tmp = qdir / 'rescue-qualification.txt.tmp'
    pre_tmp.write_text('keep-me\n')
    try:
        monitor.write_qualification(qdir, qstate)
    except OSError:
        pass
    else:
        raise AssertionError('pre-existing qualification temp unexpectedly accepted')
    assert pre_tmp.read_text() == 'keep-me\n'
    assert not (qdir / 'rescue-qualification.txt').exists()
    pre_tmp.unlink()
    (qdir / 'owner.ok').write_text('SCREEN-OK\n')
    os.utime(qdir / 'owner.ok', (base + 1.0, base + 1.0))
    monitor.write_qualification(qdir, qstate)
    assert monitor.validate_evidence(qdir, qstate)
    (qdir / 'rescue-qualification.txt').write_text('invalid\n')
    assert not monitor.validate_evidence(qdir, qstate)
    assert qstate.errors
    (qdir / 'rescue-qualification.txt').unlink()
    qstate.errors.clear()
    monitor.write_qualification(qdir, qstate)
    assert monitor.validate_evidence(qdir, qstate)
    good_qual = (qdir / 'rescue-qualification.txt').read_text()

    def shift_qual_timestamp(text, key, delta):
        return '\n'.join(
            f'{key}={float(line.split("=", 1)[1]) + delta:.6f}'
            if line.startswith(key + '=') else line
            for line in text.splitlines()) + '\n'

    (qdir / 'rescue-qualification.txt').write_text(
        shift_qual_timestamp(good_qual, 'queries-complete', 0.009))
    qstate.errors.clear()
    assert not monitor.validate_evidence(qdir, qstate), qstate.errors
    (qdir / 'rescue-qualification.txt').write_text(good_qual.replace(
        'queries-complete=', 'queries-complete=0.0'))
    qstate.errors.clear()
    assert not monitor.validate_evidence(qdir, qstate)
    (qdir / 'rescue-qualification.txt').write_text(good_qual)
    os.utime(qdir / 'owner.ok', (base + 1.009, base + 1.009))
    qstate.errors.clear()
    assert not monitor.validate_evidence(qdir, qstate), qstate.errors
    os.utime(qdir / 'owner.ok', (base + 1.0, base + 1.0))
    (qdir / 'owner.ok').write_text('  SCREEN-OK \n')
    os.utime(qdir / 'owner.ok', (base + 1.0, base + 1.0))
    qstate.errors.clear()
    assert not monitor.validate_evidence(qdir, qstate), qstate.errors
    assert monitor.load_qualification(qdir) is None
    (qdir / 'owner.ok').write_text('SCREEN-OK\n')
    os.utime(qdir / 'owner.ok', (base + 1.0, base + 1.0))
    for key in ('shell-ready', 'observation-deadline', 'queries-complete', 'owner-mtime'):
        mutated = '\n'.join(
            f'{key}=0' + line.split('=', 1)[1] if line.startswith(key + '=') else line
            for line in good_qual.splitlines()) + '\n'
        (qdir / 'rescue-qualification.txt').write_text(mutated)
        qstate.errors.clear()
        assert not monitor.validate_evidence(qdir, qstate), key
    (qdir / 'rescue-qualification.txt').write_text(good_qual)
    qstate.errors.clear()
    assert monitor.validate_evidence(qdir, qstate), qstate.errors

    (qdir / 'rescue-qualification.txt').write_text(
        shift_qual_timestamp(good_qual, 'queries-complete', .009))
    assert monitor.load_qualification(qdir) is None
    (qdir / 'rescue-qualification.txt').write_text(good_qual)
    shell_ms = 1800000000123
    shell_stamp = shell_ms / 1000
    for delta_ms, ok in ((2998, False), (2999, True), (3000, True),
                         (3500, True), (3501, False), (4000, False)):
        assert monitor.dispatch_timestamp_ok(shell_stamp, (shell_ms + delta_ms) / 1000) is ok

    # Dual-clock observation window, query launch/commit guard, and
    # exception-safe owner metadata handling.
    window_state = monitor.Monitor()
    window_state.shell_ready = 0.0
    window_state.observation_deadline = base + 3.2
    old_time = monitor.time

    class DualClock:
        def __init__(self, monotonic_value, wall_value):
            self.monotonic_value = monotonic_value
            self.wall_value = wall_value

        def monotonic(self):
            return self.monotonic_value

        def time(self):
            return self.wall_value

    try:
        for mono, wall, expected in (
                (2.95, base + 3.19, True),
                (2.95, base + 3.30, False),
                (3.01, base + 3.19, False),
                (3.00, base + 3.20, True),
                (3.00, base + 3.21, False)):
            monitor.time = DualClock(mono, wall)
            assert monitor.observation_window_open(window_state) is expected, (mono, wall)
    finally:
        monitor.time = old_time

    saved = {k: os.environ.get(k) for k in ('PHONEWAVE_FASTBOOT', 'FAKE_FASTBOOT_MODE')}
    os.environ.update({'PHONEWAVE_FASTBOOT': str(fake), 'FAKE_FASTBOOT_MODE': 'good'})
    clock = [0.0]
    try:
        blocked = monitor.QueryRunner()
        blocked.clock = lambda: clock[0]
        blocked.tick(0.0, window_check=lambda: False)
        assert blocked.proc is None and blocked.index == 0
        assert 'late query' in blocked.errors and blocked.done
        blocked.stop()

        blocked_after = monitor.QueryRunner()
        blocked_after.clock = lambda: clock[0]
        clock[0] = 0.0
        blocked_after.tick(0.0, window_check=lambda: True)
        for _ in range(100):
            if blocked_after.proc.poll() is not None:
                break
            time.sleep(.01)
        clock[0] = 0.1
        blocked_after.tick(0.0, window_check=lambda: False)
        assert blocked_after.index == 0 and not blocked_after.values
        assert 'late query' in blocked_after.errors and blocked_after.done
        blocked_after.stop()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    owner_dir = tmp / 'owner-helper'
    owner_dir.mkdir()
    owner_state = monitor.Monitor()
    owner_state.start = base
    owner_state.observation_deadline = base + 3.0
    owner_file = owner_dir / 'owner.ok'
    owner_file.write_text('SCREEN-OK\n')
    os.utime(owner_file, (base + 1.0, base + 1.0))
    assert monitor.validated_owner_mtime(owner_dir, owner_state) is not None
    owner_state.errors.clear()
    owner_file.unlink()
    assert monitor.validated_owner_mtime(owner_dir, owner_state) is None
    assert owner_state.errors

    # Replay mutations against the good capture and qualification evidence.
    root = tmp / 'good'
    replay(bundle, root, good_log, True)
    ext4_body = "K[    0.900000] <3> EXT4-fs (sdb27): VFS: Can't find ext4 filesystem"
    lines = good_log.splitlines(True)
    ext4_idx = next(i for i, line in enumerate(lines) if ext4_body in line)
    p9bat = next(line for line in lines if 'P9BAT Charging' in line)
    shell_ts = line_stamp(p9bat)
    replay(bundle, root, ''.join(lines[:ext4_idx] + lines[ext4_idx + 1:]))
    replay(bundle, root, ''.join(lines[:ext4_idx + 1] + [lines[ext4_idx]] + lines[ext4_idx + 1:]))
    replay(bundle, root, good_log.replace("Can't find ext4 filesystem",
                                          "EXT4-fs error: bad superblock"))
    replay(bundle, root, good_log.replace(ext4_body, ext4_body.replace('sdb27', 'sda27')))
    late_ext4 = lines[ext4_idx].replace(lines[ext4_idx].split('] ', 1)[0],
                                        f'[{stamp_prefix(shell_ts + 3.5)}')
    replay(bundle, root, good_log.replace(lines[ext4_idx], late_ext4))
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
    send_line = next(line for line in lines if line.rstrip().endswith('] >>> reboot -f'))
    for delta in (0.11, 2.96, 9.0):
        early = send_line.replace(send_line.split('] ', 1)[0], f'[{stamp_prefix(shell_ts + delta)}')
        replay(bundle, root, good_log.replace(send_line, early))
    # Disconnect 6 s after return with fresh thermal records is still a
    # confirmation-timeout failure.
    send_ts = line_stamp(send_line)
    last_therm = max(i for i, line in enumerate(lines[:-1]) if 'BERLNA-DIAG: THERM ' in line)
    last_up = float(re.search(r'up=([0-9.]+)', lines[last_therm]).group(1))
    fresh = [
        f'[{stamp_prefix(send_ts + 2.0)}] ' + thermal(last_up + 1.0) + '\n',
        f'[{stamp_prefix(send_ts + 4.5)}] ' + thermal(last_up + 2.0) + '\n',
    ]
    assert lines[-1].startswith('# device disappeared')
    delayed_disconnect = (''.join(lines[:-1]) + ''.join(fresh) +
                          f"# device disappeared {stamp_prefix(send_ts + 6.0)}\n")
    replay(bundle, root, delayed_disconnect)
    for mutation in ('missing_qual', 'bad_query', 'bad_session', 'missing_owner', 'stale_owner'):
        moved = tmp / f'q-{mutation}'
        moved.mkdir()
        for name in ('acm.log', 'owner.ok', 'queries.txt', 'rescue-qualification.txt'):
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
        elif mutation == 'missing_owner':
            (moved / 'owner.ok').unlink()
        else:
            handoff = next(line for line in lines if line.endswith('] Starting kernel ...\n'))
            old_mtime = line_stamp(handoff) - 10
            os.utime(moved / 'owner.ok', (old_mtime, old_mtime))
            q.write_text('\n'.join(
                f'owner-mtime={old_mtime:.6f}' if line.startswith('owner-mtime=') else line
                for line in q.read_text().splitlines()) + '\n')
        replay(bundle, moved, good_log)

    # Live-loop global deadline: a verified shell gets the monitored return,
    # while an unverified shell must exit to owner Power recovery.
    class FakeClock:
        def __init__(self, wall_base):
            self.now = 0.1
            self.wall_base = wall_base
            self.writer = None

        def monotonic(self):
            return self.now

        def time(self):
            return self.wall_base + (self.now - 0.1)

        def sleep(self, _):
            self.now += 0.2
            if self.now > 75:
                raise AssertionError('global deadline test did not terminate')
            if self.writer is not None:
                self.writer(self)

    class DummyQueries:
        def __init__(self):
            self.errors = set()
            self.done = False
            self.values = {}

        def tick(self, *args, **kwargs):
            pass

        def stop(self):
            return True

    def global_deadline_case(name, verified):
        case = tmp / name
        case.mkdir()
        os.mkfifo(case / 'acm.cmd')
        wall_base = 1800000000.0
        log = case / 'acm.log'
        log.write_text(
            '# phase9 single Linux session\n'
            f'[{stamp_prefix(wall_base)}] Starting kernel ...\n'
            f'# opened /dev/pts/1 usb=1d6b:0104 {stamp_prefix(wall_base + 0.01)}\n'
            f"[{stamp_prefix(wall_base + 0.02)}] BERLNA-DIAG: KERNEL-OK "
            "7.3.7-berlna-stage1 on 'Motorola Edge (2021)'\n")
        clock = FakeClock(wall_base)
        ready_written = False
        sent = []
        old_time = monitor.time
        old_send = monitor.send
        old_queries = monitor.QueryRunner
        output = io.StringIO()

        def fake_send(path, command, guard):
            sent.append(command)
            if command == monitor.RETURN:
                if name == 'global-buffered' and command == monitor.PROBE:
                    clock.now = 55.2
                stamp = stamp_prefix(clock.time())
                with log.open('a') as handle:
                    handle.write(f'[{stamp}] >>> {monitor.RETURN}\n')
                    handle.write(f'[{stamp}] Rebooting.\n')
                    handle.write(f'# device disappeared {stamp}\n')
            if command == monitor.PROBE and verified:
                if name == 'global-buffered' and command == monitor.PROBE:
                    clock.now = 55.2
                stamp = stamp_prefix(clock.time())
                with log.open('a') as handle:
                    handle.write(f'[{stamp}] >>> {monitor.PROBE}\n')
                    handle.write(f'[{stamp}] P9BAT Charging\n')

        def writer(clk):
            nonlocal ready_written
            if verified and not ready_written and clk.now >= 53.8:
                with log.open('a') as handle:
                    handle.write(f'[{stamp_prefix(clk.time())}] '
                                 'BERLNA-DIAG: SHELL-READY ttyGS0 (USB ACM)\n')
                ready_written = True

        clock.writer = writer
        message = ''
        try:
            monitor.time = clock
            monitor.send = fake_send
            monitor.QueryRunner = DummyQueries
            with contextlib.redirect_stdout(output):
                try:
                    monitor.run(case, 0.0, False)
                except SystemExit as exc:
                    message = str(exc)
                else:
                    raise AssertionError('global deadline did not exit')
        finally:
            monitor.time = old_time
            monitor.send = old_send
            monitor.QueryRunner = old_queries
        if name == 'global-buffered':
            assert sent == [monitor.PROBE] and 'no verified console' in message, (message, sent)
        elif verified:
            assert sent == [monitor.PROBE, monitor.RETURN], (message, sent, output.getvalue())
            assert 'return confirmation and disconnect observed' in output.getvalue(), message
            assert 'global deadline' in output.getvalue(), output.getvalue()
        else:
            assert not sent, (message, sent, output.getvalue())
            assert 'no verified console' in message, (message, output.getvalue())

    for rc, data in ((0, ''), (1, ''), (1, ' fastboot: error: no devices found \n')):
        worker = monitor.QueryRunner()
        worker.clock = lambda: .1
        worker.proc = type('Process', (), {'poll': lambda self: rc})()
        worker.deadline = .75
        worker._finish = lambda: data
        worker.tick(0)
        assert worker.done and 'invalid rescue query' in worker.errors

    global_deadline_case('global-buffered', True)
    global_deadline_case('global-verified', True)
    global_deadline_case('global-unverified', False)

    # A completed qualification whose next loop crosses the global deadline
    # must take the global-deadline abort path, not report qualification success.
    class CompletedQueries:
        def __init__(self):
            self.errors = set()
            self.done = False
            self.values = {}

        def tick(self, *args, **kwargs):
            self.done = True
            self.values = {name: expected for name, expected in monitor.EXPECTED_QUERIES}

        def stop(self):
            return True

    wall_t0 = 1800000000.0
    initial = (
        '# phase9 single Linux session\n'
        f'[{stamp_prefix(wall_t0)}] Starting kernel ...\n'
        f'# opened /dev/pts/1 usb=1d6b:0104 {stamp_prefix(wall_t0 + 0.01)}\n'
        f"[{stamp_prefix(wall_t0 + 0.2)}] BERLNA-DIAG: KERNEL-OK "
        "7.3.7-berlna-stage1 on 'Motorola Edge (2021)'\n"
        f'[{stamp_prefix(wall_t0 + 0.2)}] BERLNA-DIAG: DIAG-SUMMARY errors=0 (test)\n'
        f'[{stamp_prefix(wall_t0 + 0.2)}] ' + thermal(1.57) + '\n'
        f'[{stamp_prefix(wall_t0 + 0.2)}] BERLNA-DIAG: SHELL-READY ttyGS0 (USB ACM)\n'
        f'[{stamp_prefix(wall_t0 + 0.2)}] === BERLNA kernel watch (since boot) ===\n'
        f'[{stamp_prefix(wall_t0 + 0.2)}] K[    0.502778] ' + monitor.SUPPLIES[0] + '\n'
        f'[{stamp_prefix(wall_t0 + 0.2)}] K[    0.502779] ' + monitor.SUPPLIES[1] + '\n'
        f'[{stamp_prefix(wall_t0 + 0.2)}] K[    0.900000] <3> EXT4-fs (sdb27): '
        "VFS: Can't find ext4 filesystem\n"
        + ''.join(f'[{stamp_prefix(wall_t0 + 0.2)}] K[    0.990000] {msg}\n'
                  for msg in EXPECTED)
        + f'[{stamp_prefix(wall_t0 + 0.3)}] >>> {monitor.PROBE}\n'
        + f'[{stamp_prefix(wall_t0 + 0.3)}] P9BAT Charging\n'
        + f'[{stamp_prefix(wall_t0 + 0.3)}] P9MAP /sys/devices/platform/soc@0/'
          '1d84000.ufshc/host0/target0:0:0/0:0:0:4/block/sdb/sdb27 '
          '494845952 4096 1 31229952 463615960 1 65:11 MAJOR=65 MINOR=11 '
          'DEVNAME=sdb27 DEVTYPE=partition PARTN=27 PARTNAME=userdata '
          'PARTUUID=11111111-2222-3333-4444-555555555555\n'
        + f'[{stamp_prefix(wall_t0 + 0.3)}] P9END\n'
    )
    for jump in (60.0, 60.1, 61.1):
        complete_case = tmp / f'global-completed-{jump}'
        complete_case.mkdir()
        os.mkfifo(complete_case / 'acm.cmd')
        (complete_case / 'acm.log').write_text(initial)
        (complete_case / 'owner.ok').write_text('SCREEN-OK\n')
        os.utime(complete_case / 'owner.ok', (wall_t0 + 0.5, wall_t0 + 0.5))
        clock = FakeClock(wall_t0)
        jumped = [False]

        def jump_writer(clk):
            if not jumped[0]:
                clk.now = jump
                jumped[0] = True

        clock.writer = jump_writer
        sent = []
        old_time = monitor.time
        old_send = monitor.send
        old_queries = monitor.QueryRunner
        output = io.StringIO()

        def fake_send(path, command, guard):
            sent.append(command)

        try:
            monitor.time = clock
            monitor.send = fake_send
            monitor.QueryRunner = CompletedQueries
            with contextlib.redirect_stdout(output):
                try:
                    monitor.run(complete_case, 0.0, False)
                except SystemExit as exc:
                    reason = str(exc)
                else:
                    raise AssertionError('completed global-deadline case did not exit')
        finally:
            monitor.time = old_time
            monitor.send = old_send
            monitor.QueryRunner = old_queries
        if jump >= 60.1:
            assert not sent and 'hard deadline' in reason, (sent, reason)
            continue
        assert sent == [monitor.RETURN], (sent, output.getvalue())
        assert "global deadline" in output.getvalue(), output.getvalue()
        assert 'RETURN rescue result' not in output.getvalue(), output.getvalue()
    print('PASS Phonewave monitor PTY lifecycle, queries, owner handshake, replay and refusals')
