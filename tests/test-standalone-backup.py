"""No ADB executable or device required. Fake transport and bounded pipes only."""
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from contextlib import contextmanager

repo = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('capture',repo/'scripts/host/standalone-backup.py')
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


@contextmanager
def refuse():
    try:
        yield
    except (ValueError, OSError, KeyError):
        return
    raise AssertionError('accepted invalid input')


assert sys.flags.isolated and __debug__
one = b'List of devices attached\nexample device usb:7 product:berlna transport_id:42\n'
assert b.transport(one,'example')[1:3] == ['-t','42']
for sample in (one+one,one.replace(b'usb:',b'wireless:'),one.replace(b'device usb:',b'offline usb:'),
               one.replace(b'example',b'unknown'),one.replace(b':42',b':oops')):
    with refuse():
        b.transport(sample,'example')
good = dict(b.EXPECTED, **dict.fromkeys(b.PRIVATE, 'example'))
b.identity(good,good,'example')
for field in good:
    with refuse():
        b.identity(good,{**good,field:'bad'},'example')
battery = b'health: 2\nlevel: 92\nscale: 100\ntemperature: 308\n'
b.battery(battery)
for invalid in (b'  (UPDATES STOPPED -- use reset to restart)\n', b'simulated\n', b'level: 40\n'):
    with refuse():
        b.battery(invalid+battery)
for old,new in ((b'92',b'60'),(b'308',b'400'),(b'100',b'90'),(b'health: 2',b'health: 3')):
    with refuse():
        b.battery(battery.replace(old,new))
backup = repo.parent/'denial-berlna-out/device-backup'
inventory = b.plan(b.pinned(backup/'partitions.txt',b.REFERENCE))
assert 'userdata' not in b.NAMES and len(inventory)==23
with tempfile.TemporaryDirectory() as tmp:
    w = Path(tmp)
    content = b'fixture'
    def pipe(data):
        return [sys.executable,'-I','-c',f'import sys;sys.stdout.buffer.write({data!r})']
    for n in (6,8):
        with refuse():
            b.receive(pipe(content),w/str(n),n,lambda:None)
    with refuse():
        b.receive(pipe(content),w/'6',7,lambda:None)
    assert b.receive(pipe(content),w/'good',7,lambda:None) == hashlib.sha256(content).hexdigest()
    def fake(args):
        if 'devices' in args:
            return one
        assert args[:5] == ['/usr/bin/adb','-t','42','shell','-T']
        return {'getprop':''.join(f'[{k}]: [{v}]\n' for k,v in good.items()).encode(),
                'dumpsys battery':battery, "su -c 'id -u'":b'0\n'}[args[-1]]
    receive = b.receive
    def stream(args, path, size, safety, **kw):
        cmd = args[-1]
        assert cmd.startswith("su -c 'test -b /dev/block/sda1 && ") and 'userdata' not in cmd
        data = content if '&& cat ' in cmd else hashlib.sha256(content).hexdigest().encode()+b'  /dev/block/sda1\n'
        return receive(pipe(data),path,size,safety,**kw)
    with patch.object(b,'command',fake),patch.object(b,'receive',stream),patch.dict(b.os.environ,{},clear=True):
        b.capture(w, good, [('hw','/dev/block/sda1',7)])
    clock = [0.]
    def late(*args, **kwargs):
        result = stream(*args, **kwargs)
        if args[1].suffix == '.check':
            clock[0] = 1810.
        return result
    with patch.object(b,'command',fake),patch.object(b,'receive',late),patch.dict(b.os.environ,{},clear=True), \
            patch.object(b.time,'monotonic',lambda:clock[0]),refuse():
        b.capture(w,good,[('hw','/dev/block/sda1',7)])
    assert len(list(w.glob('private-recovery-*/INCOMPLETE'))) == 1
    assert len(list(w.glob('private-recovery-*/SHA256SUMS'))) == 1
print('PASS offline identity, USB, battery, bounds, exclusive files and independent checksums')
