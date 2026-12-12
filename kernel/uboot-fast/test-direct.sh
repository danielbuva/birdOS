#!/bin/sh
# In the pinned build container, link the guest test to the candidate's
# unrelocated code. Never include test bytes in the bootloader itself.
set -eu
sed -n '/^[[:space:]]*temp = map_sysmem(ld, 0);/,/^[[:space:]]*images->ep = relocated_addr;/p' cmd/booti.c |
    sed '$d' >/tmp/placement.inc
[ "$(grep -c 'memmove(' /tmp/placement.inc)" = 2 ]
grep -q 'booti_setup(ld,' /tmp/placement.inc
"$CROSS_COMPILE"nm u-boot >/tmp/uboot.nm
for name in image_decomp_type ulz4fn booti_setup; do
    addr=$(awk -v name="$name" '$2 == "T" && $3 == name { print $1 }' /tmp/uboot.nm)
    [ -n "$addr" ]
    echo "$name = 0x$addr;"
done >/tmp/placement.ld
echo 'ENTRY(entry)
SECTIONS {
    . = 0x40080000;
    .text : { *(.text.entry) *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }
    .bss : { *(.bss*) }
}' >>/tmp/placement.ld
"$CROSS_COMPILE"gcc -O2 -nostdlib -static -ffreestanding -fno-stack-protector \
    -fno-pic -mgeneral-regs-only -I/tmp -Wl,--build-id=none,-T,/tmp/placement.ld \
    /recipe/test-direct.c -o /tmp/placement
"$CROSS_COMPILE"objcopy -O binary /tmp/placement "/result/test-${1:-direct}.bin"
