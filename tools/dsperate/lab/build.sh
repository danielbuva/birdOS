#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# build.sh ARCHIVE NEW_DIRECTORY [cmake options ...]
# CROSS=0 for a native build. THROUGH=state-arrays for the original series.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
ours=$(dirname "$lab")
read -r sha name url < "$ours/source.lock"
archive=$(realpath "${1:?Download $url as $name}")
out=${2:?Need a new output directory}
shift 2
printf '%s  %s\n' "$sha" "$archive" | sha256sum -c -
mkdir -p "$out"
out=$(cd "$out" && pwd)
mkdir "$out/src" "$out/build"
tar -xf "$archive" -C "$out/src" --strip-components=1 \
    --exclude='*/docs' --exclude='*/src/core/cheat/analog_db' \
    --exclude='*/scenes' --exclude='*/pgo'
(
    cd "$out/src"
    # Keep git apply rooted in the temporary source even inside another checkout.
    git init -q
    git apply --whitespace=nowarn "$ours/save-writer.patch"
    last=
    while read -r patch; do
        [[ $patch && $patch != '#'* ]] || continue
        git apply --whitespace=nowarn "$ours/$patch.patch"
        last=$patch
        if [[ $patch == "${THROUGH:-}" ]]; then break; fi
    done < "$ours/series"
    if [[ ${THROUGH:-} && $last != "$THROUGH" ]]; then echo "Unknown patch $THROUGH" >&2; exit 2; fi
    echo "Applied through $last"
)
opts=()
if [[ ${CROSS:-1} == 1 ]]; then
    opts+=(-DCMAKE_TOOLCHAIN_FILE="$out/src/cmake/aarch64-linux-gnu.cmake" -DDSPERATE_TUNE=-mcpu=cortex-a53)
fi
targets=(render3d_scenes again_scenes test_gpu test_gpu3d test_kernels dsperate-headless)
echo "include(\"$lab/drawing.cmake\")" >> "$out/src/tests/CMakeLists.txt"
echo "include(\"$lab/dispatch.cmake\")" >> "$out/src/tests/CMakeLists.txt"
echo "include(\"$lab/inspect.cmake\")" >> "$out/src/tests/CMakeLists.txt"
echo "include(\"$lab/texture.cmake\")" >> "$out/src/tests/CMakeLists.txt"
echo "include(\"$lab/handheld.cmake\")" >> "$out/src/tests/CMakeLists.txt"
if [[ ${LINK_CHECKS:-0} == 1 ]]; then
    echo "include(\"$lab/checks.cmake\")" >> "$out/src/tests/CMakeLists.txt"
fi
if [[ ${DRAWING_ONLY:-0} == 1 ]]; then
    targets=(drawing)
    if [[ ${TRAIN_TEXELS:-0} == 1 ]]; then targets+=(texture_cost); fi
    if [[ ${TRAIN_POOL:-0} == 1 ]]; then targets+=(dispatch); fi
else
    targets+=(raster_cost geometry_cost layers_cost display_cost varied_cost dispatch journal_cases workers order_cases fixed_cases segment_cases span_cases resolve_cases footprint coverage texture_cost texture_cases)
fi
cmake -S "$out/src" -B "$out/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DDSPERATE_SDL=OFF -DDSPERATE_VULKAN=OFF -DDSPERATE_WAYLAND=OFF "${opts[@]}" "$@"
ninja -C "$out/build" -j"${JOBS:-3}" "${targets[@]}"
