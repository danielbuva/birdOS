#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Builds another handheld's device tree from the pinned kernel and ROCKNIX sources, with
# the overlays tools/system/kernel.sh puts on ours. The kernel build is not touched.
# usage: tools/device/tree.sh INPUTS OUT [BOARD]
#   INPUTS holds linux.tar.xz (tools/system/boot.sources) and patches.tgz (tools/system/sources)
#   BOARD is the end of the tree's name, rg35xx-sp-v2-panel without one. With rg34xx-sp the
#   result must be the tree kernel.sh pins, which is how this script is checked.
# Needs make, flex, bison and a C compiler.
set -eu
[ $# -ge 2 ] || { sed -n 5,8p "$0"; exit 2; }
repo=$(cd "$(dirname "$0")/../.." && pwd)
inputs=$(cd "$1" && pwd)
mkdir -p "$2"; out=$(cd "$2" && pwd)
board=${3:-rg35xx-sp-v2-panel}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT INT TERM
(cd "$inputs" && for list in boot.sources:linux.tar.xz sources:patches.tgz; do
    awk -v n="${list#*:}" '$2==n{print $1"  "n}' "$repo/tools/system/${list%:*}"
done | sha256sum -c - >/dev/null)
cd "$work"
tar xf "$inputs/linux.tar.xz" --strip-components=1
mkdir vendor
tar xf "$inputs/patches.tgz" --strip-components=3 -C vendor --wildcards \
    '*/projects/ROCKNIX/packages/linux/patches/mainline/*.patch' \
    '*/projects/ROCKNIX/packages/linux/patches/7.0/*.patch' \
    '*/projects/ROCKNIX/devices/H700/patches/linux/*.patch' \
    '*/projects/ROCKNIX/devices/H700/linux/dts/*'
# The patches kernel.sh applies, in its order.
for file in vendor/packages/linux/patches/mainline/*.patch vendor/packages/linux/patches/7.0/*.patch \
    vendor/devices/H700/patches/linux/*.patch; do
    case "$file" in
        */7.0/0010-msm-resource-cleanup.patch|*/7.0/9999-fix-rust-build-error.patch|\
        */mainline/0001-gpiolib-of-revert-api-changes-needed-for-joypad-driv.patch|\
        */mainline/0002-input-add-input-polldev-driver.patch|\
        */mainline/0003-pwm-add-pwm_set_period.patch|\
        */mainline/0004-input-adc-keys-redirect-keycode-316-to-rocknix-joypa.patch|\
        */H700/patches/linux/0151-phy-fix-OTG-host-mode.patch) continue ;;
    esac
    sed 's/@TARGET_CPU@/cortex-a53/g; s/@DEVICE@/H700/g' "$file" | patch -s -p1
done
cp -a vendor/devices/H700/linux/dts/. arch/arm64/boot/dts/
dt=allwinner/sun50i-h700-anbernic-$board.dtb
make -s ARCH=arm64 defconfig >/dev/null
make -s ARCH=arm64 DTC_FLAGS=-@ "$dt"
blobs=
for overlay in crashlog vdd-dram uart1-pull cpu-cooling cpu-volts; do
    scripts/dtc/dtc -q -@ -I dts -O dtb -o "$work/$overlay.dtbo" "$repo/tools/system/$overlay.dtso"
    blobs="$blobs $work/$overlay.dtbo"
done
scripts/dtc/fdtoverlay -i "arch/arm64/boot/dts/$dt" -o "$out/${dt##*/}" $blobs
sha256sum "arch/arm64/boot/dts/$dt" "$out/${dt##*/}"
