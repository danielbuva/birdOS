#!/bin/sh
# Build U-Boot proper payloads for the birdjump harness (README.md).
# Each VARIANT is NAME=ITEM[,ITEM...] on top of the historical inline loader
# (250f2996): ticks = counter ABI with 0106 and 0107,
# any other ITEM = patches/ITEM.patch, cfg:NAME=VALUE edits .config,
# env:NAME=VALUE adds a default environment line.
# The item `package` leaves out harness-watchdog.patch and also writes
# loader.bin: the control image's SPL and the new FIT, for the card gate in
# README.md. run.py refuses its payload.
# 0110 (docs/LPDDR3.md), alone or with 0103, also needs a new SPL. It is built
# from the plain tree with only those patches, after that tree has reproduced
# the control's SPL, and loader.bin then starts with it.
# `sleep` (docs/DEEP_SLEEP.md) takes BL31 from the file SLEEP_BL31 instead of
# the control. It needs `package`. Its loader is a candidate, never the
# current loader, until dani approves its digest.
# Outputs payload.bin, the linked ELF and nm map per variant. No raw area,
# selector or installer is produced. Every other variant gets
# harness-watchdog.patch, which run.py requires.
set -eu

HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
RECIPE=$(dirname "$HERE")
ROOT=$(CDPATH= cd -- "$RECIPE/../.." && pwd)
MAIN=${BIRD_MAIN:-$HOME/birdOS}
ONE_COPY=${ONE_COPY:-$MAIN/kernel/work/loader/control.bin}
ROCKNIX_SOURCE=${ROCKNIX_SOURCE:-$HOME/rocknix-distribution-20260701}
TOOLCHAIN=${TOOLCHAIN:-/Volumes/bird-rocknix-toolchain-20260701/toolchain}
CONTAINER=ghcr.io/rocknix/rocknix-build@sha256:a360f7280ff4b87f2614dd6085336df287c3bc6f2fccd87c7f5673f5cef1daed
SOURCE=$ROCKNIX_SOURCE/sources/u-boot-DDR4/u-boot-DDR4-v2026.01.tar.gz
OUT=${OUT:?set OUT to a directory}
fail() { printf 'jump build: %s\n' "$*" >&2; exit 1; }
sha() { shasum -a 256 "$1" | awk '{print $1}'; }
[ "$#" -gt 0 ] || fail 'usage: OUT=DIR build.sh NAME=ITEM[,ITEM] ...'
for spec in "$@"; do [ ! -e "$OUT/${spec%%=*}" ] || fail "variant exists: $OUT/${spec%%=*}"; done
[ "$(sha "$ONE_COPY")" = e739931c5f1e17724c46da492ae0a33fefc1347c01695aa09ccffbd4ec1775f7 ] || fail 'one-copy control'
[ "$(sha "$SOURCE")" = 03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654 ] || fail 'u-boot source'
[ "$(sha "$TOOLCHAIN/bin/aarch64-rocknix-linux-gnu-gcc-15.2.0")" = 088e5129e588d3491ee72d26c57e10637c6ebaeae083b6c4c50004401bd9996a ] || fail toolchain
case ",$(echo "$*" | tr ' =' ',,')," in
*,sleep,*) [ -f "${SLEEP_BL31:-}" ] || fail 'sleep needs SLEEP_BL31=FILE from sleep/build.sh' ;;
*) SLEEP_BL31= ;;
esac
for spec in "$@"; do
    case ",${spec#*=}," in *,sleep,*) case ",${spec#*=}," in *,package,*) ;; *) fail 'sleep needs package' ;; esac ;; esac
