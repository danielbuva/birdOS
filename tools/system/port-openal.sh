#!/bin/bash
# Shared by the two hard-float builds of the port runtime.
# PipeWire owns the device. No HRTF data or dependency on its build.
set -euo pipefail
mkdir openal
tar -xzf /inputs/providers/openal-soft.tgz --strip-components=1 -C openal
cd openal
sed -i '/^add_dependencies(${IMPL_TARGET} ${HRTF_DATA_TARGETS})$/d' CMakeLists.txt
export CMAKE_EXPORT_COMPILE_COMMANDS=ON
cmake -S . -B build -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_SKIP_RPATH=ON -DCMAKE_INSTALL_PREFIX=/usr \
    -DCMAKE_C_FLAGS_RELEASE="-O3 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O3 -DNDEBUG" \
    -DALSOFT_{UTILS,EXAMPLES,TESTS,INSTALL_CONFIG,INSTALL_HRTF_DATA}=OFF \
    -DALSOFT_{INSTALL_AMBDEC_PRESETS,EMBED_HRTF_DATA,RTKIT,DLOPEN}=OFF \
    -DALSOFT_{UPDATE_BUILD_VERSION,BACKEND_ALSA,BACKEND_OSS}=OFF \
    -DALSOFT_BACKEND_{PULSEAUDIO,WAVE,SDL2,SNDIO,JACK,PORTAUDIO}=OFF \
    -DALSOFT_{NO_CONFIG_UTIL,BACKEND_PIPEWIRE,REQUIRE_PIPEWIRE}=ON
python3 -B /recipe/opt-check.py build 3
ninja -C build -j"${1:-4}"
