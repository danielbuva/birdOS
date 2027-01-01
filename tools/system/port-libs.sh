#!/bin/bash
# Legacy port ABIs for usr/lib/compat, and in base/ the three pieces that ports
# expect any system to have. No new headers or runtime search paths in the base.
set -euo pipefail
export SOURCE_DATE_EPOCH=1794939800 BR2_DL_DIR=/work/cache
deps=(cairo pango libgpg-error libgcrypt xlib_libXfixes mpg123 libvdpau speex
      libtheora lame libgsm openjpeg wavpack zip sdl2_gfx)
opts=(BR2_PACKAGE_CAIRO_PNG=y BR2_PACKAGE_CAIRO_ZLIB=y)
for p in "${deps[@]}"; do opts+=("BR2_PACKAGE_${p^^}=y"); done
if [[ $1 == fetch-providers ]]; then
    make -C /work/root "${opts[@]}" "${deps[@]/%/-source}"
    cd /work/cache
    exec sha256sum -c /recipe/ports.sha256
fi

# /base is the read-only SDK volume. Buildroot records absolute paths.
# Copy its sysroot and reuse installed prerequisites from the same build.
cd /work
test ! -e /publish/port-libs
# Buildroot opens a per-package .lock even for a verified offline hit.
# Keep those locks private. A cache populated by copying just the pinned
# archives has no lock files, and the SDK must remain read-only.
(cd /base/cache && sha256sum --quiet -c /base/root/archives.sha256)
mkdir cache
while read -r digest file; do
    mkdir -p "cache/${file%/*}"
    ln -s "/base/cache/$file" "cache/$file"
done </recipe/ports.sha256
(cd cache && sha256sum -c /recipe/ports.sha256)
(cd /base/providers && sha256sum --quiet -c manifest.sha256)
mkdir -p root/build root/images
cp -a /base/fresh .
cp -a /base/root/{.config,.br2-external*,host,staging,Makefile,target} root/
for t in /base/root/build/*; do
    if [[ -e $t/.stamp_installed || ${t##*/} == buildroot-config ]]; then
        ln -s "$t" root/build/
    fi
