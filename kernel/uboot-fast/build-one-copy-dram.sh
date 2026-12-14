#!/bin/sh
# By default rebuild only SPL with the DRAM cache and retain the one-copy FIT.
# --quiet-set also builds cache-enabled quiet SPL and BL31 variants.
# --quiet-live tests the same logging changes on the live-probe baseline.
# --direct-lz4 KERNEL rebuilds the screened FIT and a direct output variant.
# --inline-lz4 KERNEL also rebuilds direct output with inline decoder copies.
# --headroom KERNEL builds the live-detection control and three 62 MiB trials.
# --profile-control adds counter readings to the control FIT for offline checks.
# --profile-inline compares the live inline FIT and its offline diagnostic.
# --profile-init adds pre- and post-relocation initialization boundaries.
# --profile-icache tests I-cache only during the measured board_init_f.
# Supply the pinned TF-A archive via ATF_SOURCE for --quiet-set.
# --clean-icache repeats the cache window without any timing probes.
# Optional environment overrides: ONE_COPY, ROCKNIX_SOURCE, TOOLCHAIN, OUT,
# DOCKER. TOOLCHAIN must be the accepted ROCKNIX H700 build toolchain.
set -eu

HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$HERE/../.." && pwd)
ONE_COPY=${ONE_COPY:-$ROOT/kernel/work/stage12-uboot-one-copy/bird-uboot-one-copy.bin}
ROCKNIX_SOURCE=${ROCKNIX_SOURCE:-$HOME/rocknix-distribution-20260701}
TOOLCHAIN=${TOOLCHAIN:-$HOME/rocknix-uboot-build-20260701/toolchain}
DOCKER=${DOCKER:-docker}
CONTAINER=ghcr.io/rocknix/rocknix-build@sha256:a360f7280ff4b87f2614dd6085336df287c3bc6f2fccd87c7f5673f5cef1daed
SOURCE=$ROCKNIX_SOURCE/sources/u-boot-DDR4/u-boot-DDR4-v2026.01.tar.gz

fail() { printf 'build-one-copy-dram: %s\n' "$*" >&2; exit 1; }
sha256() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | awk '{print $1}'
}
require_hash() {
    [ -f "$1" ] && [ "$(sha256 "$1")" = "$2" ] || fail "unexpected or missing input: $1"
}

MODE=${1:-}
case "$#:$MODE" in
1:--profile-control|1:--profile-inline|1:--profile-init|1:--profile-icache|1:--clean-icache|2:--direct-lz4|2:--inline-lz4|2:--headroom)
    OUT=${OUT:-$ROOT/kernel/work/bird-uboot-${MODE#--}}
    if [ "$#" = 2 ]; then
        KERNEL=$2
        [ -f "$KERNEL" ] || fail "missing LZ4 kernel: $KERNEL"
    fi
    recipe=$MODE
    if [ "$MODE" = --clean-icache ]; then recipe=--profile-inline; fi
    if [ "$MODE" = --profile-icache ]; then recipe=--profile-init; fi
    set -- --pull=never -e "BIRD_OUTPUT=$recipe" -e "BIRD_PROFILE=$MODE" -v "$ONE_COPY:/input/control.bin:ro" \
        -v "$ROOT/kernel/rocknix/patch-fit-root-timestamp.py:/input/time.py:ro" \
        -v "$ROOT/kernel/rocknix/transform-uboot-fixed-xor-kernel.py:/input/bound.py:ro"
    ;;
1:--quiet-set|1:--quiet-live)
    if [ "$MODE" = --quiet-live ]; then
        OUT=${OUT:-$ROOT/kernel/work/bird-uboot-quiet-live}
    else
        OUT=${OUT:-$ROOT/kernel/work/bird-uboot-quiet}
    fi
    ATF_SOURCE=${ATF_SOURCE:-$ROOT/kernel/work/atf-2.12.0.tar.gz}
    ATF_PATCH=$ROCKNIX_SOURCE/projects/ROCKNIX/packages/tools/atf/patches/H700/000-use-gcc-for-asm.patch
    require_hash "$ATF_SOURCE" 30abf4da07418ad0f840369c3e64dc6a0bc6a936d53a213ce10783f3d1a3430f
    require_hash "$ATF_PATCH" 35f6549d078fd11a9d9303436e9b981206c22350a1687d26d907a56858eaa1e1
    set -- --pull=never -e "BIRD_OUTPUT=$MODE" -v "$ATF_SOURCE:/input/atf.tar.gz:ro" -v "$ATF_PATCH:/input/atf.patch:ro"
    ;;
0:)
    OUT=${OUT:-$ROOT/kernel/work/bird-uboot-one-copy-dram}
    ;;
