#!/bin/sh
# In the pinned build container, link the guest test to the candidate's
# unrelocated code. Never include test bytes in the bootloader itself.
set -eu
sed -n '/^[[:space:]]*temp = map_sysmem(ld, 0);/,/^[[:space:]]*images->ep = relocated_addr;/p' cmd/booti.c |
    sed '/bird_detail(BIRD_DECODE_BEGIN);/d;/bird_tick(BIRD_T_DECOMP);/d;$d' >/tmp/placement.inc
[ "$(grep -c 'memmove(' /tmp/placement.inc)" = 2 ]
grep -q 'booti_setup(ld,' /tmp/placement.inc
"$CROSS_COMPILE"nm u-boot >/tmp/uboot.nm
flags=
copy=
if [ "${BIRD_OUTPUT:-}" = --headroom ] || [ "${BIRD_OUTPUT:-}" = --profile-inline ] ||
   [ "${BIRD_OUTPUT:-}" = --profile-init ] || [ "$1" = ticks ]; then
    case "$1" in
        control|ticks) flags=-DONE_COPY; copy=memmove ;;
        wide) flags="-DONE_COPY -DWIDE"; copy=memmove ;;
        direct|inline|timed|early) flags=-DWIDE ;;
    esac
fi
for name in image_decomp_type ulz4fn booti_setup $copy; do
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
"$CROSS_COMPILE"gcc $flags -O2 -nostdlib -static -ffreestanding -fno-stack-protector \
    -fno-pic -mgeneral-regs-only -I/tmp -Wl,--build-id=none,-T,/tmp/placement.ld \
    /recipe/test-direct.c -o /tmp/placement
"$CROSS_COMPILE"objcopy -O binary /tmp/placement "/result/test-${1:-direct}.bin"