done
mkdir -p "$OUT"
# A long build must not pick up patches edited meanwhile.
rm -rf "$OUT/.patches"; cp -R "$HERE/patches" "$OUT/.patches"
docker run --rm --init --name "claude-boot-jump-$$" --platform linux/amd64 --network none \
    --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:rw,exec,nosuid,size=3g \
    -v "$RECIPE:/recipe:ro" -v "$OUT/.patches:/jump-patches:ro" -v "$SOURCE:/input/u-boot.tar.gz:ro" -v "$ONE_COPY:/input/control.bin:ro" \
    -v "$ROOT/kernel/rocknix/patch-fit-root-timestamp.py:/input/time.py:ro" \
    -v "$ROOT/kernel/rocknix/transform-uboot-fixed-xor-kernel.py:/input/bound.py:ro" \
    -v "$TOOLCHAIN:/work/build.ROCKNIX-H700.aarch64/toolchain:ro" \
    ${SLEEP_BL31:+-v "$SLEEP_BL31:/input/sleep-bl31.bin:ro"} \
    -v "$OUT:/result:rw" "$CONTAINER" sh -eu -c '
    TOOLCHAIN=/work/build.ROCKNIX-H700.aarch64/toolchain
    export TOOLCHAIN PATH=$TOOLCHAIN/bin:$PATH
    export ARCH=arm CROSS_COMPILE=aarch64-rocknix-linux-gnu- LDFLAGS=
    export SOURCE_DATE_EPOCH=1782880730 CCACHE_DISABLE=1 LC_ALL=C TZ=UTC DEBUG=0
    export _python_sysroot=$TOOLCHAIN _python_prefix=/ _python_exec_prefix=/
    build() {
        make -s -j8 HOSTCC=host-gcc HOSTCFLAGS="-I$TOOLCHAIN/include" \
            HOSTLDFLAGS="-Wl,-rpath,$TOOLCHAIN/lib -L$TOOLCHAIN/lib" \
            HOSTSTRIP=true CONFIG_MKIMAGE_DTC_PATH=scripts/dtc/dtc "$@"
    }
    prepare() {
        rm -rf /tmp/source; mkdir -p /tmp/source
        tar -xzf /input/u-boot.tar.gz -C /tmp/source
        cd /tmp/source/u-boot-2026.01
        patch -p1 --fuzz=0 -s < /recipe/patches/0001-rocknix-dram_sun50i_h616.patch
        cp /recipe/base.config .config
        printf "%s\n" fdt_high=ffffffffffffffff initrd_high=ffffffffffffffff > board/sunxi/bird-rg34xx-sp-handoff.env
        build olddefconfig
        build tools
        rm -f /tmp/layout.h
        python3 /input/bound.py include/configs/sunxi-common.h /tmp/layout.h
        sed "s/\"kernel_addr_r=\" KERNEL_ADDR_R/\"kernel_addr_r=0x40200000\"/" /tmp/layout.h >include/configs/sunxi-common.h
        sed -i "s/__stringify(0x10c014d)/__stringify(0x3e00000)/" include/configs/sunxi-common.h
        patch -p1 --fuzz=0 -s < /recipe/optional/0104-direct-lz4.patch
        sed -n "/^--- a\/lib\/lz4_wrapper.c/,\$p" /recipe/optional/0105-headroom.patch | patch -p1 --fuzz=0 -s
        echo "CFLAGS_lz4_wrapper.o += -mno-strict-align -O2 -Dmemcpy=__builtin_memcpy -Dmemset=__builtin_memset" >>lib/Makefile
    }
    dd if=/input/control.bin of=/tmp/control.itb bs=40960 skip=1 status=none
    for spec in "$@"; do
        name=${spec%%=*}; items=${spec#*=}
        head -c 40960 /input/control.bin >/tmp/spl.bin
        case ",$items," in *,0110,*)
            prepare
            build spl/sunxi-spl.bin
            cmp spl/sunxi-spl.bin /tmp/spl.bin
            for item in 0110 0103; do
                case ",$items," in *",$item,"*) cat /recipe/optional/$item-*.patch | patch -p1 --fuzz=0 -s ;; esac
            done
            build spl/sunxi-spl.bin
            test "$(wc -c <spl/sunxi-spl.bin)" = 40960
            cp spl/sunxi-spl.bin /tmp/spl.bin ;;
        esac
        prepare
        tools/dumpimage -T flat_dt -p 1 -o /tmp/bl31.bin /tmp/control.itb >/dev/null
        echo "431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673  /tmp/bl31.bin" | sha256sum -c - >/dev/null
        cfg=0
        package=0
        case ",$items," in
        *,package,*) package=1 ;;
        *) patch -p1 --fuzz=0 -s </jump-patches/harness-watchdog.patch ;;
        esac
        for item in $(echo "$items" | tr , " "); do
            case $item in
            clean|package) ;;
            sleep) cat /input/sleep-bl31.bin >/tmp/bl31.bin ;;
            ticks)
                sed "/^diff --git a\/cmd\/booti.c /,/^diff --git a\/common\/board_f.c /{ /^diff --git a\/common\/board_f.c /!d; }" \
                    /recipe/patches/0002-bird-direct-booti-and-boot-ticks.patch | patch -p1 --fuzz=0 -s
                patch -p1 --fuzz=0 -s </recipe/optional/0106-inline-detail.patch
                patch -p1 --fuzz=0 -s </recipe/optional/0107-init-detail.patch ;;
            010[0-9]|0110) cat /recipe/optional/$item-*.patch | patch -p1 --fuzz=0 -s ;;
            env:*) printf "%s\n" "${item#env:}" >>board/sunxi/bird-rg34xx-sp-handoff.env ;;
            cfg:*) kv=${item#cfg:}; cfg=1
                case $kv in *=n) scripts/config --disable "${kv%=n}" ;; *) scripts/config --set-val "${kv%%=*}" "${kv#*=}" ;; esac ;;
            *) patch -p1 --fuzz=0 -s </jump-patches/$item.patch ;;
            esac
        done
        [ "$cfg" = 0 ] || build olddefconfig
        build BL31=/tmp/bl31.bin
        [ "$cfg" = 1 ] || cmp .config /recipe/base.config
        mkdir /result/$name
        dd if=u-boot-sunxi-with-spl.bin of=/result/$name/u-boot.itb bs=40960 skip=1 status=none
        python3 /input/time.py /result/$name/u-boot.itb 1782880730 1782880744
        if [ "$package" = 1 ]; then
            cat /tmp/spl.bin /result/$name/u-boot.itb >/result/$name/loader.bin
        fi
        cp u-boot /result/$name/u-boot.elf
        "${CROSS_COMPILE}nm" -S -n u-boot >/result/$name/u-boot.nm
        cp .config /result/$name/config
        printf "%s\n" "$items" >/result/$name/items
    done
' sh "$@"
for spec in "$@"; do
    name=${spec%%=*}
    python3 -B "$HERE/fit-payload.py" "$OUT/$name/u-boot.itb" "$OUT/$name/payload.bin" | tee "$OUT/$name/payload.txt"
done
