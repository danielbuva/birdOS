#!/bin/bash
# Build a private read-only candidate. Never repack a reference SYSTEM.
set -euo pipefail
profile=console
if [[ $1 == system-packs ]]; then
    profile=console-packs
elif [[ $1 == system-full || $1 == system-multilib ]]; then
    profile=console-${1#system-}
    if [[ $profile = console-multilib ]]; then
        (cd /armhf/compat/root && sha256sum -c --quiet ../manifest.sha256)
    fi
    (cd /work/providers && sha256sum -c --quiet manifest.sha256)
    (cd /work/reader/root/usr/lib/koreader && sha256sum -c --quiet /work/reader/manifest.sha256)
elif [[ -e /work/root/extensions.sha256 ]]; then
    echo "Build the base image before adding optional libraries" >&2
    exit 1
fi
dest=/work/$profile
mkdir "$dest"
cd "$dest"
# Install only the selected board contracts. Never execute package.mk.
tar -xf /inputs/patches.tgz --strip-components=4 --wildcards \
    '*/projects/ROCKNIX/packages/rocknix/*' \
    '*/projects/ROCKNIX/packages/sysutils/busybox/*' \
    '*/projects/ROCKNIX/packages/sysutils/systemd/*' \
    '*/projects/ROCKNIX/packages/sysutils/system-utils/sources/scripts/hdmi_sense' \
    '*/projects/ROCKNIX/packages/sysutils/system-utils/system.d/video.service' \
    '*/projects/ROCKNIX/packages/sysutils/autostart/profile.d/002-autostart' \
    '*/projects/ROCKNIX/packages/hardware/quirks/profile.d/999-export' \
    '*/projects/ROCKNIX/packages/hardware/quirks/platforms/H700/bin/ledcontrol' \
    '*/projects/ROCKNIX/packages/network/networkmanager/config/NetworkManager.conf' \
    '*/projects/ROCKNIX/packages/network/sixaxis/system.d/sixaxis@.service' \
    '*/projects/ROCKNIX/packages/multimedia/mpv/config/input.conf' \
    '*/projects/ROCKNIX/packages/wayland/compositor/sway/profile.d/050-sway.conf' \
    '*/projects/ROCKNIX/packages/wayland/util/wlr-randr/profile.d/010-wlr-randr' \
    '*/projects/ROCKNIX/packages/apps/gamecontrollerdb/config/gamecontrollerdb.txt' \
    '*/projects/ROCKNIX/packages/emulators/libretro/*/config/*.opt' \
    '*/projects/ROCKNIX/packages/emulators/libretro/retroarch/*' \
    '*/projects/ROCKNIX/packages/audio/pipewire/system.d/*' \
    '*/projects/ROCKNIX/packages/audio/wireplumber/package.mk'
make -C /work/root BR2_ROOTFS_POST_FAKEROOT_SCRIPT=/recipe/console.sh BR2_ROOTFS_POST_FAKEROOT_SCRIPT_ARGS="$profile" rootfs-squashfs
cp /work/root/images/rootfs.squashfs SYSTEM
# Build a blank writable volume from the actual installed defaults.
# Never mount it or accept files from an existing installation.
/work/root/host/bin/unsquashfs -no-progress -d defaults SYSTEM usr/config
python3 -B /integration/storage_seed.py --tree defaults STORAGE
rm -rf defaults
sha256sum SYSTEM STORAGE