done
make -C root "${opts[@]}" "${deps[@]}"
# The individual package targets append rows and do not write the manifest
# header. Prepare the fresh legal-info directory before those targets run.
make -C root "${opts[@]}" legal-info-prepare
make -C root "${opts[@]}" "${deps[@]/%/-legal-info}"
# The legacy SoX resampler uses OpenMP. Build just its runtime with
# the pinned compiler sources, without changing compiler defaults.
export PATH=/work/root/host/bin:$PATH
gcc=/base/root/build/gcc-final-14.4.0
mkdir gomp
(
    cd gomp
    CFLAGS="-O2 -mcpu=cortex-a53" "$gcc/libgomp/configure" --prefix=/usr \
        --host=aarch64-birdos-linux-gnu --build=aarch64-linux-gnu \
        --enable-shared --disable-static --disable-multilib --enable-tls
    make -j4
)
# PortMaster's LOVE runtime, its patcher and its opening picture need OpenAL.
# Play through PipeWire only and leave out the 3D headphone tables. The removed
# line waits for a step that builds those tables.
(
    mkdir openal
    tar -xzf /inputs/providers/openal-soft.tgz --strip-components=1 -C openal
    cd openal
    sed -i '/^add_dependencies(${IMPL_TARGET} ${HRTF_DATA_TARGETS})$/d' CMakeLists.txt
    export CMAKE_EXPORT_COMPILE_COMMANDS=ON
    cmake -S . -B build -G Ninja \
        -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
        -DCMAKE_C_FLAGS_RELEASE="-O3 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O3 -DNDEBUG" \
        -DALSOFT_{UTILS,EXAMPLES,TESTS,INSTALL_CONFIG,INSTALL_HRTF_DATA}=OFF \
        -DALSOFT_{INSTALL_AMBDEC_PRESETS,EMBED_HRTF_DATA,RTKIT,DLOPEN}=OFF \
        -DALSOFT_{UPDATE_BUILD_VERSION,BACKEND_ALSA,BACKEND_OSS}=OFF \
        -DALSOFT_BACKEND_{PULSEAUDIO,WAVE,SDL2,SNDIO,JACK,PORTAUDIO}=OFF \
        -DALSOFT_{NO_CONFIG_UTIL,BACKEND_PIPEWIRE,REQUIRE_PIPEWIRE}=ON
    python3 -B /recipe/opt-check.py build 3
    ninja -C build -j4
)
mkdir -p out/lib out/base/{bin,lib} out/licenses/{gcc,openal-soft}
cp openal/{COPYING,BSD-3Clause,LICENSE-pffft} out/licenses/openal-soft/
cp "$gcc"/COPYING{3,.RUNTIME} out/licenses/gcc
cp -a root/legal-info/licenses/. out/licenses/
cp root/legal-info/manifest.csv out/manifest.csv
cp /base/root/legal-info/host-manifest.csv out/host-manifest.csv
lib=root/target/usr/lib
old=/base/providers/root/usr/lib/compat
# Fail closed on an ABI change, including older symbol versions or data size.
exports() {
    readelf -W --dyn-syms "$1" |
        awk '$7 != "UND" && $5 ~ /^(GLOBAL|WEAK)$/ {print $8, $4, ($4 == "OBJECT" ? $3 : "-")}' | LC_ALL=C sort -u
}
for name in libcom_err.so.2 liblzma.so.5 libogg.so.0 libopus.so.0 \
        libtheoradec.so.1 libtheoraenc.so.1 libgsm.so.1 libmp3lame.so.0 libopenjp2.so.7 libwavpack.so.1; do
    exports "$old/$name" >old.exports
    exports "$lib/$name" >new.exports
    test -s old.exports
    LC_ALL=C comm -23 old.exports new.exports >missing
    if test -s missing; then echo "$name lost exports"; cat missing; exit 1; fi
done
for name in libcom_err.so.2 liblzma.so.5 libogg.so.0 libopus.so.0; do
    ln -s "../$name" "out/lib/$name"
done
for name in libtheoradec.so.1 libtheoraenc.so.1 libgsm.so.1 libmp3lame.so.0 libopenjp2.so.7 libwavpack.so.1 \
    libXfixes.so.3 libcairo.so.2 libgcrypt.so.20 libgpg-error.so.0 libmpg123.so.0 libpango-1.0.so.0 \
    libpangocairo-1.0.so.0 libpangoft2-1.0.so.0 libspeex.so.1 libvdpau.so.1 libgomp.so.1; do
    src=$lib/$name
    if [[ $name = libgomp.so.1 ]]; then src=gomp/.libs/$name; fi
    dest=out/lib/$name
    cp -L "$src" "$dest"
    patchelf --remove-rpath "$dest"
    aarch64-linux-strip --strip-unneeded "$dest"
    test "$(patchelf --print-soname "$dest")" = "$name"
    test -z "$(patchelf --print-rpath "$dest")"
done
for name in libopenal.so.1 libSDL2_gfx-1.0.so.0; do
    src=$lib/$name
    if [[ $name = libopenal.so.1 ]]; then src=openal/build/$name; fi
    dest=out/base/lib/$name
    cp -L "$src" "$dest"
    patchelf --remove-rpath "$dest"
    aarch64-linux-strip --strip-unneeded "$dest"
    test "$(patchelf --print-soname "$dest")" = "$name"
    test -z "$(patchelf --print-rpath "$dest")"
done
cp root/target/usr/bin/zip out/base/bin/
aarch64-linux-strip out/base/bin/zip
# The base already has everything these three load.
for file in out/base/{bin,lib}/*; do
    for need in $(patchelf --print-needed "$file"); do
        test -e "/base/root/target/usr/lib/$need" || test -e "/base/root/target/lib/$need"
    done
done
(cd out && find . -type f -print0 | sort -z | xargs -0 sha256sum >../manifest.sha256)
mv manifest.sha256 out/
cp -a out /publish/port-libs
