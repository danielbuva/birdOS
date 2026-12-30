#!/bin/bash
# app.py runs this in a folder that holds moonlight/ (patched), ffmpeg/ and curl/. $1 is the app folder.
# Built in a pinned Ubuntu 24.04 container (glibc 2.39, older than birdOS's 2.41), on x86-64 or arm64.
# OpenSSL, Expat, Opus and libevdev are linked in from Ubuntu's own packages; libdrm and libpulse
# come from birdOS.
set -euo pipefail
out=$(realpath "$1")
recipe=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
root=$(realpath "$recipe/../..")
image=ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
mkdir -p "$out/bin" "$out/LICENSES"

# The decoder's driver is asked through FFmpeg, with the patch that Films would use too
# (docs/VIDEO_DECODE.md). There is one copy of it.
patch -p1 --fuzz=0 --no-backup-if-mismatch -s -f -d ffmpeg -i "$root/tools/system/ffmpeg-v4l2-request.patch"

# The compile, the same in the toolbox (tools/apps/release.sh) and in a container of its own.
compile='
    cross=aarch64-linux-gnu
    lib=/usr/lib/$cross
    mkdir -p /tmp/ffmpeg /tmp/curl /tmp/moonlight /tmp/static
    export PKG_CONFIG_LIBDIR=/opt/lib/pkgconfig:$lib/pkgconfig:/usr/share/pkgconfig
    # Only what decodes the two formats a PC sends
    (cd /tmp/ffmpeg && /src/ffmpeg/configure --prefix=/opt --arch=aarch64 --cpu=cortex-a53 --target-os=linux \
        --enable-cross-compile --cross-prefix=$cross- --pkg-config=pkg-config \
        --disable-everything --disable-autodetect --disable-programs --disable-doc --disable-network \
        --disable-avformat --disable-avdevice --disable-avfilter --disable-swscale --disable-swresample \
        --enable-decoder=h264,hevc --enable-libdrm --enable-v4l2-request \
        --enable-hwaccel=h264_v4l2request,hevc_v4l2request --enable-static --enable-pic >/dev/null
     make -j"$(nproc)" install >/dev/null 2>&1) &
    ffmpeg=$!
    cat >/tmp/arm64.cmake <<T
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)
set(CMAKE_C_COMPILER $cross-gcc)
set(CMAKE_C_FLAGS_INIT "-mcpu=cortex-a53 -ffunction-sections -fdata-sections -w")
set(CMAKE_EXE_LINKER_FLAGS_INIT "-Wl,--gc-sections,--as-needed")
T
    options="-DCMAKE_TOOLCHAIN_FILE=/tmp/arm64.cmake -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF"
    # HTTP and HTTPS to the PC, nothing else
    cmake -S /src/curl -B /tmp/curl $options -DCMAKE_INSTALL_PREFIX=/opt -DBUILD_CURL_EXE=OFF \
        -DBUILD_LIBCURL_DOCS=OFF -DBUILD_MISC_DOCS=OFF -DENABLE_CURL_MANUAL=OFF -DBUILD_TESTING=OFF \
        -DCURL_USE_OPENSSL=ON -DOPENSSL_USE_STATIC_LIBS=ON -DCURL_USE_LIBPSL=OFF -DCURL_USE_LIBSSH2=OFF \
        -DUSE_NGHTTP2=OFF -DUSE_LIBIDN2=OFF -DCURL_ZLIB=OFF -DCURL_BROTLI=OFF -DCURL_ZSTD=OFF \
        $(printf -- "-DCURL_DISABLE_%s=ON " ALTSVC HSTS DICT DOH FILE FTP GOPHER IMAP IPFS LDAP MQTT POP3 PROXY \
            RTSP SMTP TELNET TFTP WEBSOCKETS) >/dev/null
    cmake --build /tmp/curl -j"$(nproc)" --target install >/dev/null
    wait $ffmpeg
    # The linker prefers a .so; a folder with only the .a files leaves it no choice
    for l in ssl crypto expat opus evdev; do ln -s $lib/lib$l.a /tmp/static/; done
    cmake -S /src/moonlight -B /tmp/moonlight $options \
        -DENABLE_SDL=OFF -DENABLE_X11=OFF -DENABLE_CEC=OFF -DENABLE_UDEV=OFF -DENABLE_DISCOVERY=OFF -DENABLE_DOCS=OFF \
        -DCMAKE_DISABLE_FIND_PACKAGE_ALSA=ON -DOPENSSL_USE_STATIC_LIBS=ON \
        -DCMAKE_PREFIX_PATH=/opt \
        -DEXPAT_LIBRARY=/tmp/static/libexpat.a -DOPUS_LIBRARY=/tmp/static/libopus.a \
        -DCMAKE_EXE_LINKER_FLAGS="-L/tmp/static -Wl,--gc-sections,--as-needed,--unresolved-symbols=ignore-in-shared-libs" >/dev/null
    cmake --build /tmp/moonlight -j"$(nproc)" >/dev/null
    $cross-strip -o /out/bin/moonlight /tmp/moonlight/moonlight
    compiler=$cross-gcc
    if [[ ${BIRD_DEVICE:-} = rg35xx?* ]]; then compiler=/birdos/tools/device/cc.sh; fi
    "$compiler" -mcpu=cortex-a53 -Os -std=gnu11 -s -Wall -Wextra -Werror -I/birdos/apps/kit -I/birdos/launcher \
        -o /out/bin/app /birdos/apps/moonlight/app.c /birdos/apps/moonlight/pc.c \
        /birdos/apps/kit/bird-kit.c /birdos/apps/kit/qrcodegen.c
    for p in libssl-dev libexpat1-dev libopus-dev libevdev-dev; do cp /usr/share/doc/$p/copyright /out/LICENSES/$p.txt; done
    # Which security fixes are in it
    dpkg-query -W -f "\${source:Package} \${Version}\n" \
        libssl-dev:arm64 libexpat1-dev:arm64 libopus-dev:arm64 libevdev-dev:arm64 | sort >/out/LICENSES/ubuntu-packages.txt
