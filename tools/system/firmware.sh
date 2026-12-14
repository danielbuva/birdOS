#!/bin/bash
# Offline comparison only. No raw area, SD image, selector or installer.
set -euo pipefail
export CROSS_COMPILE=/work/root/host/bin/aarch64-birdos-linux-gnu-
out=/work/boot/firmware
mkdir -p /work/boot
cd /work/boot
mkdir atf uboot "$out"
tar xf /inputs/boot/atf.tgz --strip-components=1 -C atf
tar xf /inputs/boot/uboot.tgz --strip-components=1 -C uboot
cd atf
tar xOf /inputs/patches.tgz --wildcards '*/projects/ROCKNIX/packages/tools/atf/patches/H700/000-use-gcc-for-asm.patch' >atf.patch
echo '35f6549d078fd11a9d9303436e9b981206c22350a1687d26d907a56858eaa1e1  atf.patch' | sha256sum -c -
{ cat atf.patch; echo; } | patch -p1 --fuzz=0
export SOURCE_DATE_EPOCH=1782880651
make -s -j4 CC="${CROSS_COMPILE}gcc" PLAT=sun50i_h616 BUILD_STRING=birdos LOG_LEVEL=20 bl31
cp build/sun50i_h616/release/bl31.bin "$out/"
cd ../uboot
export ARCH=arm SOURCE_DATE_EPOCH=1782880730
patch -p1 --fuzz=0 </loader/patches/0001-rocknix-dram_sun50i_h616.patch
cp /loader/base.config .config
printf '%s\n' fdt_high=ffffffffffffffff initrd_high=ffffffffffffffff >board/sunxi/bird-rg34xx-sp-handoff.env
# Preserve live memory detection and the measured inline layout. Never splice
# a generated SPL or BL31 into the recovery control.
patch -p1 --fuzz=0 </loader/optional/0103-quiet-spl.patch
scripts/config --disable SPL_BANNER_PRINT
make -s olddefconfig
layout=include/configs/sunxi-common.h
python3 /integration/transform-uboot-fixed-xor-kernel.py "$layout" ../layout.h
sed 's/"kernel_addr_r=" KERNEL_ADDR_R/"kernel_addr_r=0x40200000"/;s/__stringify(0x10c014d)/__stringify(0x3e00000)/' ../layout.h >"$layout"
patch -p1 --fuzz=0 </loader/optional/0104-direct-lz4.patch
sed -n '/^--- a\/lib\/lz4_wrapper.c/,$p' /loader/optional/0105-headroom.patch | patch -p1 --fuzz=0
echo 'CFLAGS_lz4_wrapper.o += -mno-strict-align -O2 -Dmemcpy=__builtin_memcpy -Dmemset=__builtin_memset' >>lib/Makefile
make -s -j4 CONFIG_MKIMAGE_DTC_PATH=scripts/dtc/dtc BL31="$out/bl31.bin"
cp .config "$out/config"
test "$(wc -c <spl/sunxi-spl.bin)" = 40960
cp spl/sunxi-spl.bin "$out/"
dd if=u-boot-sunxi-with-spl.bin of="$out/u-boot.itb" bs=40960 skip=1 status=none
python3 /integration/patch-fit-root-timestamp.py "$out/u-boot.itb" 1782880730 1782880744
tools/dumpimage -T flat_dt -p 1 -o check.bin "$out/u-boot.itb"
tools/dumpimage -T flat_dt -p 0 -o "$out/u-boot.bin" "$out/u-boot.itb"
cp u-boot.dtb "$out/"
cmp u-boot-nodtb.bin "$out/u-boot.bin"
sed 's|/recipe/|/loader/|g; s|/result/|/work/boot/firmware/|g' /loader/test-direct.sh >guest.sh
BIRD_OUTPUT=--profile-inline sh guest.sh inline
cmp check.bin "$out/bl31.bin"
cd "$out"
sha256sum bl31.bin sunxi-spl.bin u-boot.itb