*) fail 'usage: build-one-copy-dram.sh [--profile-control | --profile-inline | --profile-init | --profile-icache | --clean-icache | --quiet-set | --quiet-live | --direct-lz4 KERNEL | --inline-lz4 KERNEL | --headroom KERNEL]' ;;
esac
[ ! -e "$OUT" ] && [ ! -L "$OUT" ] || fail "output exists: $OUT"
require_hash "$ONE_COPY" e739931c5f1e17724c46da492ae0a33fefc1347c01695aa09ccffbd4ec1775f7
require_hash "$SOURCE" 03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654
require_hash "$TOOLCHAIN/bin/aarch64-rocknix-linux-gnu-gcc-15.2.0" 088e5129e588d3491ee72d26c57e10637c6ebaeae083b6c4c50004401bd9996a
require_hash "$TOOLCHAIN/bin/host-gcc" ab0fa4da281340ca28206722afbe07e9c07ddd24cbc4a73a19fb56b58dd42c57

WORK=$(mktemp -d "$(dirname "$OUT")/.bird-uboot-dram.XXXXXX")
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
mkdir "$WORK/out"

"$DOCKER" run --rm --init --platform linux/amd64 --network none \
    --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:rw,exec,nosuid,size=2g \
    -v "$HERE:/recipe:ro" -v "$SOURCE:/input/u-boot.tar.gz:ro" \
    -v "$TOOLCHAIN:/work/build.ROCKNIX-H700.aarch64/toolchain:ro" \
    -v "$WORK/out:/result:rw" "$@" "$CONTAINER" sh -eu -c '
        TOOLCHAIN=/work/build.ROCKNIX-H700.aarch64/toolchain
        export TOOLCHAIN PATH=$TOOLCHAIN/bin:$PATH
        export ARCH=arm CROSS_COMPILE=aarch64-rocknix-linux-gnu- LDFLAGS=
        export SOURCE_DATE_EPOCH=1782880730 CCACHE_DISABLE=1 LC_ALL=C TZ=UTC DEBUG=0
        export _python_sysroot=$TOOLCHAIN _python_prefix=/ _python_exec_prefix=/
        mkdir -p /tmp/source
        tar -xzf /input/u-boot.tar.gz -C /tmp/source
        cd /tmp/source/u-boot-2026.01
        patch -p1 --fuzz=0 -s < /recipe/patches/0001-rocknix-dram_sun50i_h616.patch
        cp /recipe/base.config .config
        printf "%s\n" fdt_high=ffffffffffffffff initrd_high=ffffffffffffffff > board/sunxi/bird-rg34xx-sp-handoff.env

        build() {
            make -s -j6 HOSTCC=host-gcc HOSTCFLAGS="-I$TOOLCHAIN/include" \
                HOSTLDFLAGS="-Wl,-rpath,$TOOLCHAIN/lib -L$TOOLCHAIN/lib" \
                HOSTSTRIP=true CONFIG_MKIMAGE_DTC_PATH=scripts/dtc/dtc "$@"
        }
        build olddefconfig
        if [ -f /input/bound.py ]; then
            build tools
            dd if=/input/control.bin of=/tmp/control.itb bs=40960 skip=1 status=none
            tools/dumpimage -T flat_dt -p 1 -o /tmp/bl31.bin /tmp/control.itb
            echo "431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673  /tmp/bl31.bin" | sha256sum -c -
            python3 /input/bound.py include/configs/sunxi-common.h /tmp/layout.h
            # The screened change covered kernel_addr_r only. The separate
            # DFU RAM description still uses the original KERNEL_ADDR_R.
            sed "s/\"kernel_addr_r=\" KERNEL_ADDR_R/\"kernel_addr_r=0x40200000\"/" /tmp/layout.h >include/configs/sunxi-common.h
            modes="control direct"
            if [ "$BIRD_OUTPUT" = --inline-lz4 ]; then modes="$modes inline"; fi
            if [ "$BIRD_OUTPUT" = --headroom ]; then modes="control wide direct inline"; fi
            if [ "$BIRD_OUTPUT" = --profile-control ]; then modes="control ticks"; fi
            if [ "$BIRD_OUTPUT" = --profile-inline ] || [ "$BIRD_OUTPUT" = --profile-init ]; then
                sed -i "s/__stringify(0x10c014d)/__stringify(0x3e00000)/" include/configs/sunxi-common.h
                patch -p1 --fuzz=0 -s < /recipe/optional/0104-direct-lz4.patch
                # Headroom retained the 0105 frame bounds check through direct
                # and inline. Take only that hunk alongside the 0104 clamp.
                sed -n "/^--- a\/lib\/lz4_wrapper.c/,\$p" /recipe/optional/0105-headroom.patch >/tmp/frame.patch
                patch -p1 --fuzz=0 -s </tmp/frame.patch
                modes="inline timed"
                if [ "${BIRD_PROFILE:-}" = --clean-icache ]; then modes="inline early"; fi
            fi
            for mode in $modes; do
                if [ "$mode" = ticks ]; then
                    # 0002 also changes placement. Keep the original booti
                    # and insert just the measurements at its three sites.
                    cp cmd/booti.c /tmp/booti.base
                    patch -p1 --fuzz=0 -s < /recipe/patches/0002-bird-direct-booti-and-boot-ticks.patch
                    sed -e "/#include <bootm.h>/a #include <bird_boot_ticks.h>" \
                        -e "/ret = bootm_run_states(bmi, BOOTM_STATE_START);/i bird_tick(BIRD_T_BOOTI);" \
                        -e "/dest_end contains the uncompressed Image size/i bird_tick(BIRD_T_DECOMP);" \
                        -e "/^static int booti_start(/,/^}/s/^\treturn 0;/\tbird_tick(BIRD_T_SETUP);\n\treturn 0;/" \
                        /tmp/booti.base >cmd/booti.c
                    test "$(grep -c "^[[:space:]]*bird_tick(" cmd/booti.c)" = 3
                elif [ "$mode" = early ]; then
                    patch -p1 --fuzz=0 -s </recipe/optional/0109-clean-icache.patch
                elif [ "$mode" = timed ]; then
                    # Reuse the tick ABI, skip the historical placement change.
                    sed "/^diff --git a\/cmd\/booti.c /,/^diff --git a\/common\/board_f.c /{ /^diff --git a\/common\/board_f.c /!d; }" \
                        /recipe/patches/0002-bird-direct-booti-and-boot-ticks.patch >/tmp/timing.patch
                    patch -p1 --fuzz=0 -s </tmp/timing.patch
                    patch -p1 --fuzz=0 -s </recipe/optional/0106-inline-detail.patch
                    if [ "$BIRD_OUTPUT" = --profile-init ]; then
                        patch -p1 --fuzz=0 -s </recipe/optional/0107-init-detail.patch
                        if [ "$BIRD_PROFILE" = --profile-icache ]; then
                            patch -p1 --fuzz=0 -s </recipe/optional/0108-early-icache.patch
                        fi
                    fi
                elif [ "$mode" = wide ]; then
                    grep -q "KERNEL_COMP_SIZE  __stringify(0x10c014d)" include/configs/sunxi-common.h
                    sed -i "s/__stringify(0x10c014d)/__stringify(0x3e00000)/" include/configs/sunxi-common.h
                    cp cmd/booti.c /tmp/one-copy.c
                    patch -p1 --fuzz=0 -s < /recipe/optional/0105-headroom.patch
                elif [ "$mode" = direct ]; then
                    # 0104 applies its own output clamp to the original booti.
                    if [ "$BIRD_OUTPUT" = --headroom ]; then cp /tmp/one-copy.c cmd/booti.c; fi
                    patch -p1 --fuzz=0 -s < /recipe/optional/0104-direct-lz4.patch
                elif [ "$mode" = inline ]; then
                    # Only the post-relocation decoder uses these flags. Its
                    # source and destination are ordinary DRAM, never MMIO.
                    echo "CFLAGS_lz4_wrapper.o += -mno-strict-align -O2 -Dmemcpy=__builtin_memcpy -Dmemset=__builtin_memset" >>lib/Makefile
                fi
                build BL31=/tmp/bl31.bin
                cmp .config /recipe/base.config
                if [ "${BIRD_PROFILE:-}" = --clean-icache ]; then
                    "${CROSS_COMPILE}nm" -S u-boot | grep -E " (board_init_f|icache_enable|icache_disable|invalidate_icache_all|initcall_run_f|initf_dm|serial_init|dm_init_and_scan|board_init_r)$" >"/result/$mode.init"
                fi
                dd if=u-boot-sunxi-with-spl.bin of=/tmp/current.itb bs=40960 skip=1 status=none
                python3 /input/time.py /tmp/current.itb 1782880730 1782880744
                if [ "$mode" = control ]; then
                    cmp /tmp/current.itb /tmp/control.itb
                    echo "Exact one-copy FIT rebuild verified"
                fi
                if [ "$BIRD_OUTPUT" = --profile-control ]; then
                    "${CROSS_COMPILE}nm" u-boot | grep -E " (ulz4fn|memmove|memcpy|bird_tick.*)$" >"/result/$mode.map"
                elif [ "$BIRD_OUTPUT" = --profile-inline ] || [ "$BIRD_OUTPUT" = --profile-init ]; then
                    "${CROSS_COMPILE}nm" -S u-boot | grep -E " (ulz4fn|memmove|memcpy|sunxi_mmc_.*|mmc_read.*|fat_read.*|booti_setup|bird_tick.*)$" >"/result/$mode.map"
                elif [ "$BIRD_OUTPUT" = --headroom ]; then
                    "${CROSS_COMPILE}nm" -S u-boot | grep -E " (ulz4fn|memmove|memcpy)$" >"/result/$mode.map" || :
                fi
                if [ "$mode" != control ] || [ "$BIRD_OUTPUT" = --headroom ]; then
                    cp /tmp/current.itb "/result/$mode.itb"
                    sh /recipe/test-direct.sh "$mode"
                fi
            done
        fi
        build spl/sunxi-spl.bin
        cp spl/sunxi-spl.bin /result/control-spl.bin
        case "${BIRD_OUTPUT:-}" in --headroom|--profile-control|--profile-inline|--profile-init) exit 0 ;; esac
        if [ "${BIRD_OUTPUT:-}" != --quiet-live ]; then
            patch -p1 --fuzz=0 -s < /recipe/optional/0102-bird-dram-probe-once-cache.patch
            build spl/sunxi-spl.bin
            cp spl/sunxi-spl.bin /result/cache-spl.bin
        fi
        if [ -f /input/atf.tar.gz ]; then
            dram=spl/arch/arm/mach-sunxi/dram_sun50i_h616.o
            cp "$dram" /tmp/baseline-dram.o
            patch -p1 --fuzz=0 -s < /recipe/optional/0103-quiet-spl.patch
            scripts/config --disable SPL_BANNER_PRINT
            build olddefconfig
            build spl/sunxi-spl.bin
            cmp /tmp/baseline-dram.o "$dram"
            cp spl/sunxi-spl.bin /result/quiet-spl.bin

            cd /tmp/source
            tar -xzf /input/atf.tar.gz
            cd arm-trusted-firmware-2.12.0
            { cat /input/atf.patch; echo; } | patch -p1 --fuzz=0 -s
            unset ARCH
            export SOURCE_DATE_EPOCH=1782880651 CFLAGS=
            for level in 20 10; do
                make -s -j6 CC="${CROSS_COMPILE}gcc" PLAT=sun50i_h616 \
                    BUILD_STRING=20260601-266-g3e4ee5852e BUILD_BASE=build-$level LOG_LEVEL=$level bl31
                cp build-$level/sun50i_h616/release/bl31.bin /result/bl31-$level.bin
            done
        fi
    '

