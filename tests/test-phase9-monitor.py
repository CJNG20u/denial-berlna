"""Run the isolated monitor against private files and the real logger on a PTY."""
import hashlib
import importlib.util
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time

host = Path(__file__).resolve().parents[1] / 'scripts/host'
shadow = len(sys.argv)==3 and sys.argv[2]=='--rescue-shadow'
if shadow:
    sys.path.insert(0,str(host))
    import rescue_monitor
    host = Path(sys.argv[1]).resolve()
    for filename,expected in rescue_monitor.files():
        assert (host/filename).read_bytes() == expected
elif len(sys.argv) == 2:
    staged = Path(sys.argv[1]).resolve()
    for filename in ('acm-log.py', 'monitor.py', 'phase9_events.py'):
        assert (staged/filename).read_bytes() == (host/filename).read_bytes()
    host = staged
sys.path.insert(0, str(host))
import monitor
from phase9_events import EXPECTED

spec = importlib.util.spec_from_file_location('logger', host/'acm-log.py')
logger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(logger)
warning = 'K[    5.000000] <4> ufshcd-qcom 1d84000.ufshc: unexpected device response'
thermal = ('BERLNA-DIAG: THERM up=1.57 qcom-battmgr-bat=27000 gpuss0-thermal=34100 '
           'gpuss1-thermal=32900 pm7325-thermal=37000 xo-thermal=31217 quiet-thermal=28066 '
           'sdm-skin-thermal=32673 chg-skin-thermal=32923 cdev=0,0,0,0,0')
mapping = ('P9MAP /sys/devices/platform/soc@0/1d84000.ufshc/host0/target0:0:0/0:0:0:4/'
           'block/sdb/sdb27 494845952 4096 1 31229952 463615960 1 65:11 MAJOR=65 MINOR=11 '
           'DEVNAME=sdb27 DEVTYPE=partition PARTN=27 PARTNAME=userdata '
           'PARTUUID=11111111-2222-3333-4444-555555555555')
rtc = ('K[   11.241255] <3> ufshcd-qcom 1d84000.ufshc: ufshcd_query_attr: '
       'opcode 0x04 for idn 15 failed, index 0, err = -1')
cmd = [sys.executable, '-I', '-B', 'monitor.py']


