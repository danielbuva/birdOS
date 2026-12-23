#!/bin/sh
# Compiles the menu with the launcher's own flags. usage: build.sh PACK_DIR OUT_DIR [extra clang flags]
# PACK_DIR holds slot-pack.h from bake.rs.
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
pack=$1 out=$2
shift 2
CLANG=${CLANG:-clang} LLD=${LLD:-ld.lld}
for kind in early final; do
	flag=
	[ $kind = final ] || flag=-DSLOT_EARLY
	"$CLANG" --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -ffreestanding -ffunction-sections -fdata-sections \
		-fno-stack-protector -mno-outline-atomics -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden \
		-nostdlib -Wall -Wextra -Werror -Wno-unused-function -I "$pack" $flag "$@" \
		-c "$here/../../launcher/slot-menu/slot-menu.c" -o "$out/slot-menu-$kind.o"
	"$LLD" -static --gc-sections --build-id=none -z noexecstack -s -e _start -o "$out/slot-menu-$kind" "$out/slot-menu-$kind.o"
	rm "$out/slot-menu-$kind.o"
done
