# Shared BusyBox check for the build and the extracted initramfs.
# Call after sourcing lib.sh. The listing comes from the actual ELF.
busybox_applets() {
	local elf=$1 header segments dynamic emulator path name
	local forbidden='mkfs.ext2|mke2fs|mkdosfs|mkfs.vfat|fdisk|flash_eraseall|flashcp|nandwrite|blkdiscard|mkswap|hwclock|telnetd|ftpd|tftpd|inetd|rdate|ntpd'
	local -a runner=()
	need readelf
	header=$(readelf -h "$elf") || die "cannot read BusyBox ELF header"
	segments=$(readelf -lW "$elf") || die "cannot read BusyBox program headers"
	dynamic=$(readelf -dW "$elf") || die "cannot read BusyBox dynamic section"
	[[ "$header" =~ Machine:[[:space:]]+AArch64 ]] || die "busybox is not an AArch64 binary"
	[[ "$segments" != *INTERP* && "$dynamic" != *'(NEEDED)'* ]] || die "busybox is not static"

	if [[ $(uname -m) != aarch64 ]]; then
		if command -v qemu-aarch64 >/dev/null; then
			emulator=qemu-aarch64
		else
			emulator=qemu-aarch64-static
		fi
		need "$emulator"
		runner=("$emulator")
	fi

	local listing
	listing=$("${runner[@]}" "$elf" --list-full) || die "cannot enumerate compiled BusyBox applets"
	[[ -n "$listing" ]] || die "compiled BusyBox applet list is empty"
	local -A paths=() names=()
	while IFS= read -r path; do
		name=${path##*/}
		case "${path%/*}" in
			linuxrc|bin|sbin|usr/bin|usr/sbin) ;;
			*) die "unexpected BusyBox applet path '$path'" ;;
		esac
		[[ "${path%/*}" != linuxrc || "$path" == linuxrc ]] || die "unexpected BusyBox applet path '$path'"
		[[ "$name" =~ ^[a-zA-Z0-9_.+-]+$ || "$name" == '[' || "$name" == '[[' ]] \
			|| die "invalid BusyBox applet name '$name'"
		[[ "$name" != . && "$name" != .. && -z "${paths[$path]:-}" ]] || die "invalid or duplicate applet path '$path'"
		[[ ! "$name" =~ ^($forbidden)$ ]] || die "unsafe applet '$name' enabled in BusyBox"
		paths[$path]=1
		names[$name]=1
	done <<<"$listing"

	# External commands used by /init and /bin/diag, including opt-in USB NCM.
	for name in sh awk cat dmesg grep head httpd ip ln ls mkdir mount paste poweroff setsid sleep tail touch tr udhcpd uname wc; do
		[[ -n "${names[$name]:-}" ]] || die "required BusyBox applet '$name' missing"
	done
	[[ -n "${paths[bin/sh]:-}" ]] || die "BusyBox /bin/sh missing for script shebangs"
	printf '%s\n' "$listing"
}
