#!/bin/bash
# Prepare the source-built early filesystem. The separate signed release
# continues to own the /init overlay and launcher.
set -euo pipefail
export SOURCE_DATE_EPOCH=1794939800 KBUILD_BUILD_TIMESTAMP="2026-07-01 04:53:00 UTC"
export CROSS_COMPILE=/work/root/host/bin/aarch64-birdos-linux-gnu- ARCH=arm64
early=/work/boot/early
mkdir -p /work/boot
mkdir "$early"
cd "$early"
mkdir -p root/{dev,proc,sys,tmp,flash,sysroot,storage,run,update,etc,usr/{bin,sbin,lib}} src
tar xf /work/cache/busybox/busybox-1.37.0.tar.bz2 --strip-components=1 -C src
for file in /work/fresh/package/busybox/*.patch; do patch -d src -p1 --fuzz=0 <"$file"; done
tar xf /inputs/patches.tgz --strip-components=6 --wildcards \
    '*/projects/ROCKNIX/packages/sysutils/busybox/config/busybox-init.conf' \
    '*/projects/ROCKNIX/packages/sysutils/busybox/scripts/functions'
grep -qx "# CONFIG_FEATURE_MOUNT_NFS is not set" config/busybox-init.conf
sed 's/^CONFIG_EXTRA_LDLIBS=.*/CONFIG_EXTRA_LDLIBS=""/' config/busybox-init.conf >src/.config
make -C src oldconfig < <(yes '')
for app in FEATURE_SH_STANDALONE SHA256SUM STAT MKNOD MOUNT SWITCH_ROOT BLOCKDEV; do
    grep -qx "CONFIG_$app=y" src/.config
done
make -C src -j4 busybox
install -m755 src/busybox root/usr/bin/
cp src/busybox busybox
echo '77dcc28cebb2426f7345f84dec385315628487add415df719c9823a7321df015  scripts/functions' | sha256sum -c -
cp scripts/functions root/
cd root
ln -s usr/bin bin
ln -s usr/sbin sbin
ln -s usr/lib lib
ln -s lib lib64
ln -s lib usr/lib64
for name in sh bash bc; do ln -s busybox "usr/bin/$name"; done
ln -s ../bin/busybox usr/sbin/blockdev
ln -s /proc/self/mounts etc/mtab
touch device.init etc/fstab
printf 'hosts:\t\tdns\n' >etc/nsswitch.conf
target=/work/root/target/usr
for file in ld-linux-aarch64.so.1 libc.so.6; do
    install -m755 "$target/lib/$file" usr/lib/
done
install -m755 "$target/sbin/fsck.fat" usr/sbin/
# The card has one fixed layout. These two stand in for util-linux's general
# fsck, blkid, libmount and libblkid, a third of the archive.
install -m755 /recipe/early-fsck.sh usr/sbin/fsck
"${CROSS_COMPILE}gcc" -Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables \
    -fno-pic -no-pie -static -nostdlib -Wall -Wextra -Werror -Wl,--build-id=none,-z,noexecstack,-e,_start \
    /recipe/early-blkid.c -o usr/sbin/blkid
ln -s fsck.fat usr/sbin/fsck.vfat
"${CROSS_COMPILE}strip" usr/lib/* usr/sbin/{fsck.fat,blkid}
for f in usr/bin/busybox usr/sbin/{fsck.fat,blkid} usr/lib/*; do
    while read -r lib; do
        test -x "usr/lib/$lib" || { echo "$f needs $lib" >&2; exit 1; }
    done < <(readelf -d "$f" | sed -n 's/.*Shared library: \[\(.*\)\].*/\1/p')
done
# Linux already supplies /dev/console in its empty built-in archive.
find . -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
find . -mindepth 1 -print0 | sort -z | cpio -0 -o --format=newc --owner=0:0 --reproducible >../base.cpio
gzip -n -9 -c ../base.cpio >../base.cpio.gz
sha256sum ../base.cpio.gz
