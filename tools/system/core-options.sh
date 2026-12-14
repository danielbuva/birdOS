#!/bin/bash
# Called only for the reviewed C++ providers in cores.sh. Use their own
# bundled headers and the same option switches as the target build.
set -euo pipefail
case "$1" in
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
sed -i 's/\boptions_intl\[language\]/bird_options(language)/g' "$header" libretro.cpp
grep -q 'bird_options(language)' "$header"