if [ "$MODE" = --profile-inline ] || [ "$MODE" = --profile-init ] || [ "$MODE" = --profile-icache ] || [ "$MODE" = --clean-icache ]; then
    require_hash "$WORK/out/control-spl.bin" 0bef5378bc25e4597512fc302f90fa6afe994e3eff09a7a6d16fc3e95b95f26c
    python3 -B "$HERE/inline_profile.py" "$WORK/out" "$MODE"
    mv "$WORK/out" "$OUT"
    exit 0
fi
if [ "$MODE" = --profile-control ]; then
    require_hash "$WORK/out/control-spl.bin" 0bef5378bc25e4597512fc302f90fa6afe994e3eff09a7a6d16fc3e95b95f26c
    require_hash "$WORK/out/ticks.itb" 7bc57410f8d0bae0edf1d6906bf3c000b46ce7b9d1cb3ba6e7c2eabbaa19652f
    require_hash "$WORK/out/test-ticks.bin" 03be4128c4771e7edaa6535ce397a327c3eb72e54dbabf15a1d4ff360d96a998
    mv "$WORK/out" "$OUT"
    exit 0
fi
if [ "$MODE" = --headroom ]; then
    python3 -B "$HERE/headroom.py" "$WORK/out" "$ONE_COPY" "$KERNEL"
    if [ "${BIRD_A53_ANALYZE:-1}" != 0 ] && [ -f "$ROOT/tools/a53/layout.py" ]; then
        python3 -B "$ROOT/tools/a53/layout.py" headroom "$WORK/out" >&2 ||
            printf 'warning: A53 loader analysis unavailable\n' >&2
    fi
    rm -f "$WORK/out/"*.map
    mv "$WORK/out" "$OUT"
    exit 0
