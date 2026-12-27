#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
sample="$(psp-config --pspsdk-path)/samples/gu/skinning/skinning.c"
printf '%s  %s\n' 056af75e1b067b9ecfad59644b098a9995c6dc9952be7cc3d30502c547e17b74 "$sample" | sha256sum -c -
mkdir -p "${1:?usage: loads/build.sh OUT}"
cd "$1"
cp "$here"/{Makefile,probe.h,calls.h,sas.h,textures.h,geometry.h,atrac.h} .
# Keep the sample and its copyright header local. Bound its run and feed audio.
sed -e '/^#include <pspuser.h>/a #include "probe.h"' \
    -e '/^[[:space:]]*SetupCallbacks();$/a\	signal_init();' \
    -e 's/for(;;)/for(; val < PICTURES;)/' \
    -e '/for(; val < PICTURES;)/,$ { /sceDisplayWaitVblankStart();/i\		signal_frame(val, val * 157);
    }' \
    "$sample" > skin.c
for load in integer vector skin draws textures sas calls geometry vag atrac; do
    if [[ $load != skin ]]; then cp "$here/load.c" "$load.c"; fi
    make TARGET="$load" MODE="${load^^}" "$load.elf"
done
test "$(psp-nm calls.elf | grep -Ec ' t fn[0-9a-f]{2}$')" = 256
