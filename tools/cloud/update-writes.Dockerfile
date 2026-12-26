# check-update-writes.py with real builds. Built and run by update-writes-docker.sh.
ARG BASE=ubuntu:24.04
ARG GUEST=ubuntu:24.04

# The guest's own Python, OpenSSL and BusyBox are always AArch64.
FROM --platform=linux/arm64 $GUEST AS guest
RUN apt-get update -q && apt-get install -yq --no-install-recommends python3 openssl busybox-static

FROM $BASE AS sources
RUN apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -yq --no-install-recommends \
    bc bison build-essential ca-certificates clang cpio curl device-tree-compiler dosfstools exfatprogs flex \
    gcc-aarch64-linux-gnu git libc6-dev-arm64-cross libfdt-dev libglib2.0-dev libgnutls28-dev libssl-dev lld llvm \
    mtools ninja-build openssl patch pkg-config python3 python3-dev python3-setuptools python3-venv \
    qemu-system-arm swig xz-utils zlib1g-dev zstd

# Linux 7.0.11 with birdOS's exFAT patches, for the guest that runs the updater.
FROM sources AS linux
COPY kernel/rocknix/trim/exfat-dir-plug.patch tools/system/exfat-rename.patch tools/system/exfat-replace.patch \
    tools/system/exfat-new-file.patch \
    tools/system/exfat-deleted-name.patch tools/system/exfat-chain-first.patch \
    tools/cloud/grow-guest.config tools/cloud/update-guest.config /in/
RUN git init -q /linux && cd /linux && \
    git fetch -q --depth 1 https://gitlab.com/linux-kernel/stable.git bb532bfaf7919c7c98caab81864e9ce2646e11e3 && \
    git checkout -q FETCH_HEAD && \
    patch -p1 --fuzz=0 </in/exfat-dir-plug.patch && patch -p1 --fuzz=0 </in/exfat-rename.patch && \
    patch -p1 --fuzz=0 </in/exfat-replace.patch && patch -p1 --fuzz=0 </in/exfat-new-file.patch && \
    patch -p1 --fuzz=0 </in/exfat-deleted-name.patch && patch -p1 --fuzz=0 </in/exfat-chain-first.patch && \
    cat /in/*.config >/in/all && KCONFIG_ALLCONFIG=/in/all make -s ARCH=arm64 LLVM=1 allnoconfig && \
    make -s -j"$(nproc)" ARCH=arm64 LLVM=1 Image && install -D arch/arm64/boot/Image /out/Image && rm -rf /linux

# The emulated handheld, and our U-Boot proper for it.
FROM sources AS board
COPY tools/cloud/h700-qemu.patch /in/
RUN mkdir /qemu && cd /qemu && \
    curl -fsSL -o /in/qemu.tgz https://github.com/qemu/qemu/archive/refs/tags/v8.2.2.tar.gz && \
    echo "6a3147de6c3158086d220cd2b3b01636238913c60cfdf3047ffdcfe47124c54a  /in/qemu.tgz" | sha256sum -c - && \
    tar -xzf /in/qemu.tgz --strip-components=1 && patch -p1 --fuzz=0 </in/h700-qemu.patch && \
    git clone -q https://gitlab.com/qemu-project/keycodemapdb.git subprojects/keycodemapdb && \
    git -C subprojects/keycodemapdb checkout -q f5772a62ec52591ff6870b7e8ef32482371f22c6 && \
    mkdir build && cd build && ../configure --python=/usr/bin/python3 --target-list=aarch64-softmmu \
        --without-default-features --enable-tcg --enable-fdt=system && \
    ninja qemu-system-aarch64 && install -Ds qemu-system-aarch64 /out/qemu-h700 && rm -rf /qemu
COPY kernel/uboot-fast /repo/kernel/uboot-fast
COPY kernel/rocknix/transform-uboot-fixed-xor-kernel.py /repo/kernel/rocknix/
COPY tools/cloud/build-proper.sh /repo/tools/cloud/
RUN curl -fsSL -o /in/uboot.tgz https://github.com/u-boot/u-boot/archive/refs/tags/v2026.01.tar.gz && \
    bash /repo/tools/cloud/build-proper.sh /in/uboot.tgz /uboot panel-wake && \
    install -D /uboot/u-boot-dtb.bin /out/uboot/u-boot-dtb.bin && \
    install -D /uboot/spl/sunxi-spl.bin /out/uboot/spl/sunxi-spl.bin && rm -rf /uboot

FROM sources
RUN apt-get update -q && apt-get install -yq --no-install-recommends file
COPY --from=guest /usr/bin /guest/usr/bin
COPY --from=guest /usr/lib /guest/usr/lib
COPY --from=linux /out /inputs
COPY --from=board /out /inputs
ENV PYTHONDONTWRITEBYTECODE=1 CLANG=/usr/bin/clang LLD=/usr/bin/ld.lld READELF=/usr/bin/llvm-readelf CC=clang
