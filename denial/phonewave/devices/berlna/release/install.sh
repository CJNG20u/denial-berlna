#!/usr/bin/env bash
# Denial for the Motorola edge 2021 (berlna): the installer.
# Run it from this folder with the phone connected by USB, twice:
#   1. phone in Motorola's bootloader  -> puts Denial's boot image on the phone
#   2. phone in Denial's install mode  -> writes the system (erases the phone)
# Needs fastboot (Google's platform-tools). Nothing here is sent anywhere.
set -u
cd "$(dirname "$0")" || exit 1

# Motorola builds this release accepts: T1RM33.1-110-17-8-2 is the one it was
# tested on; T1RMS33.1-110-17-12's firmware is what the boot image checks for.
FIRMWARE="T1RM33.1-110-17-8-2 T1RMS33.1-110-17-12"
PIECES="userdata-000.bin userdata-001.bin userdata-002.bin userdata-003.bin userdata-004.bin userdata-005.bin"

die()  { printf '\n*** %s\n' "$*" >&2; exit 1; }
step() { printf '\n==> %s\n' "$*"; }
ask()  { local a; printf '%s ' "$1"; read -r a; [ "$a" = "$2" ] || die "Stopped: nothing was changed."; }

# fastboot: $FASTBOOT, ./platform-tools/fastboot, or the one on PATH.
if [ -n "${FASTBOOT:-}" ]; then fb=$FASTBOOT
elif [ -x ./platform-tools/fastboot ]; then fb=./platform-tools/fastboot
elif command -v fastboot >/dev/null 2>&1; then fb=fastboot
else die "fastboot not found. Download Google's platform-tools
    https://developer.android.com/tools/releases/platform-tools
and unzip it into this folder (so ./platform-tools/fastboot exists)."
fi
getv() { $fb getvar "$1" 2>&1 | sed -n "s/^$1: //p" | head -n1 | tr -d '\r'; }
# Motorola splits long values over "(bootloader) NAME[0]: ...", "[1]: ...",
# then answers "NAME: Done": join the parts, else take the plain answer.
getlong() {
	local parts
	parts=$($fb getvar "$1" 2>&1 | tr -d '\r' | sed -n "s/^(bootloader) $1\[[0-9]*\]: //p" | tr -d '\n')
	[ -n "$parts" ] && echo "$parts" || getv "$1"
}

step "Checking the files"
if command -v sha256sum >/dev/null 2>&1; then sha256sum -c --quiet SHA256SUMS
else shasum -a 256 -c --quiet SHA256SUMS; fi || die "A file is damaged or missing: download it again."
for f in boot.img $PIECES; do
	grep -q "  $f\$" SHA256SUMS || die "$f is not in SHA256SUMS: download the release again."
done
[ "$(ls userdata-*.bin | wc -l | tr -d ' ')" = 6 ] || die "This folder must hold exactly the 6 files userdata-000.bin to userdata-005.bin."
echo "All files OK."

