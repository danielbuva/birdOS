#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
src=${1:?usage: configure.sh SOURCE BUILD [cmake options...]}
build=${2:?missing build directory}
shift 2
cmake -G Ninja -S "$src" -B "$build" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG -ffunction-sections" \
    -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG -ffunction-sections" \
    -DCMAKE_EXE_LINKER_FLAGS="-Wl,--no-as-needed ${BIRD_LINK_FLAGS:-}" \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DCMAKE_DISABLE_FIND_PACKAGE_{Fontconfig,X11}=ON \
    -DBUILD_SHARED_LIBS=OFF -DUNITTEST=ON -DSIMULATOR=OFF -DHEADLESS=ON \
    -DHEADLESS_CROSS=ON -DUSE_DISCORD=OFF -DUSE_CCACHE=OFF -DUSING_FBDEV=ON \
    -DUSING_EGL=OFF -DUSING_GLES2=ON -DARM_NO_VULKAN=ON -DVULKAN=OFF \
    -DUSE_VULKAN_DISPLAY_KHR=OFF -DUSING_X11_VULKAN=OFF -DUSE_WAYLAND_WSI=OFF \
    -DPPSSPP_NO_X11=ON -DUSE_SYSTEM_LIBPNG=ON "$@"
