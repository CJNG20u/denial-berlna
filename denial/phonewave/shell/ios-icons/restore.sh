#!/bin/sh
# Put the iOS-style app icons on the phone, for example after a wipe.
# Usage: ./restore.sh [phone-address]    (default 10.77.71.2, the USB link)
# Needs root SSH to the phone with ~/.ssh/denial-berlna_ed25519.
# Only adds files to the desktop user's own icon folder; see README.md to undo.
set -eu
cd "$(dirname "$0")"
phone=${1:-10.77.71.2}
# A wiped phone has a new host key: accept it for this one connection only.
known=$(mktemp)
trap 'rm -f "$known"' EXIT
tar -C icons -cf - . | ssh -i "$HOME/.ssh/denial-berlna_ed25519" \
	-o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=8 \
	-o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$known" \
	"root@$phone" '
set -eu
user=$(getent passwd 1000 | cut -d: -f1)
home=$(getent passwd 1000 | cut -d: -f6)
# The home is encrypted until the first unlock.
[ -d "$home/.local/share" ] || { echo "Unlock the phone first, then run this again." >&2; exit 1; }
dir=$home/.local/share/icons/hicolor/scalable/apps
runuser -u "$user" -- mkdir -p "$dir"
runuser -u "$user" -- tar --no-same-owner --no-overwrite-dir -C "$dir" -xf -
# The desktop reads icons again when the list of apps changes.
apps=$home/.local/share/applications
runuser -u "$user" -- mkdir -p "$apps"
tmp=$apps/ios-icons-refresh.desktop
printf "[Desktop Entry]\nType=Application\nName=refresh\nExec=true\nNoDisplay=true\n" |
	runuser -u "$user" -- tee "$tmp" >/dev/null
sleep 2
rm -f "$tmp"
echo "$(ls "$dir" | wc -l) icons are in $dir"
'
echo "Done. Restart the phone if the old icons still show."