step "Looking for the phone"
n=$($fb devices 2>/dev/null | grep -c 'fastboot$')
[ "$n" = 1 ] || die "Found $n phones in fastboot mode; connect exactly one.
    Step 1 (Motorola's bootloader): turn the phone off, hold Volume Down +
    Power until the bootloader appears, plug in USB.
    Step 2 (install mode): if the phone started normally, turn it off, then
    HOLD Volume Up and while holding it press Power; let go of Power at the
    Motorola logo, keep holding Volume Up about 20 seconds. If you just did
    that, wait 30 seconds and run this again."
product=$(getv product)

case $product in
berlna)
	step "Phone found in Motorola's bootloader"
	# Motorola answers securestate (flashing_unlocked), others unlocked (yes).
	lock="$(getv unlocked) $(getv securestate)"
	case $lock in
	*yes*|*flashing_unlocked*) echo "Bootloader unlocked: OK." ;;
	*) die "The bootloader is locked (fastboot says '${lock# }'). Unlock it first
    (Motorola's unlock page), then try again." ;;
	esac
	slot=$(getv current-slot)
	[ "$slot" = a ] || [ "$slot" = b ] || die "Could not read the active slot."
	fp=$(getlong ro.build.fingerprint)
	ok=
	for b in $FIRMWARE; do case $fp in */"$b"/*) ok=$b ;; esac; done
	[ -n "$ok" ] || die "This phone's Motorola build is '${fp:-unknown}'.
    This release supports only these builds: $FIRMWARE.
    Denial uses the phone's own Motorola firmware; with another build it may
    not start. Ask in the project's issues before trying another build."
	echo "Motorola build $ok: OK."
	echo
	echo "This replaces the boot image on slot $slot with Denial's. Android will no"
	echo "longer start from this slot (the next step erases it anyway)."
	ask "Type YES to continue:" YES
	step "Writing Denial's boot image"
	out=$($fb flash "boot_$slot" boot.img 2>&1); rc=$?
	# Newer fastboot first tries to read "super", which Motorola's bootloader
	# does not support; harmless, so not shown.
	echo "$out" | grep -v -e '^Fetching super' -e '^Failed to fetch first'
	if [ $rc -ne 0 ] || ! echo "$out" | grep -q "^Writing 'boot_$slot' .*OKAY"; then
		die "Writing the boot image failed. The phone is still in Motorola's
    bootloader and Android is untouched apart from this slot's boot image.
    Do not continue; ask for help with the output above."
	fi
	$fb reboot >/dev/null 2>&1 || die "The boot image is written, but the restart was not confirmed.
    Restart the phone yourself (hold Power), then wait for install mode."
	echo
	echo "Step 1 done. The phone is restarting now."
	echo
	echo "  The phone will start up NORMALLY (Android, or Denial if it already"
	echo "  had it). That is expected, nothing went wrong. Now:"
	echo
	echo "   1. Turn the phone OFF."
	echo "   2. Press and HOLD Volume Up, and while holding it press Power."
	echo "   3. Let go of Power when the Motorola logo appears, but keep"
	echo "      holding Volume Up about 20 more seconds."
	echo "   4. The phone is now in install mode. There is no menu: the screen"
	echo "      stays dark or on the logo. Keep it plugged in."
	echo "   5. Run ./install.sh again."
	;;
"Motorola Edge (2021)")
	step "Phone found in Denial's install mode"
	[ "$(getv denial-install)" = yes ] || die "This is not Denial's install mode."
	echo "Slot: $(getv current-slot)"
	echo
	echo "This ERASES EVERYTHING on the phone (apps, photos, messages, Android)"
	echo "and installs Denial. Back up anything you want to keep first."
	ask "Type ERASE to install:" ERASE
	total=6
	i=0
	for p in $PIECES; do
		i=$((i + 1))
		step "Writing the system, part $i of $total (about a minute each)"
		out=$($fb flash userdata "$p" 2>&1); rc=$?
		echo "$out" | grep -v -e '^Warning: skip copying' -e '^Fetching super' -e '^Failed to fetch first'
		if [ $rc -ne 0 ] || ! echo "$out" | grep -q "^Writing 'userdata' .*OKAY"; then
			die "Part $i failed. The system is only partly written.
    Do NOT restart or unplug the phone: it is still in install mode.
    Ask for help with the output above before doing anything else."
		fi
	done
	step "Restarting into Denial"
	$fb reboot >/dev/null 2>&1 || die "All 6 parts are written, but the restart was not confirmed.
    If the phone does not start Denial's setup within 2 minutes, hold Power
    to restart it."
	echo
	echo "Installed. The phone starts Denial's setup: choose your name, PIN and"
	echo "fingerprint, and connect to Wi-Fi. A few minutes after your first login"
	echo "(online), the lock screen gets its flashlight and camera shortcuts."
	;;
*)
	die "This does not look like a Motorola edge 2021 (product '${product:-none}')."
	;;
esac
