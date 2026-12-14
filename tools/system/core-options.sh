#!/bin/bash
# Called only for the reviewed providers in cores.sh. Use their own
# bundled headers and the same option switches as the target build.
set -euo pipefail
src=libretro.cpp
case "$1" in
    genesis_plus_gx)
        dir=libretro; inc=libretro/libretro-common/include; src=libretro.c
        flags=(-DBIRD_C_OPTIONS -DUSE_PER_SOUND_CHANNELS_CONFIG -DM68K_OVERCLOCK_SHIFT=20
               -DZ80_OVERCLOCK_SHIFT=20 -DHAVE_YM3438_CORE -DHAVE_OPLL_CORE)
        sed -i 's/\r$//' "$dir/libretro_core_options.h" ;;
    gambatte) dir=libgambatte/libretro; inc=libgambatte/libretro-common/include; flags=(-DHAVE_NETWORK) ;;
    beetle_pce_fast) dir=.; inc=libretro-common/include; flags=() ;;
    nestopia) dir=libretro; inc=libretro/libretro-common/include; flags=(-DBIRD_LEGACY_OPTIONS) ;;
    *) exit 2 ;;
esac
recipe=$(dirname "$0")
host=(/usr/bin/g++ -std=c++11 "-I$inc" "-I$dir" "${flags[@]}" "$recipe/core-options.cpp")
"${host[@]}" -o generate-options
./generate-options >"$dir/bird-options.h"
"${host[@]}" -DCHECK_TABLES -o check-options
./check-options
rm generate-options check-options
cd "$dir"
header=libretro_core_options.h
grep -qx '#include "libretro_core_options_intl.h"' "$header"
sed -i '/^#include "libretro_core_options_intl.h"/d; /^struct retro_core_options_v2 \*options_intl\[/,/^};/c#include "bird-options.h"' "$header"
grep -qx '#include "bird-options.h"' "$header"
sed -i 's/\boptions_intl\[language\]/bird_options(language)/g' "$header" "$src"
grep -q 'bird_options(language)' "$header"
