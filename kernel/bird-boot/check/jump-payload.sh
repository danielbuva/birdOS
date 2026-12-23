#!/bin/sh
# Make a payload that birdjump can start on a unit without a loader write.
#
#     jump-payload.sh UBOOT_TGZ DIRECTORY
#
# birdjump enters 0x4a000000 after Linux has switched the card off, so the
# payload starts with first-stage.c, which sets the card up, and then enters
# bird-boot. There is no U-Boot behind this one: whatever bird-boot hands to
# U-Boot fails its checksum, and the watchdog restarts into the card's own
# loader, in its safe mode. Writes DIRECTORY/jump.bin.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)
[ $# = 2 ] || { sed -n '3,4p' "$0" >&2; exit 2; }
cc=${CROSS_COMPILE:-aarch64-linux-gnu-}gcc
objcopy=${CROSS_COMPILE:-aarch64-linux-gnu-}objcopy
nm=${CROSS_COMPILE:-aarch64-linux-gnu-}nm
mkdir -p "$2"
echo none >"$2/no-uboot"
"$here/../build.sh" "$1" "$2/no-uboot" 1 "$2"
entry=0x$($nm "$2/bird-boot.elf" | awk '$3 == "begin" { print $1 }')
$cc -O2 -ffreestanding -nostdlib -static -mgeneral-regs-only -mstrict-align -fno-stack-protector -DENTRY="$entry" \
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
rm -f "$2/no-uboot" "$2/uboot.bin" "$2/stage.bin"
ls -l "$2/jump.bin"
