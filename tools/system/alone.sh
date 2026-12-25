# SPDX-License-Identifier: GPL-2.0-or-later
# Programs in one file, for what stands between the menu and the first game:
# PID 1, the settings check and the device records. Linked with musl, so
# starting one reads that file from the card, not the loader and the C library
# as well. Sourced by console.sh, and by build.sh for the guest's PID 1.
alone_gcc=/work/root/host/bin/aarch64-birdos-linux-gnu-gcc
alone_musl=/work/musl-alone

# Once per volume and per state of what goes in: musl, its patches, the
# compiler and this recipe. early.sh's musl is the early archive's shared one.
alone_prepare() {
    local state
    state=$(
        cat /inputs/boot/musl-1.2.6.tar.gz /work/fresh/package/musl/*.patch \
            <("$alone_gcc" -v 2>&1) "${BASH_SOURCE[0]}" | sha256sum
    )
    [[ ! -e $alone_musl/complete || $(<"$alone_musl/complete") != "$state" ]] || return 0
    rm -rf "$alone_musl" /tmp/musl-alone
    mkdir /tmp/musl-alone
    tar xf /inputs/boot/musl-1.2.6.tar.gz -C /tmp/musl-alone --strip-components=1
    (
        cd /tmp/musl-alone
        for file in /work/fresh/package/musl/*.patch; do patch -s -p1 --fuzz=0 <"$file"; done
        # A static library needs the compiler's own ar: there is none under musl's name.
        CC="$alone_gcc" AR="${alone_gcc%gcc}ar" RANLIB="${alone_gcc%gcc}ranlib" CFLAGS='-mcpu=cortex-a53 -Os -fno-lto -ffunction-sections -fdata-sections' \
            ./configure --target=aarch64-linux-musl --enable-wrapper=gcc --disable-shared --prefix="$alone_musl"
        make -s -j4
        make -s install
    )
    for dir in asm asm-generic linux mtd; do
        ln -s "$("$alone_gcc" -print-sysroot)/usr/include/$dir" "$alone_musl/include/"
    done
    install -m644 /tmp/musl-alone/COPYRIGHT "$alone_musl/"
    rm -r /tmp/musl-alone
    echo "$state" >"$alone_musl/complete"
}

alone() {
    REALGCC=$alone_gcc "$alone_musl/bin/musl-gcc" -mcpu=cortex-a53 -std=gnu11 \
        -Wall -Wextra -Werror -Wno-missing-field-initializers -s -static -no-pie -fno-pie \
        -fno-asynchronous-unwind-tables -fno-unwind-tables -ffunction-sections -fdata-sections \
        -Wl,--gc-sections,--build-id=none,-z,noexecstack,-z,relro,-z,now "$@"
}
