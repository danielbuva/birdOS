#!/bin/bash
# Build a private read-only candidate. Never repack a reference SYSTEM.
set -euo pipefail
profile=console
if [[ $1 == system-packs ]]; then
    profile=console-packs
elif [[ $1 == system-native || $1 == system-full || $1 == system-multilib ]]; then
    profile=console-${1#system-}
    if [[ $profile = console-multilib ]]; then
        (cd /armhf/compat/root && sha256sum -c --quiet ../manifest.sha256)
    fi
    if [[ $profile = console-native ]]; then
        (cd /work/native-apps && sha256sum -c --quiet manifest.sha256)
    else
        (cd /work/port-libs && sha256sum -c --quiet manifest.sha256)
        (cd /work/providers && sha256sum -c --quiet manifest.sha256)
    fi
    (cd /work/reader/root/usr/lib/koreader && sha256sum -c --quiet /work/reader/manifest.sha256)
fi
PYTHONPATH=/recipe python3 -B -c 'import languages, sys; languages.selection(sys.argv[1])' "${BIRD_LANGUAGES:-all}"
# A suffix keeps a languages-limited image next to the complete one.
dest=/work/$profile${BIRD_IMAGE_SUFFIX:+-$BIRD_IMAGE_SUFFIX}
if [[ ${BIRD_ALPHA_PARTS:-} == 1 ]]; then
    [[ $profile = console-multilib && -z ${BIRD_IMAGE_SUFFIX:-} ]]
    dest=/work/console-multilib-alpha-parts
fi
export BIRD_IMAGE_DIR=$dest
mkdir "$dest"
cd "$dest"
printf '%s\n' "${BIRD_LANGUAGES:-all}" >languages
# Install only the selected board contracts. Never execute package.mk.
tar -xf /inputs/patches.tgz --strip-components=4 --wildcards \
    '*/projects/ROCKNIX/packages/rocknix/*' \
    '*/projects/ROCKNIX/packages/sysutils/busybox/*' \
    '*/projects/ROCKNIX/packages/sysutils/systemd/*' \
    '*/projects/ROCKNIX/packages/sysutils/system-utils/system.d/video.service' \
    '*/projects/ROCKNIX/packages/hardware/quirks/profile.d/999-export' \
    '*/projects/ROCKNIX/packages/hardware/quirks/platforms/H700/bin/ledcontrol' \
    '*/projects/ROCKNIX/packages/network/networkmanager/config/NetworkManager.conf' \
    '*/projects/ROCKNIX/packages/network/iwd/sources/main.conf' \
    '*/projects/ROCKNIX/packages/network/iwd/tmpfiles.d/z_03_iwd.conf' \
    '*/projects/ROCKNIX/packages/network/openssh/tmpfiles.d/z_04_openssh.conf' \
    '*/projects/ROCKNIX/packages/network/sixaxis/system.d/sixaxis@.service' \
    '*/projects/ROCKNIX/packages/multimedia/mpv/config/input.conf' \
    '*/projects/ROCKNIX/packages/wayland/compositor/sway/profile.d/050-sway.conf' \
    '*/projects/ROCKNIX/packages/wayland/util/wlr-randr/profile.d/010-wlr-randr' \
    '*/projects/ROCKNIX/packages/apps/gamecontrollerdb/config/gamecontrollerdb.txt' \
    '*/projects/ROCKNIX/packages/emulators/libretro/*/config/*.opt' \
    '*/projects/ROCKNIX/packages/emulators/libretro/retroarch/*' \
    '*/projects/ROCKNIX/packages/audio/pipewire/system.d/*' \
    '*/projects/ROCKNIX/packages/audio/wireplumber/package.mk'
mkdir regdb
tar -xf /inputs/boot/regdb.tar.xz --strip-components=1 -C regdb
echo '678b0df753c86198fc496d1f1033429bbd57f101472132ee7eaaf9f5e0a7fae1  regdb/LICENSE' | sha256sum -c -
# cores.sh's n64_ready: the programs of Nintendo 64 games, for the very driver and emulator that go into this SYSTEM.
if [[ -x /work/cores/core-mupen64plus-next/n64-host ]]; then
    lib=/work/root/target/usr/lib
    PATH=/work/root/host/bin:$PATH python3 -B /recipe/mesa-stand-in.py /work/root/build/mesa3d-24.0.9{,/buildroot-build} "$dest/stand-in.so"
    RUN="$lib/ld-linux-aarch64.so.1 --inhibit-cache --library-path $lib" bash /recipe/n64-ready.sh "$lib/dri/panfrost_dri.so" \
        /work/cores/core-mupen64plus-next/{usr/lib/libretro/mupen64plus_next_libretro.so,n64-host} "$dest/stand-in.so" "$dest/n64-ready"
fi
# Files read before the application contract sit together, so the card
# serves boot in fewer, longer reads (system-boot-order.txt, README). Level 19
# is the strongest that still shrinks 128 KiB blocks. It costs only build time.
make -C /work/root BR2_ROOTFS_POST_FAKEROOT_SCRIPT=/recipe/console.sh BR2_ROOTFS_POST_FAKEROOT_SCRIPT_ARGS="$profile" \
    BR2_TARGET_ROOTFS_SQUASHFS_COMP_OPTS="-sort /recipe/system-boot-order.txt -Xcompression-level 19" rootfs-squashfs
cp /work/root/images/rootfs.squashfs SYSTEM
# Build a blank writable volume from the actual installed defaults.
# Never mount it or accept files from an existing installation.
/work/root/host/bin/unsquashfs -no-progress -d defaults SYSTEM usr/config
python3 -B /integration/storage_seed.py --tree defaults --source STORAGE
rm -rf defaults
sha256sum SYSTEM STORAGE
