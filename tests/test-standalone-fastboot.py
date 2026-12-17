"""Offline only. Stub all command execution, including the Android checks."""
import importlib.util
from pathlib import Path
from unittest.mock import patch
import tempfile
import os
import sys
import subprocess
import contextlib
import io

assert __debug__ and sys.flags.isolated
script = Path(__file__).resolve().parents[1]/'scripts/host/standalone-fastboot.py'
spec = importlib.util.spec_from_file_location('r3',script)
r3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r3)
old = {**r3.r1.EXPECTED,**dict.fromkeys(r3.r1.PRIVATE,'example')}
old['ro.boot.bootloader']='Example-ABL'
base = {'product':'berlna','serialno':'example','version-bootloader':'Example-ABL',
        'current-slot':'a','slot-count':'2','securestate':'flashing_unlocked',
        'running-bl-slot':'_a','is-userspace':'no','sku':'XT2141-2'}
probes = dict(zip(r3.PROBES,['yes',hex(100663296),hex(237371371520),'yes','no','7'],strict=True))
one = b'example fastboot usb:1-1\n'


def run(bad=False, change=None, tail='', devices=one, explicit=False, ready=True):
    calls = []
    values = {**base,**({} if explicit else probes),**(change or {})}
    def fake(args,**kw):
        if args==['/usr/bin/adb','devices','-l']:
            data='List of devices attached\nexample device usb:1-1 transport_id:4\n'
        elif args==['/usr/bin/adb','-t','4','shell','-T','getprop']:
            data=''.join(f'[{k}]: [{v}]\n' for k,v in old.items())
        elif args==['/usr/bin/adb','-t','4','shell','-T','dumpsys battery']:
            data='health: 2\nscale: 100\nlevel: 88\ntemperature: 310\n'
        elif args==[r3.FB,'devices','-l']:
            return subprocess.CompletedProcess(args,0,devices)
        else:
            assert args[:-1]==[r3.FB,'-s','example','getvar']
            key=args[-1]
            assert key not in calls and key in ('all',*r3.PROBES)
            calls.append(key)
            if key=='all':
                data=''.join(f'(bootloader) {k}: {v}\r\n' for k,v in values.items())+tail
            else:
                data=f'{key}: {probes[key]}\n'
        return subprocess.CompletedProcess(args,0,data.encode())
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        out=root/'denial-berlna-out'
        (out/'device-backup').mkdir(parents=True)
        (out/'device-backup/getprop.txt').write_text(''.join(f'[{k}]: [{v}]\n' for k,v in old.items()))
        output=io.StringIO()
        with patch.object(r3,'HERE',root/'repo/scripts/host'),patch.object(r3.subprocess,'run',fake), \
                patch.object(sys,'argv',['test','--owner-approved-r3']),patch.object(sys,'stdin',io.StringIO('READY\n')), \
                patch.object(sys.stdin,'isatty',return_value=True),patch.object(r3.select,'select',return_value=([1] if ready else [],[],[])), \
                patch.dict(os.environ,{},clear=True),contextlib.redirect_stdout(output):
            try:
                r3.main()
            except ValueError:
                assert bad
            else:
                assert not bad and calls == ['all',*(r3.PROBES if explicit else ())]
                assert all(p.stat().st_mode & 0o777 == 0o600 for p in out.glob('private-r3-*/*.log'))
            assert 'example' not in output.getvalue() and 'Example-ABL' not in output.getvalue()
            if not ready or devices!=one:
                assert not calls


run()
run(explicit=True)
for key in {**base,**probes}:
    run(True,change={key:'wrong'})
for text in ['FAILED (remote: unavailable)','(bootloader) current-slot: b']:
    run(True,tail=text)
for dev in (b'',one+one,one.replace(b'usb:',b'tcp:'),one.replace(b'example',b'foreign')):
    run(True,devices=dev)
run(True,ready=False)
print('PASS R3 offline lifecycle, exact queries, privacy, mismatch and timeout checks')
