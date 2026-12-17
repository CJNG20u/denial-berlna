"""Offline R1 recheck. Never print private paths, identifiers, or partition digests."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'firmware')]
import avb_verify as avb
from phase9_target import pinned, require, REFERENCE
from check_backup import check_backup
from importlib.util import spec_from_file_location, module_from_spec

spec = spec_from_file_location('r1', HERE/'standalone-backup.py')
r1 = module_from_spec(spec)
spec.loader.exec_module(r1)
PARTS = {'system','system_ext','product','vendor'}


def private(path, directory=False):
    s = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(s.st_mode) and s.st_uid == os.getuid() and
            stat.S_IMODE(s.st_mode) == (0o700 if directory else 0o600)
            and (directory or s.st_nlink == 1), 'unsafe file')


def inventory(directory, reference):
    private(directory, True)
    private(directory/'SHA256SUMS')
    manifest = []
    for label,node,size in r1.plan(reference):
        image = directory/(label+'.img')
        evidence = directory/(label+'.check')
        private(image)
        private(evidence)
        require(image.stat().st_size == size and evidence.stat().st_size == 67+len(node), 'size')
        with image.open('rb') as f:
            digest = hashlib.file_digest(f,'sha256').hexdigest()
        require(evidence.read_bytes() == f'{digest}  {node}\n'.encode(), 'device evidence')
        manifest.append(f'{digest}  {image.name}\n')
    expected = {'SHA256SUMS'} | {label+suffix for label in r1.NAMES for suffix in ('.img','.check')}
    require({p.name for p in directory.iterdir()} == expected, 'unexpected or incomplete inventory')
    require((directory/'SHA256SUMS').read_bytes() == ''.join(manifest).encode(), 'manifest')
    print('PASS private modes,', len(manifest), 'image sizes and hashes, phone records and manifest')


def descriptors(backup):
    pinned(backup/'SHA256SUMS.images',
           'e45283154252b8f78c3aaeb04b82f76ab10114168d81b9161056993051ab4f64')
    check_backup(backup)
    api = runpy.run_path('/usr/bin/avbtool')
    digest = hashlib.sha256()
    trees = {}
    for file in ('vbmeta_a.img','vbmeta_system_a.img'):
        blob = (backup/'images'/file).read_bytes()
        v = avb.parse_vbmeta(blob)
        require(avb.check_signature(v)[:2] == (True, True) and not v['flags'], 'signed metadata')
        digest.update(blob[:v['size']])
        if file == 'vbmeta_a.img':
            chain, = [d for d in avb.descriptors(v['desc']) if d[:2] == ('chain','vbmeta_system')]
        else:
            require(chain[4] == v['pk'], 'chain key')
        for item in api['parse_descriptors'](v['desc']):
            if isinstance(item, api['AvbHashtreeDescriptor']):
                name = item.partition_name
                require(name in PARTS and name not in trees and len(item.root_digest) == 32 and
                        item.hash_algorithm == 'sha256' and item.tree_size and not item.flags, 'tree')
                trees[name] = item
    props = r1.props((backup/'getprop.txt').read_bytes())
    require(digest.hexdigest() == props['ro.boot.vbmeta.digest'] and trees.keys() == PARTS, 'active chain')
    return trees


def verify(directory, backup):
    trees = descriptors(backup)
    inventory(directory,pinned(backup/'partitions.txt',REFERENCE))
    for name,tree in trees.items():
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(['/usr/bin/lpunpack','--slot=0','--partition='+name+'_a',
                                     directory/'super.img',tmp], capture_output=True, timeout=240)
            require(result.returncode == 0,'logical partition extraction')
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                ok = tree.verify(tmp,'_a.img',{},None,False)
            require(ok, 'tree mismatch')
        print('PASS signed root digest and stored hash tree',name+'_a')


if __name__ == '__main__':
    os.umask(0o077)
    try:
        verify(Path(sys.argv[1]),HERE.parents[2]/'denial-berlna-out/device-backup')
    except Exception as exc:
        sys.exit('STOP offline R1 verification failed ('+type(exc).__name__+')')
