#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
cd "$(dirname "$0")"
: "${CC:=clang}" "${LD:=ld.lld}" "${OBJCOPY:=llvm-objcopy}" "${PYTHON:=python3}"
out=${1:-.}
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cflags="-ffreestanding -fno-builtin -fno-unwind-tables -fno-asynchronous-unwind-tables -Os -Wall -Wextra"
compile9() { "$CC" --target=arm-none-eabi -mcpu=arm946e-s -marm $cflags -c "$1" -o "$2"; }
compile7() { "$CC" --target=arm-none-eabi -mcpu=arm7tdmi -marm $cflags -c "$1" -o "$2"; }
compile9 start9.S "$tmp/start9.o"
compile7 start7.S "$tmp/start7.o"
compile7 idle7.c "$tmp/idle7.o"
compile7 audio7.c "$tmp/audio7.o"
for arm7 in idle7 audio7; do
 "$LD" -T link7.ld "$tmp/start7.o" "$tmp/$arm7.o" -o "$tmp/$arm7.elf"
 "$OBJCOPY" -O binary "$tmp/$arm7.elf" "$tmp/$arm7.bin"
done
"$CC" --target=arm-none-eabi -mcpu=arm946e-s -mthumb $cflags -c cpu_thumb.c -o "$tmp/cpu_thumb.o"
for program in cpu geometry graphics2d capture capture_profile audio9; do
 compile9 "$program.c" "$tmp/$program.o"
 case "$program" in
 cpu) set -- "$tmp/cpu_thumb.o"; arm7=idle7; name=cpu ;;
 audio9) set --; arm7=audio7; name=audio ;;
 capture_profile) set --; arm7=idle7; name=blend ;;
 *) set --; arm7=idle7; name=$program ;;
 esac
 "$LD" -T link9.ld "$tmp/start9.o" "$tmp/$program.o" "$@" -o "$tmp/$program.elf"
 "$OBJCOPY" -O binary "$tmp/$program.elf" "$tmp/$program.bin"
 "$PYTHON" pack.py "$name" "$tmp/$program.bin" "$tmp/$arm7.bin" "$out/$name.nds"
done
