#!/bin/bash
# Opt-in: run the real H700 gamepad driver in an AArch64 guest with simulated
# lines and ADC. Needs QEMU, an AArch64 GCC, dtc and an unpacked Linux tree.
# Pass another driver source to compare. The second build is incremental.
# STICKS=0 leaves the ADC out of the tree, as on the RG SP.
set -euo pipefail
if [[ $# -lt 2 || $# -gt 3 ]]; then
    echo "usage: $0 LINUX_TREE OUTPUT_DIR [DRIVER.c]" >&2
    exit 2
fi
repo=$(cd "$(dirname "$0")/../.." && pwd)
linux=$(realpath "$1") out=$(realpath -m "$2")
driver=$(realpath "${3:-$repo/tools/system/h700-gamepad.c}")
bench=$repo/kernel/rocknix/tests/gamepad
export ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-}
# Link files into a private tree so the caller's stays clean. sed and cp
# below replace files. They never write through a shared one.
src=$out/linux joy=$out/linux/drivers/input/joystick
mkdir -p "$out/root/sys" "$out/root/dev"
if [[ ! -s $src/.config ]]; then
    [[ ! -e $linux/.config ]] || { echo "$linux must be unconfigured (make mrproper)" >&2; exit 2; }
    cp -al "$linux" "$src"
    sed -i '$a obj-y += bird-bench.o rocknix-singleadc-joypad.o' "$joy/Makefile"
fi
while read -r from to; do
    cmp -s "$from" "$joy/$to" || cp --remove-destination "$from" "$joy/$to"
done <<EOF
$bench/bench.c bird-bench.c
$driver rocknix-singleadc-joypad.c
$repo/launcher/bird-device-contract.h bird-device-contract.h
EOF
cd "$src"
if [[ ! -s .config ]]; then
    make -s tinyconfig
    # The console kernel's tick and preemption decide the stick interval.
    # Lock debugging checks the IRQ, timer and close paths against each other.
    scripts/config \
        -e SMP -d PREEMPT_LAZY -e PREEMPT -e HZ_300 -e HIGH_RES_TIMERS -e NO_HZ_IDLE -e MULTIUSER -e POSIX_TIMERS \
        -e PRINTK -e BUG -e TTY -e SERIAL_AMBA_PL011 -e SERIAL_AMBA_PL011_CONSOLE -e BINFMT_ELF \
        -e BLK_DEV_INITRD -e SYSFS -e DEVTMPFS -e ARM_PSCI_FW -e INPUT -e INPUT_EVDEV \
        -e INPUT_JOYSTICK -e INPUT_FF_MEMLESS -e IIO -e PWM -e GPIOLIB -e IRQ_SIM -e EPOLL -e GPIO_SIM -e CONFIGFS_FS \
        -e DEBUG_KERNEL -e PROVE_LOCKING -e DEBUG_ATOMIC_SLEEP
    make -s olddefconfig
    for option in HZ_300 PREEMPT HIGH_RES_TIMERS INPUT_EVDEV INPUT_FF_MEMLESS IIO PWM IRQ_SIM \
        PROVE_LOCKING; do
        grep -qx "CONFIG_$option=y" ".config" || { echo "missing $option" >&2; exit 1; }
    done
fi
make -s -j"$(nproc)" Image
"${CROSS_COMPILE}gcc" -std=gnu11 -O2 -Wall -Wextra -Werror -static "-DCHECK_SCANS=$(($# == 2))" "-DSTICKS=${STICKS:-1}" "$bench/init.c" -o "$out/root/init"
(cd "$out/root" && find . | cpio --quiet -o -H newc) >"$out/root.cpio"
machine=(-M virt -cpu cortex-a53 -smp 2 -m 256 -nographic -no-reboot -nic none)
qemu-system-aarch64 "${machine[@]}" -M dumpdtb="$out/virt.dtb" >/dev/null 2>&1
{
    dtc -q -I dtb -O dts "$out/virt.dtb"
    echo '/ { bench: bench { compatible = "bird,gamepad-bench"; gpio-controller; #gpio-cells = <2>;'
    echo '#io-channel-cells = <0>; #pwm-cells = <2>; };'
    echo 'pad { compatible = "rocknix-singleadc-joypad";'
    [ "${STICKS:-1}" = 0 ] || echo 'io-channels = <&bench>; io-channel-names = "amux_adc";'
    echo 'pwms = <&bench 0 1000000>; pwm-names = "enable"; amux-a-gpios = <&bench 17 1>; amux-b-gpios = <&bench 18 1>;'
    i=0
    for code in 304 305 307 308 {310..318} {544..547}; do
        echo "b$i { label = \"b$i\"; linux,code = <$code>; gpios = <&bench $i 0>; };"
        i=$((i + 1))
    done
    echo '}; };'
} >"$out/guest.dts"
dtc -q -I dts -O dtb -o "$out/guest.dtb" "$out/guest.dts"
# The guest's clock counts instructions, so a busy host doesn't show in the times.
timeout 120 qemu-system-aarch64 "${machine[@]}" -icount shift=1,sleep=off -kernel "arch/arm64/boot/Image" \
    -initrd "$out/root.cpio" -dtb "$out/guest.dtb" -append 'console=ttyAMA0 quiet panic=-1' |
    tr -d '\r' | tee "$out/log"
grep -qx 'PASS gamepad guest' "$out/log"
! grep -E 'WARNING|BUG:|INFO:|Call trace' "$out/log" || false
