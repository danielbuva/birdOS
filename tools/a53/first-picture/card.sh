#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# A disposable, unpartitioned test filesystem for run.sh.
set -euo pipefail
if [[ $# != 6 ]]; then
    echo 'usage: card.sh ROOT SDK SOFTPIPE RETROARCH GAMES OUTPUT' >&2
    exit 2
fi
root=$1 sdk=$2 sw=$3 frontend=$4 games=$5 out=$6
: "${CROSS_COMPILE:=aarch64-birdos-linux-gnu-}"
[[ ! -e $out && ! -L $out ]] || exit 2
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
sys=$dir/usr
lib=$sys/lib
mkdir -p "$sys"/{bin,config/retroarch,config/system/configs} "$lib"/{libretro,bird/core-id,dri}
cp -L "$root/usr/bin/bird-scope" "$sys/bin"
cp -L "$frontend" "$sys/bin/retroarch"
cp -L "$root"/usr/config/retroarch/{retroarch,retroarch-core-options}.cfg "$sys/config/retroarch/"
cp -L "$root/usr/config/system/configs/system.cfg" "$sys/config/system/configs/"
mkdir "$sys/share"
cp -a "$root/usr/share/retroarch-assets" "$sys/share/"
for key in gambatte snes9x pcsx_rearmed mupen64plus_next; do
    cp -L "$root/usr/lib/libretro/${key}_libretro."{so,info} "$lib/libretro/"
    cp -L "$root/usr/lib/bird/core-id/$key" "$lib/bird/core-id/"
    so=$(sha256sum "$lib/libretro/${key}_libretro.so" | cut -d' ' -f1)
    info=$(sha256sum "$lib/libretro/${key}_libretro.info" | cut -d' ' -f1)
    [[ $(cat "$lib/bird/core-id/$key") == "${so}_$info" ]] || exit 1
done
cp -a "$sw"/usr/lib/dri/*.so "$lib/dri/"
cp -L "$sw"/usr/lib/{libEGL.so.1,libGLESv2.so.2,libgbm.so.1,libglapi.so.0} "$lib/"
cp -L "$root/usr/lib/ld-linux-aarch64.so.1" "$lib/"
# Copy each shared library once, following the actual ELF dependencies.
pending=("$sys"/bin/* "$lib"/*.so* "$lib"/dri/*.so "$lib"/libretro/*.so)
while (( ${#pending[@]} )); do
    "${CROSS_COMPILE}readelf" -d "${pending[@]}" | awk -F'[][]' '/NEEDED/{print $2}' | sort -u >"$dir/needed"
    pending=()
    while read -r name; do
        [[ ! -e $lib/$name ]] || continue
        [[ $name != */* && $name == *.so* ]]
        from=$root/usr/lib/$name
        if [[ ! -f $from ]]; then from=$sdk/usr/lib/$name; fi
        cp -L "$from" "$lib/$name"
        pending+=("$lib/$name")
    done <"$dir/needed"
done
rm "$dir/needed"
cp -a "$games"/{roms,library.catalog} "$dir/"
mksquashfs "$dir" "$out" -processors 3 -b 131072 -comp zstd -noappend -no-xattrs -all-root -no-progress
size=$(stat -c %s "$out")
n=1
while (( n < size )); do n=$((2*n)); done
truncate -s "$n" "$out"
