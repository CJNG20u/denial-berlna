#!/usr/bin/env bash
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp tools/kms-test/admit-adc "$work/gate"
if [[ ${1:-} == --gpio2 ]]; then
	patch -s --batch --fuzz=0 "$work/gate" <tools/kms-test/admit-gpio.patch
fi
for n in a b; do scripts/host/phase8-adc-initramfs.sh "$work/$n" "$@"; done
diff -qr "$work/a" "$work/b"
python3 -I - "$work/gate" "$OUT_DIR"/phase8-initramfs/display-r4/*.cpio.gz "$work"/a/*.gz <<'PY'
import gzip,sys,re,pathlib
def files(path):
    data=gzip.open(path).read()
    result={}
    pos=0
    while True:
        assert data[pos:pos+6]==b'070701'
        h=[int(data[pos+i:pos+i+8],16) for i in range(6,110,8)]
        pos+=110
        name=data[pos:pos+h[11]-1].decode()
        if name=='TRAILER!!!':
            return result
        pos=(pos+h[11]+3)&~3
        assert name not in result
        result[name]=(h[1:5],h[9:11],data[pos:pos+h[6]])
        pos=(pos+h[6]+3)&~3
a,b=map(files,sys.argv[2:])
old='usr/bin/berlna-kms-test'
assert b.pop('usr/lib/berlna/kms-render')==a[old]
assert b.pop(old)==(a[old][0],a[old][1],pathlib.Path(sys.argv[1]).read_bytes())
a.pop(old)
assert a==b
src=pathlib.Path('kernel/phase8/berlna-adc-diag.h').read_text()
assert re.findall(r'spmi_ext_register_readl\(target, (0x\w+)',src)==['0x8904','0x8940','0x8942','0x8946']
assert src.count('adc5_read(adc,')==2 and not re.search(r"\w+write\w*\(",src) and 'target->usid = 3;' in src
PY
mkdir "$work/fixture"
if [[ ${1:-} == --gpio2 ]]; then touch "$work/fixture/gpio"; fi
sed 's|/sys/|/fixture/sys/|g;s|/proc/fb|/fixture/fb|g;s|-c /dev/dri/card1|-c /dev/null|;s|$(tty)|/dev/ttyGS0|;s|/usr/lib/berlna/kms-render|/fixture/render|' "$work/gate" >"$work/fixture/gate"
cat >"$work/fixture/render" <<'MOCK'
#!/bin/sh
[ "$*" = "--card /dev/dri/card1 --seconds 20 --frames 300" ] || exit 2
touch started
if [ -f fault ]; then
	echo 45000 >sys/class/thermal/thermal_zonechg-skin/temp
	exec sleep 8
fi
exit 0
MOCK
install -m755 tests/phase8-adc-guest.sh "$work/probe"
cd "$work"
chmod +x fixture/*
(zcat a/*.gz; find probe fixture | cpio --quiet -o -H newc) | gzip -n >test.gz
timeout 60 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1024 -nographic -no-reboot -nic none \
	-kernel "$OUT_DIR/phase7-emu-kernel/Image" -initrd test.gz -append 'console=ttyAMA0 rdinit=/probe panic=-1 quiet' >log 2>&1 || { tail -30 log; exit 1; }
grep -q '^ADC-GUEST-PASS' log || { tail -30 log; exit 1; }
echo 'PASS archive parity, diagnostic scope, ARM64 renderer selftest and guest admission'