fi
if [ "$MODE" = --quiet-live ]; then
    python3 -B "$HERE/assemble-quiet.py" "$WORK/out" "$ONE_COPY"
    mv "$WORK/out" "$OUT"
    exit 0
fi
python3 - "$HERE" "$WORK/out" "$ONE_COPY" <<'PY'
from importlib import import_module
from pathlib import Path
import sys

recipe, output, base = map(Path, sys.argv[1:])
sys.path.insert(0, str(recipe))
dram = import_module("bird-dram-cache")
(output / "bird-uboot-one-copy-dram.bin").write_bytes(
    dram.assemble(base.read_bytes(), (output / "control-spl.bin").read_bytes(),
                  (output / "cache-spl.bin").read_bytes())
)
PY
if [ "$MODE" = --direct-lz4 ] || [ "$MODE" = --inline-lz4 ]; then
    python3 -B "$HERE/assemble-direct.py" "$WORK/out" "$KERNEL"
    if [ "$MODE" = --inline-lz4 ]; then
        python3 -B "$HERE/assemble-direct.py" "$WORK/out" "$KERNEL" --inline
    fi
elif [ "$MODE" = --quiet-set ]; then
    python3 -B "$HERE/assemble-quiet.py" "$WORK/out"
fi
mv "$WORK/out" "$OUT"
printf 'Built %s\n' "$OUT/bird-uboot-one-copy-dram.bin"
sha256 "$OUT/bird-uboot-one-copy-dram.bin"
