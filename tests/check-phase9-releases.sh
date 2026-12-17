#!/usr/bin/env bash
# Small failure fixtures for the same shell code used by the ARM64 guest.
set -euo pipefail
source "$(dirname "$0")/../tools/persistent-root/releases"
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
cd "$w"
store=$w/store
mkdir -p store src home usr/lib/systemd usr/bin
printf 'original\n' >home/.fixture
touch usr/lib/systemd/systemd usr/bin/deniald
chmod +x usr/lib/systemd/systemd usr/bin/deniald
tar -czf src/rootfs.tar.gz home usr
root=$(digest src/rootfs.tar.gz)
printf 'kernel-one' >src/Image
k1=$(digest src/Image)
a=$(release_id "$root" "$k1")
stage_release src "$root" "$k1"
[[ $(choose_release) == "$a" ]]
echo saved >store/home/.fixture
printf 'kernel-two' >src/Image
k2=$(digest src/Image)
b=$(release_id "$root" "$k2")
if stage_release src "$root" "$k1"; then exit 1; fi
stage_release src "$root" "$k2"
echo damage >"store/$b/Image"
[[ $(choose_release) == "$a" && ! -e store/trial && ! -e store/attempt ]]
if schedule_trial "$b"; then exit 1; fi
cp src/Image "store/$b/Image"
schedule_trial "$b"
[[ $(choose_release) == "$b" ]]
if confirm_release "$a"; then exit 1; fi
[[ $(choose_release) == "$a" ]]
schedule_trial "$b"
[[ $(choose_release) == "$b" ]]
confirm_release "$b"
[[ $(choose_release) == "$b" && $(cat store/previous) == "$a" ]]
schedule_trial "$a"
[[ $(choose_release) == "$a" ]]
confirm_release "$a"
[[ $(choose_release) == "$a" && $(cat store/home/.fixture) == saved ]]
echo ../../outside >store/good
if choose_release; then exit 1; fi
echo 'PASS kernel change, corruption, retry, stale confirmation, rollback, shared home and invalid selector'
