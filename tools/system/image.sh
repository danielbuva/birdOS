#!/bin/bash
# Build a private read-only candidate. Never repack a reference SYSTEM.
set -euo pipefail
dest=/work/console
mkdir "$dest"
cd "$dest"
# Install only the selected board contracts. Never execute package.mk.
tar -xf /inputs/patches.tgz --strip-components=4 --wildcards \
    '*/projects/ROCKNIX/packages/rocknix/*' \
    '*/projects/ROCKNIX/packages/sysutils/busybox/*' \
    '*/projects/ROCKNIX/packages/sysutils/systemd/*' \
    '*/projects/ROCKNIX/packages/sysutils/system-utils/system.d/video.service' \
    '*/projects/ROCKNIX/packages/sysutils/autostart/profile.d/002-autostart' \
    '*/projects/ROCKNIX/packages/hardware/quirks/profile.d/999-export' \
    '*/projects/ROCKNIX/packages/hardware/quirks/platforms/H700/bin/ledcontrol' \
    '*/projects/ROCKNIX/packages/network/networkmanager/config/NetworkManager.conf' \
    '*/projects/ROCKNIX/packages/network/sixaxis/system.d/sixaxis@.service' \
    '*/projects/ROCKNIX/packages/multimedia/mpv/config/input.conf' \
    '*/projects/ROCKNIX/packages/wayland/compositor/sway/profile.d/050-sway.conf' \
    '*/projects/ROCKNIX/packages/wayland/util/wlr-randr/profile.d/010-wlr-randr' \
    '*/projects/ROCKNIX/packages/emulators/libretro/retroarch/*' \
    '*/projects/ROCKNIX/packages/audio/pipewire/system.d/*' \
    '*/projects/ROCKNIX/packages/audio/wireplumber/package.mk'
make -C /work/root BR2_ROOTFS_POST_FAKEROOT_SCRIPT=/recipe/console.sh rootfs-squashfs
cp /work/root/images/rootfs.squashfs SYSTEM
sha256sum SYSTEM
