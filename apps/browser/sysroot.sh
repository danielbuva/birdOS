#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# sysroot.sh FOLDER: the ARM libraries WebKit is built against and those it brings along.
#
# Ubuntu 24.04 as it was on one day, so the same recipe gives the same libraries next year. Its C library
# (2.39) is older than birdOS's (2.41), which is the way round that works. A security fix in one of
# them is a later DAY here.
set -euo pipefail
DAY=20261223T000000Z
into=$1
packages="libc6-dev libstdc++-13-dev libglib2.0-dev libsoup-3.0-dev libharfbuzz-dev libicu-dev libjpeg-dev
libpng-dev libwebp-dev libwoff-dev libfontconfig-dev libfreetype-dev libepoxy-dev libegl-dev libgles-dev
libgbm-dev libdrm-dev libwayland-dev libxkbcommon-dev libsqlite3-dev libxml2-dev libtasn1-6-dev
libgcrypt20-dev libseccomp-dev libsystemd-dev libexpat1-dev zlib1g-dev wayland-protocols
libhyphen-dev libevdev-dev libinput-dev libudev-dev
glib-networking fonts-liberation fonts-dejavu-core"
source="http://snapshot.ubuntu.com/ubuntu/$DAY"
mmdebstrap --quiet --variant=extract --architectures=arm64 --aptopt='Acquire::Check-Valid-Until "false"' \
    --include="$(echo $packages | tr ' ' ',')" noble "$into" \
    "deb $source noble main universe" "deb $source noble-updates main universe" "deb $source noble-security main universe"
# A compiler outside follows links inside. Folders that are links in a running Ubuntu become ones here,
# and links from the root become relative.
for name in lib bin sbin; do
    if [ -d "$into/$name" ] && [ ! -L "$into/$name" ]; then
        cp -a "$into/$name/." "$into/usr/$name/"
        rm -r "${into:?}/$name"
        ln -s "usr/$name" "$into/$name"
    fi
done
# The compiler finds C++ headers by way of lib/.., and ninja takes that to be a folder at the top. Without this
# it thinks every file is out of date each time.
ln -s usr/include "$into/include"
find "$into/usr" -type l -lname '/*' | while read -r link; do
    ln -sfr "$into$(readlink "$link")" "$link"
done
