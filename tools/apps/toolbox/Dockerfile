# Everything the recipes in apps/ need to build for the handheld, but the web
# browser's. tools/apps/release.sh makes and uses it.
#
# Ubuntu 24.04's compiler and C library (glibc 2.39) are older than birdOS's
# (2.41), so what they link runs there. musl is the system's own version with
# the security fixes the system takes (tools/system/boot.sources).
FROM golang@sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e AS go

FROM ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
COPY --from=go /usr/local/go /usr/local/go
ENV PATH=/usr/local/go/bin:/opt/musl/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin BIRD_TOOLBOX=1
RUN set -eu; \
    if [ "$(dpkg --print-architecture)" != arm64 ]; then \
        dpkg --add-architecture arm64; \
        sed -i "s/^Types: deb$/Types: deb\nArchitectures: amd64/" /etc/apt/sources.list.d/ubuntu.sources; \
        printf "Types: deb\nURIs: http://ports.ubuntu.com/ubuntu-ports\nSuites: noble noble-updates noble-security\nComponents: main universe\nArchitectures: arm64\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" >/etc/apt/sources.list.d/arm64.sources; \
    fi; \
    apt-get update -qq; \
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
        autoconf automake libtool bzip2 ca-certificates cmake curl file git make openssl patch perl pkg-config \
        python3 python3-pil squashfs-tools xz-utils gcc g++ libc6-dev \
        gcc-aarch64-linux-gnu g++-aarch64-linux-gnu libc6-dev-arm64-cross libsdl2-dev:arm64 libdrm-dev:arm64 \
        libssl-dev:arm64 libexpat1-dev:arm64 libopus-dev:arm64 libevdev-dev:arm64 >/dev/null; \
    cd /tmp; \
    # Installing these two would want an arm64 Python. Linking wants their files only.
    apt-get download -qq libpulse-dev:arm64 libpulse0:arm64 libcurl4-openssl-dev:arm64 libcurl4t64:arm64; \
    for p in lib*.deb; do dpkg -x "$p" /; done; \
    rm -rf lib*.deb /var/lib/apt/lists/*
COPY musl.sums /opt/
RUN set -eu; mkdir /tmp/musl; cd /tmp/musl; \
    while read -r sum name url; do curl -sSfL --retry 6 --retry-delay 5 -o "$name" "$url"; echo "$sum  $name" | sha256sum -c --quiet; done </opt/musl.sums; \
    tar xf musl.tar.gz --strip-components=1; \
    for p in *.patch; do patch -s -p1 --fuzz=0 <"$p"; done; \
    CC=aarch64-linux-gnu-gcc AR=aarch64-linux-gnu-ar RANLIB=aarch64-linux-gnu-ranlib \
        CFLAGS="-mcpu=cortex-a53 -Os -ffunction-sections -fdata-sections" \
        ./configure --target=aarch64-linux-musl --enable-wrapper=gcc --disable-shared --prefix=/opt/musl >/dev/null; \
    make -s -j"$(nproc)" install; \
    printf '#!/bin/sh\nREALGCC=aarch64-linux-gnu-gcc exec /opt/musl/bin/musl-gcc "$@"\n' >/opt/musl/bin/aarch64-linux-musl-gcc; \
    chmod 755 /opt/musl/bin/aarch64-linux-musl-gcc; \
    ln -s /usr/bin/aarch64-linux-gnu-ar /opt/musl/bin/aarch64-linux-musl-ar; \
    ln -s /usr/bin/aarch64-linux-gnu-ranlib /opt/musl/bin/aarch64-linux-musl-ranlib; \
    ln -s /usr/bin/aarch64-linux-gnu-gcc /opt/musl/bin/aarch64-birdos-linux-gnu-gcc; \
    for d in asm asm-generic linux mtd; do ln -s /usr/aarch64-linux-gnu/include/$d /opt/musl/include/$d; done; \
    cp COPYRIGHT /opt/musl/; cd /; rm -rf /tmp/musl
WORKDIR /work
