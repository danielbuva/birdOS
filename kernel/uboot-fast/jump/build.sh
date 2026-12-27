#!/bin/sh
# Build U-Boot proper payloads for the birdjump harness (README.md).
# Each VARIANT is NAME=ITEM[,ITEM...] on top of the historical inline loader
# (250f2996): ticks = counter ABI with 0106 and 0107,
# any other ITEM = patches/ITEM.patch, cfg:NAME=VALUE edits .config,
# env:NAME=VALUE adds a default environment line.
# The item `package` leaves out harness-watchdog.patch and also writes
# loader.bin: the reference SPL and the new FIT, for the card gate in
# README.md. run.py refuses its payload.
# The reference SPL and BL31 are ROCKNIX 20260701's. Both are rebuilt here from
# the pinned archives and must match its bytes.
# 0110 (docs/LPDDR3.md), alone or with 0103, also needs a new SPL. It is built
# from the plain tree after reproducing the reference SPL. For a package,
# spl:NAME applies patches/NAME.patch there only, after 0110 and 0103.
# Unprefixed patch names still apply only to the U-Boot proper tree.
# quiet-bl31 suppresses four boot notices in a verified BL31 copy.
# It needs package and cannot be combined with sleep's replacement BL31.
# restart-bl31, after it, reloads the watchdog a restart ends in.
# program-bl31, after that, lets BL31 run a program that the system hands over, for deep sleep. In no loader.
# spl:card-landed, after spl:card-idma, notices data that never reached RAM.
# spl:card-25mhz, after spl:card-waits, leaves 400 kHz once the card has its address. In no loader.
# spl:card-session, after spl:card-waits, keeps the card as the boot ROM left it (docs/BOOT_ROM.md). In no loader.
# spl:stage-watchdog, after spl:card-session, runs the watchdog from the first stage's first lines at every start.
# bird-boot has to clear its word, 0x07000104, which only the one with lock.c does. In no loader.
# spl:fixed-places, after spl:card-session, reads BL31 and bird-boot from places that bird-boot/package.py writes
# into the file. Only for bird-boot: without it the file starts nothing. In no loader.
# spl:second-copy, after spl:fixed-places, reads what can't be read from a second copy of the loader at sector 512. In no loader.
# spl:opening, after spl:stage-watchdog, runs a build's own wake program from the deeper sleep. Nothing asks for it yet. In no loader.
# spl:silent leaves out the first stage's serial port driver and texts, 5.4 KB. In no loader.
# spl:dram-known sets the RAM up once, not four times. dani decided against it (docs/LPDDR3.md).
# spl:sd-only leaves eMMC out of the first stage (docs/BOOT_ROM.md). In no loader.
# count, after safe, leaves the count of unfinished starts to the build. For the U-Boot behind bird-boot, which needs it. In no loader.
# `panel-wake` (../panel/README.md) goes last.
# `sleep` (docs/DEEP_SLEEP.md) takes BL31 from the file SLEEP_BL31 instead. It needs `package`. Its loader is a candidate, never the
# current loader, until dani approves its digest.
# Outputs payload.bin, the linked ELF and nm map per variant. Packages also
# keep the ELF of the SPL actually used for offline checks. No raw area,
# selector or installer is produced. Every other variant gets
# harness-watchdog.patch, which run.py requires.
set -eu

HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
RECIPE=$(dirname "$HERE")
ROOT=$(CDPATH= cd -- "$RECIPE/../.." && pwd)
MAIN=${BIRD_MAIN:-$HOME/birdOS}
INPUTS=${BIRD_SOURCE_DIR:-$MAIN/kernel/work/composition}
TOOLCHAIN=${TOOLCHAIN:-/Volumes/bird-rocknix-toolchain-20260701/toolchain}
CONTAINER=ghcr.io/rocknix/rocknix-build@sha256:a360f7280ff4b87f2614dd6085336df287c3bc6f2fccd87c7f5673f5cef1daed
OUT=${OUT:?set OUT to a directory}
fail() { printf 'jump build: %s\n' "$*" >&2; exit 1; }
sha() { shasum -a 256 "$1" | awk '{print $1}'; }
[ "$#" -gt 0 ] || fail 'usage: OUT=DIR build.sh NAME=ITEM[,ITEM] ...'
for spec in "$@"; do [ ! -e "$OUT/${spec%%=*}" ] || fail "variant exists: $OUT/${spec%%=*}"; done
[ "$(sha "$INPUTS/boot/uboot.tgz")" = 03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654 ] || fail 'u-boot source'
[ "$(sha "$INPUTS/boot/atf.tgz")" = 30abf4da07418ad0f840369c3e64dc6a0bc6a936d53a213ce10783f3d1a3430f ] || fail 'BL31 source'
[ "$(sha "$TOOLCHAIN/bin/aarch64-rocknix-linux-gnu-gcc-15.2.0")" = 088e5129e588d3491ee72d26c57e10637c6ebaeae083b6c4c50004401bd9996a ] || fail toolchain
case ",$(echo "$*" | tr ' =' ',,')," in
*,sleep,*) [ -f "${SLEEP_BL31:-}" ] || fail 'sleep needs SLEEP_BL31=FILE from sleep/build.sh' ;;
*) SLEEP_BL31= ;;
esac
for spec in "$@"; do
    case ",${spec#*=}," in
        *,quiet-bl31,*) case ",${spec#*=}," in
            *,sleep,*) fail 'quiet-bl31 and sleep use different BL31 images' ;;
        esac ;;
    esac
    case ",${spec#*=}," in
        *,quiet-bl31,*restart-bl31,*) ;;
        *,restart-bl31,*) fail 'restart-bl31 needs quiet-bl31 before it' ;;
    esac
    case ",${spec#*=}," in
        *,restart-bl31,*program-bl31,*) ;;
        *,program-bl31,*) fail 'program-bl31 needs restart-bl31 before it' ;;
    esac
    case ",${spec#*=}," in
        *,spl:card-idma,*spl:card-landed,*) ;;
        *,spl:card-landed,*) fail 'spl:card-landed needs spl:card-idma before it' ;;
    esac
    case ",${spec#*=}," in
        *,spl:card-waits,*spl:card-25mhz,*) ;;
        *,spl:card-25mhz,*) fail 'spl:card-25mhz needs spl:card-waits before it' ;;
    esac
    case ",${spec#*=}," in
        *,spl:card-waits,*spl:card-session,*) ;;
        *,spl:card-session,*) fail 'spl:card-session needs spl:card-waits before it' ;;
    esac
    case ",${spec#*=}," in
        *,spl:card-session,*spl:stage-watchdog,*) ;;
        *,spl:stage-watchdog,*) fail 'spl:stage-watchdog needs spl:card-session before it' ;;
    esac
    case ",${spec#*=}," in
        *,spl:card-session,*spl:fixed-places,*) ;;
        *,spl:fixed-places,*) fail 'spl:fixed-places needs spl:card-session before it' ;;
    esac
    case ",${spec#*=}," in
        *,spl:fixed-places,*spl:second-copy,*) ;;
        *,spl:second-copy,*) fail 'spl:second-copy needs spl:fixed-places before it' ;;
    esac
    case ",${spec#*=}," in
        *,spl:card-idma,*spl:stage-watchdog,*spl:opening,*) ;;
        *,spl:opening,*) fail 'spl:opening needs spl:card-idma and spl:stage-watchdog before it' ;;
    esac
    case ",${spec#*=}," in
        *,safe,*count,*) ;;
        *,count,*) fail 'count needs safe before it' ;;
    esac
    case ",${spec#*=}," in
        *,package,*) ;;
        *,sleep,*) fail 'sleep needs package' ;;
        *,quiet-bl31,*) fail 'quiet-bl31 needs package' ;;
        *,spl:*,*) fail 'SPL patches need package' ;;
    esac