def lifecycle(root, mode):
    root = root/mode
    root.mkdir()
    log = root/'acm.log'
    boot, first = pty.openpty()
    master, slave = pty.openpty()
    ports = [os.ttyname(first), os.ttyname(slave)]
    logger.usb_identity = dict(zip(ports, ('18d1:4ee0', '1d6b:0104'))).__getitem__
    logger.candidates = lambda: ports[:1]
    status = []

    def capture():
        status.append(logger.main(['--phase9', '--reconnect', '--log', str(log),
                                   '--cmd-fifo', str(root/'acm.cmd')]))

    def wait_for(text):
        for _ in range(200):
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
    with subprocess.Popen(cmd + [str(root), str(baseline)], cwd=bundle,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as proc:
        try:
            assert proc.stdout.readline().strip() == 'armed'
            assert 'usb=1d6b:0104' in log.read_text()

            def emit(*lines):
                os.write(master, ('\n'.join(lines)+'\n').encode())

            def receive(expected):
                assert select.select([master], [], [], 5)[0], log.read_text()[-400:]
                assert os.read(master, 4096) == (expected+'\n').encode()

            emit("BERLNA-DIAG: KERNEL-OK 7.3.7-berlna-stage1 on 'Motorola Edge (2021)'",
                 thermal, 'BERLNA-DIAG: SHELL-READY ttyGS0 (USB ACM)',
                 'BERLNA-DIAG: DIAG-SUMMARY errors=0 (fixture)')
            receive(monitor.PROBE)
            emit(monitor.PROBE, 'P9BAT Charging', mapping, 'P9END',
                 '~ # === BERLNA kernel watch (since boot) ===')
            emit(*['K[    0.502778] '+msg for msg in monitor.SUPPLIES])
            if mode == 'refusal':
                emit('BERLNA-DIAG: P9-REFUSED stage=readiness')
            elif mode != 'stale':
                emit(*['K[    0.990000] '+msg for msg in EXPECTED], monitor.MARKER)
            receive(monitor.RETURN)
            emit(monitor.RETURN, *([rtc] if mode == 'late' else []))
            if mode == 'truncated':
                os.write(master, rtc.encode())
            elif mode == 'warning':
                emit(warning)
            time.sleep(.12)
        finally:
            os.close(master)
            os.close(slave)
        thread.join(2)
        assert status == [0], status
        result = proc.communicate(timeout=6)[0]
        assert proc.returncode == int(mode != 'good'), result
        expected = {'good': 'console return', 'late': 'storage abort',
                    'refusal': 'invalid evidence', 'stale': 'thermal gap',
                    'warning': 'storage abort', 'truncated': 'abort signal'}
        assert expected[mode] in result, result
    return log.read_text()


def replay(root, data, success=False):
    (root/'acm.log').write_text(data)
    result = subprocess.run(cmd+[str(root), '--replay'], cwd=bundle, capture_output=True, timeout=3)
    assert (result.returncode == 0) == success, result
    assert b'Traceback' not in result.stderr, result.stderr


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    bundle = host
    if len(sys.argv) == 1:
        bundle = root/'monitor'
        bundle.mkdir()
        for name in ('monitor.py', 'phase9_events.py'):
            shutil.copyfile(host/name, bundle/name)
    assert hashlib.sha256((bundle/'phase9_events.py').read_bytes()).hexdigest() == (
        'e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708')
    good = lifecycle(root, 'good')
    replay(root, good, True)
    if shadow:
        for old,new in ((rescue_monitor.NEW,rescue_monitor.OLD),('0:0:0:4/','0:0:0:3/'),
                        ('WP0','WP1'),(monitor.SUPPLIES[1],'missing')):
            assert old in good
            replay(root, good.replace(old,new))
    if len(sys.argv) == 1:
        cmd.remove('-B')
        replay(root, good, True)
        cmd.insert(2, '-B')
    for old, new in [('1d84000', '1d85000'), ('PARTNAME=userdata', 'PARTNAME=other'),
                     ('463615960', '463615959'), ('PARTUUID=', 'BAD='),
                     ('31229952', '31229951'), ('sdb27', 'sdb26'),
                     ('4096 1', '4096 0'), ('27000', '40000'), ('34100', '55000'),
                     ('Charging', 'Discharging'), (EXPECTED[0], 'missing'),
                     ('15989735424', '1'), ('P9END', 'P9END incomplete'),
                     ('# device disappeared', '# lost')]:
        assert old in good
        replay(root, good.replace(old, new))
    line = next(line for line in good.splitlines() if thermal in line)
    replay(root, good.replace(line, line+'\n'+line.replace('1.57', '11.72')))
    replay(root, good.replace(line, line+'\n'+line))
    replay(root, good+'unexpected\n')
    replay(root, good.replace('# phase9 single Linux session\n', ''))
    replay(root, good.replace('~ # ===', '==='), True)
    for mode in ('late', 'refusal', 'stale', 'warning', 'truncated'):
        replay(root, lifecycle(root, mode))
    for extra in (warning, 'K[    1.000000] <6> F2FS-fs mounted',
                  'K[    1.000000] <6> scsi host0: unexpected response',
                  'K[    1.000000] '+monitor.SUPPLIES[0]):
        replay(root, good.replace(monitor.MARKER, extra))
        replay(root, good.replace(line, line+'\n'+line.replace(thermal, extra)))
        end = next(row for row in good.splitlines() if row.endswith(monitor.RETURN))
        replay(root, good.replace(end, end+'\n'+end.split('] ')[0]+'] '+extra))
    os.mkfifo(root/'acm.cmd')
    assert subprocess.run(cmd+[str(root), str(time.monotonic()-21)], cwd=bundle,
                          capture_output=True, timeout=2).returncode != 0
    print('PASS isolated production monitor, ACM logger, PTY return, replay and refusals')