'
export compile

if [ -n "${BIRD_TOOLBOX:-}" ]; then
    ln -sfn "$PWD" /src
    ln -sfn "$out" /out
    ln -sfn "$root" /birdos
    bash -euc "$compile"
else
net=()
[ -z "${http_proxy:-}" ] || net=(--network host -e http_proxy)
if [[ ${BIRD_DEVICE:-} = rg35xx?* ]]; then net+=(-e BIRD_DEVICE); fi
docker run --rm ${net[@]+"${net[@]}"} -v "$PWD:/src" -v "$out:/out" -v "$root:/birdos:ro" -e compile -e OWNER="$(id -u):$(id -g)" \
    "$image" bash -euc '
    if [ "$(dpkg --print-architecture)" != arm64 ]; then
        # An x86 host takes the arm64 libraries from the ports mirror.
        dpkg --add-architecture arm64
        sed -i "s/^Types: deb$/Types: deb\nArchitectures: amd64/" /etc/apt/sources.list.d/ubuntu.sources
        printf "Types: deb\nURIs: http://ports.ubuntu.com/ubuntu-ports\nSuites: noble noble-updates noble-security\nComponents: main universe\nArchitectures: arm64\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" >/etc/apt/sources.list.d/arm64.sources
    fi
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
        cmake make patch pkg-config gcc-aarch64-linux-gnu libdrm-dev:arm64 \
        libssl-dev:arm64 libexpat1-dev:arm64 libopus-dev:arm64 libevdev-dev:arm64 >/dev/null 2>&1
    # Installing libpulse-dev would want an arm64 Python. Linking wants its files only.
    (cd /tmp && apt-get download -qq libpulse-dev:arm64 libpulse0:arm64 && for p in libpulse*.deb; do dpkg -x "$p" /; done)
    bash -euc "$compile"
    chown -R "$OWNER" /out /src
'
fi

cp moonlight/LICENSE "$out/LICENSES/Moonlight-GPL-3.0.txt"
cp ffmpeg/COPYING.LGPLv2.1 "$out/LICENSES/FFmpeg-LGPL-2.1.txt"
cp curl/COPYING "$out/LICENSES/curl.txt"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
sed -n '1,/\*\//p' "$root/apps/kit/qrcodegen.h" >"$out/LICENSES/qrcodegen-MIT.txt"
