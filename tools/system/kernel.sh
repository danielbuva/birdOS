#!/bin/bash
# Build only. Keep the installed kernel and its recovery media untouched.
set -euo pipefail
export ARCH=arm64 CROSS_COMPILE=/work/root/host/bin/aarch64-birdos-linux-gnu-
export KBUILD_BUILD_USER=bird KBUILD_BUILD_HOST=rg34xxsp KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP="2026-07-01 04:53:00 UTC" SOURCE_DATE_EPOCH=1782881580 LOCALVERSION=
out=/work/boot/linux
tree=/work/boot/kernel
mkdir -p /work/boot
mkdir "$tree" "$out"
cd "$tree"
tar xf /inputs/boot/linux.tar.xz --strip-components=1
mkdir vendor
tar xf /inputs/patches.tgz --strip-components=3 -C vendor --wildcards \
    '*/projects/ROCKNIX/packages/linux/patches/mainline/*.patch' \
    '*/projects/ROCKNIX/packages/linux/patches/7.0/*.patch' \
    '*/projects/ROCKNIX/devices/H700/patches/linux/*.patch' \
    '*/projects/ROCKNIX/devices/H700/linux/dts/*' \
    '*/projects/ROCKNIX/packages/linux-firmware/kernel-firmware/extra-firmware/panels/*'
for file in vendor/packages/linux/patches/{mainline,7.0}/*.patch vendor/devices/H700/patches/linux/*.patch; do
    sha256sum "$file" >>"$out/patches"
    sed 's/@TARGET_CPU@/cortex-a53/g; s/@DEVICE@/H700/g' "$file" | patch -s -p1
done
test "$(wc -l <"$out/patches")" = 30
# Pin the post-vendor inputs. Recheck the shared W1C register on upgrades.
sha256sum -c - <<'EOF'
b495655e586772b4032a53e24e4081b95db7d8b610ad8a59b63fee43154e7a0f  drivers/mfd/axp20x.c
b5ef8f486a36d205fba7856597147f41e7adc79d3f6529d726cd2d2d489a9716  drivers/power/supply/axp20x_battery.c
d2aed27b7d840743170a86d60616bdc0a54261bfbf4701c2d9f8c12aa6466185  drivers/power/supply/axp20x_usb_power.c
EOF
patch -p1 --fuzz=0 </recipe/axp717.patch
rsync -a vendor/devices/H700/linux/dts/ arch/arm64/boot/dts/
for patch in exfat-dir-plug sun4i-panel-orientation omit-slab-sysfs; do
    patch -p1 --fuzz=0 <"/integration/trim/$patch.patch"
done
python3 /integration/transform-sunxi-mmc-deferred-wifi.py drivers/mmc/host/sunxi-mmc.c --defer-sd
python3 /integration/transform-arm64-fixed-xor.py arch/arm64/include/asm/xor.h
python3 /integration/transform-dw-uart-fixed-type.py drivers/tty/serial/8250/8250_dw.c
joy=drivers/input/joystick
tar xf /inputs/boot/joypad.tgz -C "$joy" --strip-components=1 --wildcards \
    '*/rocknix-singleadc-joypad.c' '*/rocknix-joypad.h'
driver=$joy/rocknix-singleadc-joypad.c
# The IRQ transform replaces the entire old poller. Normalize its anchor
# instead of first optimizing four versions of that discarded region.
sed -i 's/^static void joypad_gpio_check(/static bool joypad_gpio_check(/' "$driver"
python3 /integration/transform-joypad-irq.py --expected-buttons 17 "$driver"
echo "5c0b7c8c1e038ed13e9488fc0c85596b9b6fa5df2edc00345ac8b1c72d95ce7c  $driver" | sha256sum -c -
echo 'obj-y += rocknix-singleadc-joypad.o' >>"$joy/Makefile"
mkdir external-firmware
cp -a vendor/packages/linux-firmware/kernel-firmware/extra-firmware/panels external-firmware/
# Layout trial: all early userspace goes into the external archive.
cp /integration/trim/expected/tier1-none.config .config
scripts/config --set-str INITRAMFS_SOURCE ""
make olddefconfig
cp .config "$out/config"
dt=allwinner/sun50i-h700-anbernic-rg34xx-sp.dtb
make -j4 DTC_FLAGS=-@ "$dt"
cp "arch/arm64/boot/dts/$dt" "$out/"
echo "f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31  $out/${dt##*/}" | sha256sum -c -
make -j4 DTC_FLAGS=-@ Image modules
cp arch/arm64/boot/Image System.map Module.symvers "$out/"
make INSTALL_MOD_PATH="$out" INSTALL_MOD_STRIP=1 modules_install
cp "$driver" "$out/"
cp "$out/lib/modules/7.0.11/modules.builtin" "$out/"
grep -Fxq kernel/drivers/input/joystick/rocknix-singleadc-joypad.ko "$out/modules.builtin"
unlink "$out/lib/modules/7.0.11/build"
/work/root/host/bin/lz4 -9 -T1 "$out/Image" "$out/Image.lz4"
cd "$out"
sha256sum Image Image.lz4 *.dtb config