done
mkdir -p "$OUT"
# A long build must not pick up patches edited meanwhile.
rm -rf "$OUT/.patches"; cp -R "$HERE/patches" "$OUT/.patches"
docker run --rm --init --name "claude-boot-jump-$$" --platform linux/amd64 --network none \
    --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:rw,exec,nosuid,size=3g \
    -v "$RECIPE:/recipe:ro" -v "$OUT/.patches:/jump-patches:ro" -v "$INPUTS/boot/uboot.tgz:/input/u-boot.tar.gz:ro" \
    -v "$INPUTS/boot/atf.tgz:/input/atf.tgz:ro" -v "$INPUTS/patches.tgz:/input/patches.tgz:ro" \
    -v "$ROOT/kernel/rocknix/patch-fit-root-timestamp.py:/input/time.py:ro" \
    -v "$ROOT/kernel/rocknix/transform-uboot-fixed-xor-kernel.py:/input/bound.py:ro" \
    -v "$TOOLCHAIN:/work/build.ROCKNIX-H700.aarch64/toolchain:ro" \
    ${SLEEP_BL31:+-v "$SLEEP_BL31:/input/sleep-bl31.bin:ro"} \
    -v "$ROOT/kernel/bird-boot:/bird-boot:ro" ${BROTLI_TGZ:+-v "$BROTLI_TGZ:/input/brotli.tgz:ro"} \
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
    # ROCKNIX stamped its own commit and build time into BL31.
    mkdir /tmp/atf
    tar -xzf /input/atf.tgz --strip-components=1 -C /tmp/atf
    tar -xzOf /input/patches.tgz --wildcards "*/packages/tools/atf/patches/H700/000-use-gcc-for-asm.patch" >/tmp/atf.patch
    echo "35f6549d078fd11a9d9303436e9b981206c22350a1687d26d907a56858eaa1e1  /tmp/atf.patch" | sha256sum -c - >/dev/null
    echo >>/tmp/atf.patch
    patch -d /tmp/atf -p1 --fuzz=0 -s </tmp/atf.patch
    env -u ARCH -u LDFLAGS make -s -C /tmp/atf CC=aarch64-rocknix-linux-gnu-gcc PLAT=sun50i_h616 \
        BUILD_STRING=20260601-266-g3e4ee5852e "BUILD_MESSAGE_TIMESTAMP=\"04:37:31, Jul  1 2026\"" bl31 >/tmp/atf.log 2>&1 || { tail -20 /tmp/atf.log; exit 1; }
    cp /tmp/atf/build/sun50i_h616/release/bl31.bin /tmp/reference-bl31.bin
    echo "431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673  /tmp/reference-bl31.bin" | sha256sum -c - >/dev/null
    cp /tmp/atf/build/sun50i_h616/release/bl31/bl31.elf /tmp/reference-bl31.elf
    rm -rf /tmp/atf
    prepare
    build spl/sunxi-spl.bin
    cp spl/sunxi-spl.bin /tmp/reference-spl.bin
    cp spl/u-boot-spl /tmp/reference-spl.elf
    echo "0bef5378bc25e4597512fc302f90fa6afe994e3eff09a7a6d16fc3e95b95f26c  /tmp/reference-spl.bin" | sha256sum -c - >/dev/null
    for spec in "$@"; do
        name=${spec%%=*}; items=${spec#*=}
        cp /tmp/reference-spl.bin /tmp/spl.bin
        spl_elf=/tmp/reference-spl.elf
        case ",$items," in *,0110,*|*,spl:*,*)
            prepare
            for item in 0110 0103; do
                case ",$items," in *",$item,"*) cat /recipe/optional/$item-*.patch | patch -p1 --fuzz=0 -s ;; esac
            done
            for item in $(echo "$items" | tr , " "); do
                case $item in
                    spl:silent) cat /jump-patches/silent.config >>.config; build olddefconfig ;;
                    spl:*) patch -p1 --fuzz=0 -s <"/jump-patches/${item#spl:}.patch" ;;
                esac
            done
            build spl/sunxi-spl.bin
            test "$(wc -c <spl/sunxi-spl.bin)" = 40960
            cp spl/sunxi-spl.bin /tmp/spl.bin
            spl_elf=/tmp/spl.elf
            cp spl/u-boot-spl "$spl_elf" ;;
        esac
        prepare
        cp /tmp/reference-bl31.bin /tmp/bl31.bin
        cfg=0
        package=0
        case ",$items," in
        *,package,*) package=1 ;;
        *) patch -p1 --fuzz=0 -s </jump-patches/harness-watchdog.patch ;;
        esac
        for item in $(echo "$items" | tr , " "); do
            case $item in
            clean|package|spl:*) ;;
            sleep) cat /input/sleep-bl31.bin >/tmp/bl31.bin ;;
            quiet-bl31) python3 /jump-patches/quiet-bl31.py /tmp/reference-bl31.bin >/tmp/bl31.bin ;;
            small-kernel) sh /bird-boot/uboot/add.sh . /input/brotli.tgz ;;    # off, needs BROTLI_TGZ, the last item
            restart-bl31) python3 /jump-patches/restart-bl31.py /tmp/bl31.bin >/tmp/restart-bl31.bin
                mv /tmp/restart-bl31.bin /tmp/bl31.bin ;;
            program-bl31) python3 /jump-patches/program-bl31.py /tmp/bl31.bin >/tmp/program-bl31.bin
                mv /tmp/program-bl31.bin /tmp/bl31.bin ;;
            ticks)
                sed "/^diff --git a\/cmd\/booti.c /,/^diff --git a\/common\/board_f.c /{ /^diff --git a\/common\/board_f.c /!d; }" \
                    /recipe/patches/0002-bird-direct-booti-and-boot-ticks.patch | patch -p1 --fuzz=0 -s
                patch -p1 --fuzz=0 -s </recipe/optional/0106-inline-detail.patch
                patch -p1 --fuzz=0 -s </recipe/optional/0107-init-detail.patch ;;
            010[0-9]|0110) cat /recipe/optional/$item-*.patch | patch -p1 --fuzz=0 -s ;;
            env:*) printf "%s\n" "${item#env:}" >>board/sunxi/bird-rg34xx-sp-handoff.env ;;
            cfg:*) kv=${item#cfg:}; cfg=1
                case $kv in *=n) scripts/config --disable "${kv%=n}" ;; *) scripts/config --set-val "${kv%%=*}" "${kv#*=}" ;; esac ;;
            panel-wake)
                cp /recipe/panel/bird-panel.c /recipe/panel/bird-panel.h /recipe/panel/bird-panel-hook.c /recipe/panel/panel-files.h board/sunxi/
                cp /recipe/panel/bird_panel_hook.h include/
                patch -p1 --fuzz=0 -s </jump-patches/$item.patch ;;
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
            cp "$spl_elf" /result/$name/spl.elf
            case ",$items," in
                *,quiet-bl31,*) cp /tmp/reference-bl31.elf /result/$name/bl31-reference.elf ;;
            esac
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
