#!/bin/sh
# PID 1 in the disposable virt guest only.
[ "$$" = 1 ] && [ -f /fixture/gate ] || exit 1
set -ex
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mkdir -p /run
if /usr/bin/berlna-kms-test; then exit 1; fi
/usr/lib/berlna/kms-render --selftest
. /usr/lib/berlna/boot-watch
{
	echo 'BERLNA-ADC inherited sid=00 dig=00 avg=00 mux=00 settle=00'
	if [ -f /fixture/gpio ]; then
		echo 'BERLNA-ADC gpio2 type=10 subtype=11 mode=00 pull=04 enable=80'
		echo 'BERLNA-ADC gpio2 verified sid=03 mode=00 pull=05 enable=80'
	else
		echo 'BERLNA-ADC gpio2 type=10 subtype=10 mode=00 pull=05 enable=80'
	fi
	for i in 1 2; do
		for ch in 044 144 146 34b; do
			echo "BERLNA-ADC channel=$ch attempt=$i status=01 raw=7200"
		done
		echo 'BERLNA-ADC post-charge sid=03 dig=18 avg=00 mux=4b settle=02'
	done
} | awk '{print "6," NR ",100,-;" $0}' | kwatch_filter
cd /fixture
touch /run/usb-ready
mkdir -p sys/bus/platform/drivers/msm_dsi/ae94000.dsi sys/bus/platform/drivers/qcom-refgen-regulator/88e7000.regulator
r=sys/class/regulator/regulator.1
d=sys/class/drm/card1-DSI-1
mkdir -p "$r" "$d"
echo refgen > "$r/name"
echo enabled > "$r/state"
echo 2 > "$r/num_users"
echo connected > "$d/status"
echo '0 msm-kmsdrmfb' > fb
for zone in pm7325 xo quiet sdm-skin chg-skin; do
	z=sys/class/thermal/thermal_zone$zone
	mkdir -p "$z"
	echo "$zone-thermal" > "$z/type"
	echo enabled > "$z/mode"
	echo 37000 > "$z/temp"
done
for i in 1 2; do
	echo "BERLNA-DIAG: THERM up=$(cut -d" " -f1 /proc/uptime) pm7325-thermal=37000 xo-thermal=32000 quiet-thermal=30000 sdm-skin-thermal=33000 chg-skin-thermal=31000 cdev=0"
done > /run/markers
reject() {
	if echo "${2-KMS-ONCE}" | ./gate > result 2>&1; then exit 1; fi
	cat result
	grep -q "KMS-REFUSED $1" result
	rmdir /run/kms-attempt
}
reject 'no confirmation' cancel
if [ -f gpio ]; then
	cp /run/kwatch baseline
	for mutation in '/gpio2 verified/d' '/gpio2 verified/p' '/gpio2 verified/s/pull=05/pull=04/' \
		'/gpio2 type/s/subtype=11/subtype=10/' '/gpio2 type/s/pull=04/pull=05/' \
		'/channel=34b attempt=1/s/7200/3349/' '/channel=34b attempt=2/s/7200/5510/' \
		'/channel=34b/s/7200/11089/' '/channel=34b/s/status=01/status=00/'; do
		sed "$mutation" baseline >/run/kwatch
		reject evidence
	done
	cp baseline /run/kwatch
	echo 'BERLNA-ADC gpio2 unavailable rc=-5' >>/run/kwatch
	reject evidence
	sed '/channel=34b attempt=1/s/7200/5511/; /channel=34b attempt=2/s/7200/11088/' baseline >/run/kwatch
	reject 'no confirmation' cancel
	mv baseline /run/kwatch
fi
if [ -f adsp ]; then
	# P8-1T-ADSP is evidence-only: even a verified owner change with in-range
	# later codes cannot admit KMS while the boot history holds hot rows.
	cp /run/kwatch baseline
	{
		echo 'BERLNA-ADC gpio2 changed type=10 subtype=11 mode=00 pull=05 enable=80 raw=3197'
		echo 'BERLNA-ADC gpio2 after-change raw=7150'
		echo 'BERLNA-ADC gpio2 after-change raw=7200'
	} | awk '{print "6," NR+100 ",200,-;" $0}' | kwatch_filter
	cp /run/markers hot
	sed -i '1s/31000/59170/' /run/markers
	reject evidence
	mv hot /run/markers
	echo 'BERLNA-ADC gpio2 watch stopped rc=limit' >>/run/kwatch
	reject evidence
	mv baseline /run/kwatch
fi
cp /run/markers /run/good
sed -i "s/up=[0-9.]* /up=999999.00 /" /run/markers
reject evidence
mv /run/good /run/markers
mv /run/kwatch /run/save
reject evidence
mv /run/save /run/kwatch
mv "$z/temp" temp
reject evidence
mv temp "$z/temp"
echo 40961 > "$z/temp"
reject evidence
echo ERR > "$z/temp"
reject evidence
echo 40960 > "$z/temp"
echo disabled > "$z/mode"
reject evidence
echo enabled > "$z/mode"
sed -i '1s/31000/59584/' /run/markers
reject evidence
sed -i '1s/59584/31000/' /run/markers
sed -i 's/dig=18/dig=00/' /run/kwatch
reject evidence
sed -i 's/dig=00 avg=00 mux=4b/dig=18 avg=00 mux=4b/' /run/kwatch
echo disconnected > "$d/status"
reject evidence
echo connected > "$d/status"
[ ! -e started ]
touch fault
reject 'thermal fault during test'
rm fault
echo 31000 > "$z/temp"
echo KMS-ONCE | ./gate
reject 'one attempt'
echo ADC-GUEST-PASS
/bin/busybox poweroff -f
