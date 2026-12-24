#!/bin/sh
# Teach a U-Boot source tree the kernel files that only bird-boot could read.
#
#     add.sh SOURCE BROTLI_TGZ
#
# Off: only the item small-kernel of uboot-fast/jump/build.sh and tools/cloud/build-proper.sh
# runs it, after every other item (README.md, "A smaller kernel file").
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)
echo "e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff  $2" | sha256sum -c - >/dev/null
brotli=$1/lib/bird-brotli
mkdir "$brotli"
tar -xzf "$2" -C "$brotli" --strip-components=2 brotli-1.1.0/c/common brotli-1.1.0/c/dec brotli-1.1.0/c/include
# As in ../build.sh: its memory comes from small-kernel.c and its word list stays out.
printf '%s\n' '#include <linux/compiler.h>' '#include <malloc.h>' '#include <stdlib.h>' '#include <string.h>' '#undef noinline' '#undef __always_inline' '#undef malloc' '#undef free' \
    '#define malloc(n) ((void)(n), NULL)' '#define free(p) ((void)(p))' >"$brotli/bird.h"
echo '#include <string.h>' >"$brotli/include/memory.h"
cat >"$brotli/Makefile" <<'MAKE'
ccflags-y += -I$(srctree)/lib/bird-brotli/include -include $(srctree)/lib/bird-brotli/bird.h -DBROTLI_EXTERNAL_DICTIONARY_DATA -w
obj-y += common/constants.o common/context.o common/dictionary.o common/platform.o common/shared_dictionary.o
obj-y += common/transform.o dec/bit_reader.o dec/decode.o dec/huffman.o dec/state.o
MAKE
cp "$here/small-kernel.c" "$here/../branch.h" "$here/../pair.h" "$here/../halves.h" "$1/board/sunxi/"
cp "$here/bird_small_kernel.h" "$1/include/"
patch -d "$1" -p1 --fuzz=0 -s <"$here/small-kernel.patch"
cat >>"$1/board/sunxi/Makefile" <<'MAKE'
obj-$(if $(CONFIG_XPL_BUILD),,y) += small-kernel.o
CFLAGS_small-kernel.o += -I$(srctree)/lib/bird-brotli/include
MAKE
printf '%s\n' 'ifndef CONFIG_XPL_BUILD' 'obj-y += bird-brotli/' endif >>"$1/lib/Makefile"
