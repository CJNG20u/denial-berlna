#!/usr/bin/env bash
# Host-only. Replace absolute paths in a temporary copy, including CPU controls.
set -euo pipefail
cd "$(dirname "$0")/.."
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
overlay=denial/berlna-display-only
units=$overlay/etc/systemd/system
grep -qx 'BindsTo=berlna-session-guard.service' "$units/denial.service.d/thermal.conf"
grep -qx 'After=berlna-session-guard.service' "$units/denial.service.d/thermal.conf"
grep -qx 'Restart=no' "$units/denial.service.d/thermal.conf"
grep -qx 'Type=notify' "$units/berlna-session-guard.service"
grep -qx 'WatchdogSec=6s' "$units/berlna-session-guard.service"
sed 's|/sys/|./sys/|g;s|/dev/kmsg|./kmsg|g;s|/proc/|./proc/|g' "$overlay/usr/lib/berlna/session-guard" >"$d/guard"
cd "$d"
mkdir -p proc sys/class/thermal
cat >systemd-notify <<'SH'
#!/bin/bash
echo "$1" >>notifications
if [[ $1 == --ready ]]; then
	case "$fault" in
		missing) rm sys/class/thermal/thermal_zone3/temp ;;
		disabled) echo disabled >sys/class/thermal/thermal_zone1/mode ;;
		hot) echo 45000 >sys/class/thermal/thermal_zone3/temp ;;
		critical) echo 60000 >sys/class/thermal/thermal_zone3/temp ;;
		error) echo ERR >sys/class/thermal/thermal_zone0/temp ;;
		alarm) echo 80000 >sys/class/thermal/thermal_zone4/temp ;;
		healthy) echo 44999 >sys/class/thermal/thermal_zone3/temp ;;
		notify) exit 1 ;;
	esac
else
	exit 1
fi
SH
chmod +x systemd-notify
printf '#!/bin/bash\nexit 0\n' >sleep
chmod +x sleep
run_case() {
	local fault=$1 reason=$2 ready=$3 i=0 type z rc=0
	: >notifications
	echo 'MemAvailable: 1000000 kB' >proc/meminfo
	for type in xo quiet sdm-skin chg-skin pm7325; do
		z=sys/class/thermal/thermal_zone$i
		mkdir -p "$z"
		echo "$type-thermal" >"$z/type"
		echo enabled >"$z/mode"
		echo 37000 >"$z/temp"
		i=$((i+1))
	done
	z=sys/class/thermal/thermal_zone3
	case "$fault" in
		absent) rm -r "$z" ;;
		duplicate) echo quiet-thermal >"$z/type" ;;
		unknown) echo other >"$z/type" ;;
		cold) echo 10239 >"$z/temp" ;;
		entry) echo 40961 >"$z/temp" ;;
		eighth) echo 59584 >"$z/temp" ;;
		healthy) echo 40960 >"$z/temp" ;;
		memory) echo 'MemAvailable: 524287 kB' >proc/meminfo ;;
	esac
	env -i PATH="$d:/usr/bin:/bin" fault="$fault" timeout 3 bash guard >log 2>&1 || rc=$?
	[[ $rc == 1 && $(grep -cx -- --ready notifications || :) == "$ready" ]] &&
		grep -Fq "STOP $reason" log || { cat log; echo "FAIL $fault"; exit 1; }
	echo "PASS $fault"
}
run_case absent 'missing chg-skin' 0
run_case duplicate 'duplicate quiet' 0
run_case unknown 'unexpected zone' 0
run_case cold 'chg-skin-thermal unsafe' 0
run_case entry 'chg-skin-thermal entry' 0
run_case eighth 'chg-skin-thermal unsafe 59584' 0
run_case memory 'memory floor' 0
run_case notify 'readiness notification' 1
run_case missing 'chg-skin-thermal invalid' 1
run_case disabled 'quiet-thermal disabled' 1
run_case error 'xo-thermal invalid' 1
run_case alarm 'pm7325-thermal alarm' 1
run_case hot 'chg-skin-thermal unsafe 45000' 1
run_case critical 'chg-skin-thermal unsafe 60000' 1
run_case healthy 'watchdog notification' 1
grep -qx 'WATCHDOG=1' notifications
