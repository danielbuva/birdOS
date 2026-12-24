#!/bin/bash
# U-Boot proper with the current loader's items, for check-loader-start.py.
#
#     tools/cloud/build-proper.sh UBOOT_TGZ DIRECTORY [ITEM...]
#
# UBOOT_TGZ is the pinned v2026.01 archive. Extra ITEMs are jump/build.sh's.
# small-kernel needs BROTLI_TGZ, the archive that kernel/bird-boot/build.sh names.
# A distribution's cross compiler builds it, so its bytes are not the loader's
# and it never goes on a card. For that there is only jump/build.sh.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
fast=$repo/kernel/uboot-fast
archive=$1 out=$2
shift 2
items="harness-watchdog ticks early-caches-ticks early-bisect-b early-window-console jump-tick jump-detail
    cleanup-order stream stream-zstd stream-defer blkcache-keep cfg:CONFIG_SILENT_CONSOLE=y
    cfg:CONFIG_SILENT_U_BOOT_ONLY=y env:silent=1 cfg:CONFIG_ZSTD=y cfg:CONFIG_ZSTD_LIB_MINIFY=n
    cpu-clock card-quick safe 0110 0103 $*"
export CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-} ARCH=arm SOURCE_DATE_EPOCH=1782880730
echo "03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654  $archive" | sha256sum -c - >/dev/null
mkdir "$out"
tar -xzf "$archive" -C "$out" --strip-components=1
cd "$out"
apply() { patch -p1 --fuzz=0 -s; }
apply <"$fast/patches/0001-rocknix-dram_sun50i_h616.patch"
cp "$fast/base.config" .config
env=board/sunxi/bird-rg34xx-sp-handoff.env
printf '%s\n' fdt_high=ffffffffffffffff initrd_high=ffffffffffffffff >$env
make -s olddefconfig
python3 "$repo/kernel/rocknix/transform-uboot-fixed-xor-kernel.py" include/configs/sunxi-common.h layout.h
sed 's/"kernel_addr_r=" KERNEL_ADDR_R/"kernel_addr_r=0x40200000"/; s/__stringify(0x10c014d)/__stringify(0x3e00000)/' \
    layout.h >include/configs/sunxi-common.h
apply <"$fast/optional/0104-direct-lz4.patch"
sed -n '/^--- a\/lib\/lz4_wrapper.c/,$p' "$fast/optional/0105-headroom.patch" | apply
echo 'CFLAGS_lz4_wrapper.o += -mno-strict-align -O2 -Dmemcpy=__builtin_memcpy -Dmemset=__builtin_memset' >>lib/Makefile
for item in $items; do
    case $item in
    ticks)
        sed '/^diff --git a\/cmd\/booti.c /,/^diff --git a\/common\/board_f.c /{ /^diff --git a\/common\/board_f.c /!d; }' \
            "$fast/patches/0002-bird-direct-booti-and-boot-ticks.patch" | apply
        apply <"$fast/optional/0106-inline-detail.patch"
        apply <"$fast/optional/0107-init-detail.patch" ;;
    0110|0103) cat "$fast/optional/$item"-*.patch | apply ;;
    env:*) echo "${item#env:}" >>$env ;;
    cfg:*=n) option=${item#cfg:}; scripts/config --disable "${option%=n}" ;;
    cfg:*) option=${item#cfg:}; scripts/config --set-val "${option%%=*}" "${option#*=}" ;;
    panel-wake)
        cp "$fast"/panel/bird-panel.[ch] "$fast/panel/bird-panel-hook.c" "$fast/panel/panel-files.h" board/sunxi/
        # board.c includes it before anything that knows bool.
        { echo '#include <linux/types.h>'; cat "$fast/panel/bird_panel_hook.h"; } >include/bird_panel_hook.h
        apply <"$fast/jump/patches/$item.patch" ;;
    small-kernel) "$repo/kernel/bird-boot/uboot/add.sh" . "$BROTLI_TGZ" ;;
    *) apply <"$fast/jump/patches/$item.patch" ;;
    esac
done
make -s olddefconfig
head -c 41065 /dev/zero >no-bl31.bin    # only the FIT wants it, and nothing here uses the FIT
make -s -j"$(nproc)" BL31=no-bl31.bin
ls -l u-boot-dtb.bin spl/sunxi-spl.bin
