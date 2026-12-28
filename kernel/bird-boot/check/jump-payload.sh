#!/bin/sh
# Make a payload that birdjump can start on a unit without a loader write.
#
#     jump-payload.sh UBOOT_TGZ DIRECTORY [UBOOT_BIN]
#     jump-payload.sh - DIRECTORY
#
# birdjump enters 0x4a000000 after Linux has switched the card off, so the
# payload starts with first-stage.c, which sets the card up, and then enters
# bird-boot. With UBOOT_BIN it is the lab form (lab.h) for trial.py: it reads its
# files and that U-Boot from a file on the data partition. Without it bird-boot
# starts the card's own build and has no U-Boot behind it: whatever it hands to
# U-Boot fails its checksum, and the watchdog restarts into the card's own
# loader, in its safe mode. "-" builds nothing and takes the bird-boot that is
# in DIRECTORY, to try the exact one of a loader file. Writes DIRECTORY/jump.bin.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)
[ $# = 2 ] || [ $# = 3 ] || { sed -n '3,5p' "$0" >&2; exit 2; }
cc=${CROSS_COMPILE:-aarch64-linux-gnu-}gcc
objcopy=${CROSS_COMPILE:-aarch64-linux-gnu-}objcopy
nm=${CROSS_COMPILE:-aarch64-linux-gnu-}nm
if [ "$1" != - ]; then
    mkdir -p "$2"
    if [ $# = 3 ]; then
        "$here/../build.sh" "$1" "$3" lab "$2"
    else
        echo none >"$2/no-uboot"
        "$here/../build.sh" "$1" "$2/no-uboot" 1 "$2"
        rm -f "$2/no-uboot" "$2/uboot.bin"
    fi
fi
entry=0x$($nm -n "$2/bird-boot.elf" | awk '$3 == "begin" { print $1; exit }')
$cc -O2 -ffreestanding -nostdlib -static -mgeneral-regs-only -mstrict-align -fno-stack-protector -DENTRY="$entry" -DFROM_MEMORY \
    -Wl,-e,begin,-Ttext=0x4a080000,--build-id=none "$here/first-stage.c" -o "$2/stage.elf"
$objcopy -O binary "$2/stage.elf" "$2/stage.bin"
python3 -I - "$2" "0x$($nm "$2/stage.elf" | awk '$3 == "begin" { print $1 }')" <<'PY'
import pathlib, struct, sys
out, begin = pathlib.Path(sys.argv[1]), int(sys.argv[2], 16)
boot, stage = (out / 'bird-boot.bin').read_bytes() + (out / 'bird-boot.dtb').read_bytes(), (out / 'stage.bin').read_bytes()
image = bytearray(boot.ljust(0x80000, b'\0') + stage)
struct.pack_into('<I', image, 0, 0x14000000 | (begin - 0x4a000000) >> 2)    # b begin
(out / 'jump.bin').write_bytes(image.ljust((len(image) + 63) & ~63, b'\0'))
PY
rm -f "$2/stage.bin"
ls -l "$2/jump.bin"
