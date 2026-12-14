#!/usr/bin/env bash
# Fetch every upstream dependency at the exact commit pinned in scripts/sources.lock.
# Checkouts go to $SRC_DIR (default: ../denial-berlna-src), never into this repo.
#
# Usage: scripts/fetch-sources.sh [name...]     (default: kernel + busybox + u-boot + mkbootimg)
#        scripts/fetch-sources.sh --all          (also reference trees: LineageOS, Motorola)
source "$(dirname "$0")/lib.sh"
need git curl sha256sum

mkdir -p "$SRC_DIR"

fetch_git() {
	local name=$1 url sha dest
	url=$(lock_get "$name" url); sha=$(lock_get "$name" sha)
	dest="$SRC_DIR/$name"
	if [[ -d "$dest/.git" ]] && [[ "$(git -C "$dest" rev-parse HEAD)" == "$sha" ]]; then
		log "$name already at $sha"
		return
	fi
	log "fetching $name @ $sha"
	rm -rf "$dest"; mkdir -p "$dest"
	git -C "$dest" init -q
	git -C "$dest" remote add origin "$url"
	# Blob-less for the large reference kernels, full blobs for build trees.
	local filter=()
	[[ "$name" == ref-* ]] && filter=(--filter=blob:none)
	git -C "$dest" fetch -q --depth 1 "${filter[@]}" origin "$sha"
	git -C "$dest" -c advice.detachedHead=false checkout -q FETCH_HEAD
	[[ "$(git -C "$dest" rev-parse HEAD)" == "$sha" ]] || die "$name: SHA mismatch"
}

# Byte-identical mirrors (verified against the pinned SHA-256, 2026-12-13).
declare -A MIRRORS=(
	[busybox]=https://deb.debian.org/debian/pool/main/b/busybox/busybox_1.37.0.orig.tar.bz2
)

fetch_tarball() {
	local name=$1 url sha file
	url=$(lock_get "$name" url); sha=$(lock_get "$name" sha)
	file="$SRC_DIR/dl/$(basename "$url")"
	mkdir -p "$SRC_DIR/dl"
	if [[ ! -f "$file" ]]; then
		# Mirrors are safe: the pinned SHA-256 below is checked whatever the source.
		local m ok=""
		for m in "$url" "${MIRRORS[$name]:-}"; do
			[[ -n "$m" ]] || continue
			log "downloading $m"
			curl -sfL --connect-timeout 30 --max-time 600 --retry 3 --retry-delay 15 --retry-all-errors \
				-o "$file.part" "$m" && { ok=1; break; }
			log "$name: download failed: $m"
		done
		[[ -n "$ok" ]] || die "$name: all downloads failed"
		mv "$file.part" "$file"
	fi
	echo "$sha  $file" | sha256sum -c --quiet - || die "$name: SHA-256 mismatch for $file"
	log "$name verified ($sha)"
}

targets=("$@")
if [[ ${#targets[@]} -eq 0 ]]; then
	targets=(linux-perpetua busybox u-boot mkbootimg)
elif [[ "${targets[0]}" == "--all" ]]; then
	target_list=$(awk '!/^[[:space:]]*#/ && NF>=4 {print $1}' "$LOCK_FILE")
	[[ -n "$target_list" ]] || die "no sources in sources.lock"
	mapfile -t targets <<<"$target_list"
fi

for t in "${targets[@]}"; do
	case "$(lock_get "$t" url)" in
		*.tar.*) fetch_tarball "$t" ;;
		*)       fetch_git "$t" ;;
	esac
done
log "done. Sources in $SRC_DIR"
