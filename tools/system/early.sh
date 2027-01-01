#!/bin/bash
# Prepare the source-built early filesystem. The separate signed release
# continues to own the /init overlay and launcher.
set -euo pipefail
export SOURCE_DATE_EPOCH=1794939800 KBUILD_BUILD_TIMESTAMP="2026-07-01 04:53:00 UTC"
export LC_ALL=C
export CROSS_COMPILE=/work/root/host/bin/aarch64-birdos-linux-gnu- ARCH=arm64
early=/work/boot/early
mkdir -p /work/boot
mkdir "$early"
cd "$early"
# BusyBox without the programs no script of the start names (early-tools-off.txt),
# and fsck.fat built for size: about 105 KB less to read before the menu with a loader
# that waits for this archive. SYSTEM has its own, complete BusyBox. Off until the
# complete guest and a card repair have run with it (docs/BOOT_STAGES.md#the-initramfs).
small_tools=0
fsck_size=-O3
[ "$small_tools" = 0 ] || fsck_size=-Os
mkdir -p root/{dev,proc,sys,tmp,flash,sysroot,storage,run,update,etc,usr/{bin,sbin,lib}} src

# Use the existing compiler and kernel UAPI with a private musl sysroot.
# Keep glibc headers, startup files and libraries out of both programs.
export REALGCC=${CROSS_COMPILE}gcc
musl=$early/musl
cc=$musl/bin/musl-gcc
tar xf /inputs/boot/musl-1.2.6.tar.gz
(
    cd musl-1.2.6
    for file in /work/fresh/package/musl/*.patch; do patch -p1 --fuzz=0 <"$file"; done
    CC="$REALGCC" CFLAGS='-Os -fno-lto -ffunction-sections -fdata-sections' \
        ./configure --target=aarch64-linux-musl --enable-wrapper=gcc --disable-static --prefix="$musl"
    make -s -j4
    make -s install syslibdir="$musl/lib"
)
for dir in asm asm-generic linux mtd; do
    ln -s "$("$REALGCC" -print-sysroot)/usr/include/$dir" "$musl/include/"
done

# /init only requests the default FAT codepage. Use dosfstools' own CP850
# conversion, as in the previous archive without glibc gconv modules.
tar xf /inputs/boot/fortify-headers-3.0.2.tar.gz
tar xf /work/cache/dosfstools/dosfstools-4.2.tar.gz
# The repairs of fsck.fat 4.2 that keep data: two of upstream's after 4.2, then ours.
for name in 83name 4gib long-name; do
    patch -d dosfstools-4.2 -p1 --fuzz=0 <"/recipe/dosfstools-$name.patch"
done
# Each fault on a card image of its own, with the same source built for this computer.
cp -a dosfstools-4.2 dosfstools-check
(
    cd dosfstools-check
    env -u CROSS_COMPILE ./configure --without-iconv >/dev/null
    env -u CROSS_COMPILE make -s -C src CC=/usr/bin/cc AR=/usr/bin/ar RANLIB=/usr/bin/ranlib fsck.fat
    python3 -B /recipe/check-fsck.py src/fsck.fat
)
rm -r dosfstools-check
(
    cd dosfstools-4.2
    CC="$cc" CFLAGS="$fsck_size -flto=4 -I$early/fortify-headers-3.0.2/include -D_FORTIFY_SOURCE=2 \
        -D_FILE_OFFSET_BITS=64 -D_LARGEFILE_SOURCE -fPIE -ffunction-sections -fdata-sections" \
        LDFLAGS='-pie -Wl,--gc-sections,-z,noexecstack,-z,now,-z,relro' \
        ./configure --host=aarch64-linux-musl --without-iconv
    make -C src -j4 fsck.fat
    install -m755 src/fsck.fat ../root/usr/sbin/
)

tar xf /work/cache/busybox/busybox-1.37.0.tar.bz2 --strip-components=1 -C src
for file in /work/fresh/package/busybox/*.patch; do patch -d src -p1 --fuzz=0 <"$file"; done
tar xf /inputs/patches.tgz --strip-components=6 --wildcards \
    '*/projects/ROCKNIX/packages/sysutils/busybox/config/busybox-init.conf' \
    '*/projects/ROCKNIX/packages/sysutils/busybox/scripts/functions'
grep -qx "# CONFIG_FEATURE_MOUNT_NFS is not set" config/busybox-init.conf
sed 's/^CONFIG_EXTRA_LDLIBS=.*/CONFIG_EXTRA_LDLIBS=""/' config/busybox-init.conf >src/.config
applets=078c1d98089372b90477f716efa849c4a5d60a8c83e08631eaf1e9725b868950
if [ "$small_tools" = 1 ]; then
    off=$(sed 's/#.*//' /recipe/early-tools-off.txt)
    for option in $off; do
        grep -qx "CONFIG_$option=y" src/.config
        sed -i "s/^CONFIG_$option=y$/# CONFIG_$option is not set/" src/.config
    done
    applets=4f35161885d5f3870590953ca1d3453689320ab7d32f33a368d03c0305376da5
fi
make -C src oldconfig < <(yes '')
for app in FEATURE_SH_STANDALONE SHA256SUM STAT MKNOD MOUNT SWITCH_ROOT BLOCKDEV; do
    grep -qx "CONFIG_$app=y" src/.config
done
if [ "$small_tools" = 1 ]; then
    for option in $off; do
        if grep -qx "CONFIG_$option=y" src/.config; then echo "$option came back" >&2; exit 1; fi
    done
fi
make -C src -j4 CC="$cc" busybox
install -m755 src/busybox root/usr/bin/
cp src/busybox busybox
echo '77dcc28cebb2426f7345f84dec385315628487add415df719c9823a7321df015  scripts/functions' | sha256sum -c -
cp scripts/functions root/

# This is a closed two-program ABI. Link libc again with their actual
# imports (including weak ones) and musl 1.2.6's internal name lookups
# in ldso/dynlink.c. The linker can now collect unused sections.
{
    echo '{ global:'
    {
        printf '%s\n' __dls2b __dls3 stdin malloc aligned_alloc
        readelf -W --dyn-syms root/usr/{bin/busybox,sbin/fsck.fat} |
            awk '$7 == "UND" && $8 && ($5 == "GLOBAL" || $5 == "WEAK") {print $8}'
    } | sort -u | sed 's/$/;/'
    echo 'local: *; };'
} >early.map
rm musl-1.2.6/lib/libc.so
make -s -C musl-1.2.6 lib/libc.so \
    "LDFLAGS=-Wl,--gc-sections,--version-script=$early/early.map,-z,now,-z,relro"
install -m755 musl-1.2.6/lib/libc.so root/usr/lib/
cd root
ln -s usr/bin bin
ln -s usr/sbin sbin
ln -s usr/lib lib
ln -s lib lib64
ln -s lib usr/lib64
for name in sh bash; do ln -s busybox "usr/bin/$name"; done
[ "$small_tools" = 1 ] || ln -s busybox usr/bin/bc
ln -s ../bin/busybox usr/sbin/blockdev
ln -s /proc/self/mounts etc/mtab
touch device.init
printf 'hosts:\t\tdns\n' >etc/nsswitch.conf
ln -s libc.so usr/lib/ld-musl-aarch64.so.1
# On first boot or repair, mount-storage.sh invokes SYSTEM's glibc BusyBox
# before switch_root. Pair it with its own loader once SYSTEM is mounted.
ln -s /sysroot/usr/lib/ld-linux-aarch64.so.1 usr/lib/ld-linux-aarch64.so.1
# The card has one fixed layout. These two stand in for util-linux's general
# fsck, blkid, libmount and libblkid, a third of the archive.
install -m755 /recipe/early-fsck.sh usr/sbin/fsck
"${CROSS_COMPILE}gcc" -Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables \
    -fno-pic -no-pie -static -nostdlib -Wall -Wextra -Werror -Wl,--build-id=none,-z,noexecstack,-e,_start \
    /recipe/early-blkid.c -o usr/sbin/blkid
# Both paths batch the reserved sectors. 1 also loads each word directly
# and leaves the digest to the checker alone. Off.
early_seal_reads=0
# fsck.vfat is the check /init runs on every start. It runs fsck.fat only
# when BIRD's tables or folders differ from the last clean check's.
"${CROSS_COMPILE}gcc" -Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables \
    -fno-pic -no-pie -static -nostdlib -Wall -Wextra -Werror -Wl,--build-id=none,-z,noexecstack,-e,_start \
    -DBIRD_SEAL_READS="$early_seal_reads" /recipe/early-fatseal.c -o usr/sbin/fsck.vfat
# The reads of that check and of both mounts, asked for while /init still gets ready. A hint: /init
# starts it when it is there, and nothing depends on it. On A applications 50 ms sooner
# and the menu no later (docs/APPS_READY_PATH.md, 12).
# 2 leaves other releases' folders out of the queue before the release check. Off.
# 3 also visits each exFAT folder just once, asking for its neighbors after the release. Off.
early_ahead=1
# 1 waits for the partition the same way as /init, without a timer. Off.
early_ahead_events=0
# As in kernel.sh: with 1 the data partition's map of free space is not asked for, because nobody waits for it.
map_later=1
if [ "$early_ahead" != 0 ]; then
    "${CROSS_COMPILE}gcc" -Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables \
        -fno-pic -no-pie -static -nostdlib -Wall -Wextra -Werror -Wl,--build-id=none,-z,noexecstack,-e,_start,-s \
        -DMAP_LATER="$map_later" -DBIRD_SELECTED_RELEASE="$((early_ahead - 1))" -DBIRD_SEAL_READS="$early_seal_reads" \
        -DBIRD_AHEAD_EVENTS="$early_ahead_events" -I /bird /recipe/early-ahead.c -o usr/sbin/bird-ahead
fi
# The part of SYSTEM's folder lists that a start reads, in three reads instead of about 17. The call stands
# after the data mount in post-flash.sh, behind the usable menu. On for build 25: on A applications are ready
# 15 ms sooner (16 starts by turns). check-start-lists.py says whether a built SYSTEM still fits.
# 2 reads the lists and small files of /storage the same way, beside the check of the release. On for build 38: on A storage and
# services were 10 to 15 ms sooner together with the middle part of the split kernel (10 starts by turns).
# 3 is 2 with one request per inode window at a level, and one read of a shared folder. Off.
early_tables=2
if [ "$early_tables" != 0 ]; then
    "${CROSS_COMPILE}gcc" -Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables \
        -fno-pic -no-pie -static -nostdlib -Wall -Wextra -Werror -Wl,--build-id=none,-z,noexecstack,-e,_start,-s \
        -DBIRD_STORAGE_TOO="$((early_tables - 1))" /recipe/early-tables.c -o usr/sbin/bird-tables
fi
# Reads asked for as soon as /storage is open, by the call in mount-storage.sh:
# 1 for bird-ready's small files, 2 for the menu's shell (bash) behind them, 0 for none.
# 3 and 4 also look up /init's last two names on SYSTEM before the settings.
# Only 3 brings the contents of PID 1 forward as well. Both experiments are off.
early_warm=2
# Keep the scripts folder open across the move of /flash. The scripts still come last.
early_script_folder=0
if [ "$early_warm" != 0 ]; then
    "${CROSS_COMPILE}gcc" -Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables \
        -fno-pic -no-pie -static -nostdlib -Wall -Wextra -Werror -Wl,--build-id=none,-z,noexecstack,-e,_start,-s \
        -DBIRD_WARM="$early_warm" -DBIRD_SCRIPT_FOLDER="$early_script_folder" /recipe/early-warm.c -o usr/sbin/bird-warm
fi
# The ordinary way from the menu to PID 1 in one program, where the script starts about 25: applications 30 to 50 ms
# sooner (estimate). /init execs it when it is there, and it goes on with the script at anything that isn't ordinary.
# Needs ONWARD in provision/payload.py. See the memory trials in docs/APPS_READY_PATH.md.
early_onward=0
if [ "$early_onward" = 1 ]; then
    # The same list of a build's inputs as in the release's own check (card.py --input-header).
    printf '%s\n' "${ONWARD_INPUTS:?}" >../onward-inputs.h
    "${CROSS_COMPILE}gcc" -mcpu=cortex-a53 -Os -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector \
        -fno-asynchronous-unwind-tables -fno-pic -no-pie -static -nostdlib -Wall -Wextra -Werror \
        -Wl,--gc-sections,--build-id=none,-z,max-page-size=4096,-z,noexecstack,-e,_start,-s \
        -DBIRD_SEAL_READS="$early_seal_reads" -DBIRD_ONWARD -DBIRD_RELEASE_SOURCE_INPUTS -include ../onward-inputs.h \
        /recipe/early-onward.c /recipe/early-blkid.c /recipe/early-fatseal.c \
        /bird/bird-release-verify.c /bird/bird-hand-over.c -o usr/sbin/bird-onward
    install -m755 /bird/bird-hand-rest.sh .
fi
"${CROSS_COMPILE}strip" usr/lib/libc.so usr/sbin/{fsck.fat,fsck.vfat,blkid}
for f in usr/lib/libc.so usr/bin/busybox usr/sbin/fsck.fat; do
    elf=$(readelf -W -l -d --dyn-syms "$f")
    grep -q 'GNU_RELRO' <<<"$elf"
    grep -q 'GNU_STACK .* RW ' <<<"$elf"
    grep -q ' __stack_chk_fail$' <<<"$elf"
    grep -q 'Flags: NOW' <<<"$elf"
    if grep -Eq '[(](RPATH|RUNPATH|TEXTREL)[)]' <<<"$elf"; then exit 1; fi
    if [[ $f == usr/lib/libc.so ]]; then
        if grep -q '(NEEDED)' <<<"$elf"; then exit 1; fi
        continue
    fi
    grep -Fq '[Requesting program interpreter: /lib/ld-musl-aarch64.so.1]' <<<"$elf"
    grep -q 'Flags: NOW PIE' <<<"$elf"
    test "$(sed -n 's/.*Shared library: \[\(.*\)\].*/\1/p' <<<"$elf")" = libc.so
    usr/lib/libc.so --list "$f"
done
usr/lib/libc.so usr/bin/busybox --list >../applets
echo "$applets  ../applets" | sha256sum -c -
usr/lib/libc.so usr/sbin/fsck.fat --help >/dev/null 2>&1
# Linux already supplies /dev/console in its empty built-in archive.
find . -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
find . -mindepth 1 -print0 | sort -z | cpio -0 -o --format=newc --owner=0:0 --reproducible >../base.cpio
gzip -n -9 -c ../base.cpio >../base.cpio.gz
sha256sum ../base.cpio.gz
