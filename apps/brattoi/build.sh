#!/bin/bash
# Fill the app folder $1. Run by tools/apps/app.py in a folder that holds each
# source of upstream.tsv, patched. Needs cmake and aarch64-linux-gnu-gcc and g++.
set -euo pipefail
out=$1
recipe=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
jobs=${JOBS:-$(nproc 2>/dev/null || echo 4)}
# Only the handheld's libraries: a build host's x86 ones are found by name and don't link.
export PKG_CONFIG_LIBDIR=/usr/aarch64-linux-gnu/lib/pkgconfig:/usr/lib/aarch64-linux-gnu/pkgconfig
cross=(-DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64
	-DCMAKE_C_COMPILER=aarch64-linux-gnu-gcc -DCMAKE_CXX_COMPILER=aarch64-linux-gnu-g++
	-DCMAKE_BUILD_TYPE=Release)

# The engine: one static program, tuned for the handheld's four Cortex-A53.
cmake -S llama -B build/llama "${cross[@]}" -DGGML_NATIVE=OFF -DGGML_CPU_ARM_ARCH= \
	-DCMAKE_C_FLAGS=-mcpu=cortex-a53 -DCMAKE_CXX_FLAGS=-mcpu=cortex-a53 \
	-DCMAKE_EXE_LINKER_FLAGS=-static -DBUILD_SHARED_LIBS=OFF -DGGML_OPENMP=OFF \
	-DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build/llama -j"$jobs" --target llama-completion

# SDL2_ttf with its own FreeType. SDL2 is built only to link against: birdOS has it.
cmake -S sdl -B build/sdl "${cross[@]}" -DSDL_STATIC=OFF -DSDL_TEST=OFF -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_LIBSAMPLERATE=OFF
cmake --build build/sdl -j"$jobs"
cmake --install build/sdl --prefix "$PWD/build/sysroot"
cmake -S ttf -B build/ttf "${cross[@]}" -DSDL2_DIR="$PWD/build/sysroot/lib/cmake/SDL2" \
	-DSDL2TTF_VENDORED=ON -DSDL2TTF_HARFBUZZ=OFF -DSDL2TTF_SAMPLES=OFF
cmake --build build/ttf -j"$jobs"

mkdir -p "$out/bin" "$out/lib" "$out/LICENSES"
aarch64-linux-gnu-strip -o "$out/bin/llama-completion" build/llama/bin/llama-completion
aarch64-linux-gnu-strip -o "$out/lib/libSDL2_ttf-2.0.so.0" "$(readlink -f build/ttf/libSDL2_ttf-2.0.so.0)"
cp brattoi/{art,ask,chat,gui,models,sdl}.py brattoi/models.json "$out/"
cp "$recipe/help.jsonl" "$out/"
install -m 755 "$recipe/birdos.py" "$out/birdos.py"
cp font/ttf/DejaVuSans.ttf "$out/"
cp brattoi/LICENSE "$out/LICENSES/Brattoi.txt"
cp brattoi/THIRD_PARTY.md "$out/LICENSES/Brattoi-third-party.md"
cp llama/LICENSE "$out/LICENSES/llama.cpp.txt"
cp ttf/LICENSE.txt "$out/LICENSES/SDL2_ttf.txt"
cp ttf/external/freetype/docs/FTL.TXT "$out/LICENSES/FreeType.txt"
cp font/LICENSE "$out/LICENSES/DejaVu.txt"
