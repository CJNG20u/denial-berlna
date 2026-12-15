#!/usr/bin/env bash
# Privacy and redistribution scanner for tracked (or staged) files.
#
#   tests/privacy-scan.sh            scan all tracked files
#   tests/privacy-scan.sh --staged   scan the staged versions (run before commit)
#
# Optional: list private identifiers (device serial, IMEI, Wi-Fi/BT MAC, …),
# one per line, in a file OUTSIDE the repo and point PRIVATE_IDS_FILE at it
# (default: ~/.config/denial-berlna/private-identifiers). Its contents are
# never printed.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
MODE=${1:-}
PRIVATE_IDS_FILE=${PRIVATE_IDS_FILE:-$HOME/.config/denial-berlna/private-identifiers}
fail=0
bad() { echo "FAIL  $*"; fail=1; }

list_file=$(mktemp) || exit 1
trap 'rm -f "$list_file"' EXIT
if [[ "$MODE" == "--staged" ]]; then
	git diff --cached --name-only --diff-filter=ACMR -z > "$list_file" || exit 1
	show() { git show ":$1"; }
else
	git ls-files -z > "$list_file" || exit 1
	show() { cat -- "$1"; }
fi
mapfile -d '' -t files < "$list_file" || exit 1

luhn_ok() { # 15-digit IMEI check digit
	local n=$1 sum=0 i d
	for ((i=0; i<${#n}; i++)); do
		d=${n:$((${#n}-1-i)):1}
		if ((i % 2 == 1)); then d=$((d*2)); ((d>9)) && d=$((d-9)); fi
		sum=$((sum+d))
	done
	((sum % 10 == 0))
}

for f in "${files[@]}"; do
	[[ "$f" == tests/privacy-scan.sh ]] && continue

	# Binary / firmware / image content by magic or extension
	if [[ "$f" =~ \.(img|bin|mbn|mdt|b[0-9][0-9]|elf|dtb|dtbo|ko|zip|gz|lz4|xz|zst|cpio|tar|apk|so)$ ]]; then
		bad "$f: binary/firmware file type"; continue
	fi
	# Consume the input after reading its prefix so Git never gets SIGPIPE.
	head=$(show "$f" | { head -c 16; cat >/dev/null; } | od -An -tx1 | tr -d ' \n') \
		|| { bad "$f: could not read file header"; continue; }
	case "$head" in
		7f454c46*) bad "$f: ELF binary" ;;
		414e44524f494421*) bad "$f: Android boot image (ANDROID!)" ;;
		564e4452424f4f54*) bad "$f: vendor_boot image (VNDRBOOT)" ;;
		d00dfeed*) bad "$f: flattened device tree blob" ;;
		1f8b*|28b52ffd*|fd377a58*) bad "$f: compressed archive" ;;
	esac
	size=$(show "$f" | wc -c) || { bad "$f: could not measure file"; continue; }
	((size > 1048576)) && bad "$f: larger than 1 MiB ($size bytes)"

	content=$(show "$f" 2>/dev/null) || { bad "$f: could not scan file contents"; continue; }

	# IMEI-like numbers (15 digits passing Luhn). Whole hex digests (SHA-1 to
	# SHA-512, 40-128 hex characters) are blanked first: a digit run inside a
	# hash is not an identifier. Every standalone number is still checked.
	while read -r n; do
		[[ -n "$n" ]] && luhn_ok "$n" && bad "$f: IMEI-like number (Luhn-valid 15 digits)"
	done < <(sed -E 's/(^|[^0-9a-fA-F])[0-9a-fA-F]{40,128}([^0-9a-fA-F]|$)/\1 \2/g' <<<"$content" |
		grep -oE '(^|[^0-9])[0-9]{15}([^0-9]|$)' | tr -dc '0-9\n')
	# MAC addresses (ignore all-zero / broadcast placeholders)
	grep -oiE '\b([0-9a-f]{2}:){5}[0-9a-f]{2}\b' <<<"$content" \
		| grep -viE '^(00:){5}00$|^(ff:){5}ff$' | grep . >/dev/null && bad "$f: MAC address"
	grep -qE 'BEGIN [A-Z ]*PRIVATE KEY|ghp_[A-Za-z0-9]{30,}|github_pat_|AKIA[0-9A-Z]{16}' <<<"$content" && bad "$f: credential/key material"
	# /home/denial/ is the RAM image's own diagnostic account (sysusers), not a host path.
	grep -oE '/home/[a-z_][a-z0-9_-]*/' <<<"$content" | grep -vqx '/home/denial/' && bad "$f: absolute home path"
	grep -qiE '\b(serialno|ro\.serialno|androidboot\.serialno)\]?: ?\[?[A-Z0-9]{8,}' <<<"$content" && bad "$f: device serial in getprop format"
	grep -qE '^\[[a-z0-9._-]+\]: \[' <<<"$content" && [[ $(grep -cE '^\[[a-z0-9._-]+\]: \[' <<<"$content") -gt 20 ]] \
		&& bad "$f: looks like a raw getprop dump"

	if [[ -r "$PRIVATE_IDS_FILE" ]]; then
		while IFS= read -r id; do
			[[ -z "$id" || "$id" == \#* ]] && continue
			grep -qiF -- "$id" <<<"$content" && bad "$f: contains a private identifier from \$PRIVATE_IDS_FILE (${#id} chars)"
		done < "$PRIVATE_IDS_FILE"
	fi
done

if ((fail)); then echo "privacy-scan: FAILED"; else echo "privacy-scan: clean (${#files[@]} files)"; fi
exit $fail
