#!/usr/bin/env bash
# Build the source-level DSP differential against the exact pinned prepared
# YabaSanshiro source. Neither source copy touches the caller's prepared tree.
# Native: check-saturn-dsp.sh PREPARED_SOURCE OUT
#         OUT/dsp-diff 1000000 1
# ARM64:  add cross-compiler and target flags after OUT; run OUT/dsp-diff via
#         the matching target runner. The optional second numeric argument
#         relaxes ONLY the full-RAM scan interval (default 1), never the
#         per-step struct or actual pending write comparison.
# Model:  OUT/dsp-diff ref 100000 and OUT/dsp-diff trial 100000 under cycles.c.
#         Compare the identical digest and function-attributed counts.
set -euo pipefail
if (($# < 2)); then echo "usage: $0 PREPARED_SOURCE OUT [CC [FLAGS...]]" >&2; exit 2; fi
src=$(realpath "$1")/yabause/src
out=$(realpath -m "$2")
cc=${3:-gcc}
if (($# >= 3)); then shift 3; else shift 2; fi
me=$(dirname "$(realpath "$0")")
[[ $(git hash-object "$src/scspdsp.c") = 9da943fd9b300102224a8c0655471049fc8f2f92 ]]
[[ $(git hash-object "$src/scspdsp.h") = c741245451d223c78846a3edde2285f6217cb209 ]]
# Use a new directory so no existing test object or result can be mistaken
# for the current source/build or overwritten inadvertently.
mkdir "$out"
mkdir -p "$out/trial/yabause/src"
cp "$src/scspdsp.c" "$out/reference.c"
cp "$src/scspdsp.c" "$out/trial/yabause/src/scspdsp.c"
patch -d "$out/trial" -p1 --fuzz=0 < "$me/../system/saturn-dsp-select.patch"
cp "$out/trial/yabause/src/scspdsp.c" "$out/candidate.c"
for file in reference candidate; do
    printf '\nu16 bird_dsp_int_to_float(u32 x) { return int_to_float(x); }\n' >>"$out/$file.c"
done
flags=(-std=gnu11 -O3 -fPIC -fno-lto -fno-tree-tail-merge -ffast-math -DNDEBUG
       -DHAVE_STDINT_H=1 -DHAVE_SYS_TYPES_H=1 -DHAVE_SYS_PARAM_H -DARCH_IS_LINUX=1
       -D__LIBRETRO__ -I"$src" -I"$src/libretro" -I"$src/libretro/libretro-common/include")
for arm in ref trial; do
    rename=()
    for sym in scsp_dsp ScspDspExec ScspDspAssembleGetValue ScspDspAssembleLine ScspDspAssembleFromFile ScspDspDisasm ScspDspDisassembleToFile bird_dsp_int_to_float; do
        rename+=("-D${sym}=${sym}_${arm}")
    done
    if [[ "$arm" = ref ]]; then file=reference; else file=candidate; fi
    "$cc" "${flags[@]}" "$@" "${rename[@]}" -c "$out/$file.c" -o "$out/$arm.o"
done
"$cc" "${flags[@]}" "$@" "$me/check-saturn-dsp.c" "$out/ref.o" "$out/trial.o" -o "$out/dsp-diff"
