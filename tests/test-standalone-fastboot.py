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

split = b"""(bootloader) version-bootloader[0]: Example-
(bootloader) version-bootloader[1]: ABL
(bootloader) ro.build.fingerprint[0]: exam
(bootloader) ro.build.fingerprint[1]: ple
(bootloader) slot-successful:_a: yes
(bootloader) slot-unbootable:_a: no
(bootloader) slot-retry-count:_a: 6
(bootloader) running-bl-slot: _a/_a
"""
parsed = r3.variables(split)
assert parsed['version-bootloader']==old['ro.boot.bootloader']
assert parsed['ro.build.fingerprint']==old['ro.build.fingerprint']
assert [k for k in r3.PROBES if k not in parsed]==list(r3.PROBES[:3])
r3.check_all({**base,**parsed},old)
for bad in (split+split,split.replace(b'[1]',b'[2]'),split+b'version-bootloader: Example-ABL',
            split.replace(b'_a/_a',b'_a/_b'),split+b'slot-successful:a: no',
            split.replace(b'ABL',b'AB'),split.replace(b'[0]',b'[-1]')):
    try:
        r3.check_all({**base,**r3.variables(bad)},old)
    except ValueError:
        continue
    raise AssertionError('accepted malformed or inconsistent ABL evidence')
print('PASS indexed records, slot aliases, conflicting reports and truncation')

# Real saved ABL formatting, all host transports replaced with mock responses.
import shutil
out = script.parents[3]/'denial-berlna-out'
original, = out.glob('private-r3-*/all.log')
saved = r3.r1.props((out/'device-backup/getprop.txt').read_bytes())
for mode,failure in [('r3b',x) for x in ('none','wrong-size','wrong-usb')] + [
        ('r3c',x) for x in ('none','wrong-size','wrong-usb','wrong-slot')]:
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'denial-berlna-out'
        (root/'device-backup').mkdir(parents=True)
        shutil.copyfile(out/'device-backup/getprop.txt',root/'device-backup/getprop.txt')
        (root/'private-r3-test').mkdir()
        shutil.copyfile(original,root/'private-r3-test/all.log')
        calls=[]
        listings=[]
        aggregate=[]
        def reply(args,**kwargs):
            if args==[r3.FB,'devices','-l']:
                assert not listings
                listings.append(True)
                target='wrong' if failure=='wrong-usb' else saved['ro.serialno']
                result=target+' fastboot usb:1-1\n'
            else:
                key=args[-1]
                assert args==[r3.FB,'-s',saved['ro.serialno'],'getvar',key]
                assert listings
                if key=='all':
                    assert mode=='r3c' and not aggregate and not calls
                    aggregate.append(True)
                    raw=original.read_bytes()
                    if failure=='wrong-slot':
                        raw+=b'\n(bootloader) current-slot: b\n'
                    return subprocess.CompletedProcess(args,0,raw)
                assert bool(aggregate)==(mode=='r3c')
                assert key==r3.PROBES[len(calls)] and len(calls)<3
                calls.append(key)
                value='1' if failure=='wrong-size' and len(calls)==2 else probes[key]
                result=key+': '+value+'\n'
            return subprocess.CompletedProcess(args,0,result.encode())
        with (patch.object(r3.subprocess,'run',reply),
              patch.object(r3,'HERE',Path(tmp)/'repo/scripts/host'),
              patch.object(sys,'argv',[str(script),'--owner-approved-'+mode]),
              patch.object(sys,'stdin',io.StringIO())):
            try:
                r3.main()
            except ValueError:
                assert failure!='none'
            else:
                assert failure=='none'
            assert listings and bool(aggregate)==(mode=='r3c' and failure!='wrong-usb')
            assert len(calls)=={'none':3,'wrong-size':2,'wrong-usb':0,'wrong-slot':0}[failure]
            try:
                r3.main()
            except FileExistsError:
                pass
            else:
                raise AssertionError('duplicate attempt')
print('PASS offline R3 capture replay and restricted three-query continuation')
