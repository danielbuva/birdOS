#!/bin/bash
# PipeWire 1.6.12 and WirePlumber 0.5.14 beside the installed ones, for a trial on B without a full
# build (docs/PIPEWIRE_UPDATE.md). Delete it when the update lands.
#
#   pipewire-trial.sh build VOLUME OUT   on the Mac: OUT gets the files and this script
#   sh pipewire-trial.sh on              on B, at the menu, from the copied OUT
#   sh pipewire-trial.sh off             back to the installed files; a restart does the same
#
# "build" only reads VOLUME, the SDK of the build installed on B. "on" mounts
# the files over the installed ones in memory and changes nothing on the card.
# Bluetooth has the SBC codec only, and no calls.
set -eu
[ -z "${BASH_VERSION:-}" ] || set -o pipefail
here=$(cd "$(dirname "$0")" && pwd)
sources="
21f8e48f8cd0eaf9ade514c5088c267317d2e99c947277841a8480e721147e23 pipewire 1.6.12
2807a9d1e97075ba10f8b7b8156e31175817d620fa7fc84442b5474123eff5db wireplumber 0.5.14"
mark=/run/bird-pipewire-trial

compile() {     # inside the builder: /work SDK, /recipe, /source; the files go to descriptor 3
    host=/work/root/host
    export PATH=$host/bin:$host/sbin:$PATH
    cc=${BIRD_CC:-aarch64-birdos-linux-gnu-gcc}
    base=${BIRD_SDK:-$("$cc" -print-sysroot)}
    libdir=${BIRD_LIBDIR:-lib}
    cross=${BIRD_CROSS:-$host/etc/meson/cross-compilation.conf}
    cd "$(mktemp -d)"
    mkdir src wp new
    tar --strip-components=1 -xf /source/pipewire -C src
    tar --strip-components=1 -xf /source/wireplumber -C wp
    for name in alloca midi tables; do patch -d src -p1 --fuzz=0 <"/recipe/pipewire-$name.patch"; done
    # As SYSTEM has it, minus what birdOS never loads. GSettings
    # stays, or the memory comparison would credit the new version with its absence.
    meson setup src/build src --cross-file="$cross" \
        --buildtype=release --prefix=/usr --libdir="$libdir" --wrap-mode=nodownload \
        -Db_pie=false --auto-features=disabled '-Dsession-managers=[]' -Dlegacy-rtkit=false \
        -Dspa-plugins=enabled -Dsupport=enabled -Dalsa=enabled -Dpipewire-alsa=enabled \
        -Daudioconvert=enabled -Daudiomixer=enabled -Dcontrol=enabled -Dvolume=enabled \
        -Daudiotestsrc=enabled -Dudev=enabled -Ddbus=enabled -Dlibsystemd=enabled -Dgsettings=enabled \
        -Dbluez5=enabled
    ninja -C src/build
    DESTDIR=$PWD/new ninja -C src/build install
    lib=$PWD/new/usr/$libdir
    # WirePlumber builds against a copy of the SDK with the new PipeWire in it.
    # It has to be a real copy named as the sysroot: the linker follows links, and
    # looks up libc.so's absolute paths in the sysroot only for files inside it.
    cp -a "$base/." sdk
    cp -a --remove-destination new/usr/include new/usr/"${libdir%%/*}" sdk/usr/
    sed "s|$base|$PWD/sdk|g" "$cross" >cross
    meson setup wp/build wp --cross-file=cross --buildtype=release --prefix=/usr --libdir="$libdir" \
        --wrap-mode=nodownload "-Dc_link_args=--sysroot=$PWD/sdk -L$lib -Wl,-rpath-link,$lib" -Ddoc=disabled -Dtests=false \
        -Delogind=disabled -Dsystem-lua=true -Dsystem-lua-version=${BIRD_LUA:-} -Dintrospection=disabled \
        -Dsystemd=enabled -Dsystemd-system-service=false -Dsystemd-user-service=false
    ninja -C wp/build
    DESTDIR=$PWD/new ninja -C wp/build install
    "$cc" -mcpu=cortex-a53 -Os -std=gnu11 -Wall -Wextra -Werror \
        -Wno-unused-parameter -Wno-missing-field-initializers -s -fPIC -shared -fvisibility=hidden \
        -D_REENTRANT -Wl,-z,relro,-z,now -isystem new/usr/include/spa-0.2 -isystem new/usr/include/pipewire-0.3 \
        -o "$lib/pipewire-0.3/libpipewire-module-bird-audio.so" /recipe/bird-audio.c -L"$lib" -lpipewire-0.3
    find new -type f \( -name '*.so*' -o -name pipewire -o -name wireplumber \) -exec "${BIRD_STRIP:-aarch64-birdos-linux-gnu-strip}" --strip-unneeded {} +
    # 1.6 raised the smallest Pulse request from 128 frames to 256.
    sed '/^    server.address = /a\    pulse.min.req = 128/48000\n    pulse.min.frag = 128/48000\n    pulse.min.quantum = 128/48000' \
        /recipe/bird-pipewire.conf >new/usr/share/pipewire/bird.conf
    [ "$(grep -c '^    pulse.min' new/usr/share/pipewire/bird.conf)" = 3 ]
    mkdir out
    cp -a "$lib/pipewire-0.3" "$lib/spa-0.2" "$lib/wireplumber-0.5" new/usr/share/wireplumber/scripts out/
    cp -L "$lib/libwireplumber-0.5.so.0" new/usr/bin/wireplumber new/usr/share/wireplumber/wireplumber.conf out/
    cp -L "$lib/libpipewire-0.3.so.0" new/usr/bin/pipewire new/usr/share/pipewire/client.conf \
        new/usr/share/pipewire/bird.conf "$lib"/alsa-lib/libasound_module_*_pipewire.so out/
    "$cc" --sysroot="$PWD/sdk" -mcpu=cortex-a53 -O2 -std=gnu11 -o out/check-tone /recipe/check-tone.c \
        "-Wl,-rpath-link,sdk/usr/$libdir/pulseaudio" -lpulse-simple -lpulse
    tar cf - -C out . >&3
}

pairs() {       # each file or folder of the trial, and what it covers
    lib=${BIRD_LIB:-/usr/lib}
    echo "pipewire-0.3 $lib/pipewire-0.3"
    echo "spa-0.2 $lib/spa-0.2"
    echo "libpipewire-0.3.so.0 $(readlink -f "$lib/libpipewire-0.3.so.0")"
    echo "libasound_module_pcm_pipewire.so $lib/alsa-lib/libasound_module_pcm_pipewire.so"
    echo "libasound_module_ctl_pipewire.so $lib/alsa-lib/libasound_module_ctl_pipewire.so"
    echo "pipewire /usr/bin/pipewire"
    # Our own settings in wireplumber.conf.d stay.
    echo "wireplumber-0.5 $lib/wireplumber-0.5"
    echo "libwireplumber-0.5.so.0 $(readlink -f "$lib/libwireplumber-0.5.so.0")"
    echo "wireplumber /usr/bin/wireplumber"
    echo "wireplumber.conf /usr/share/wireplumber/wireplumber.conf"
    echo "90-bird.conf /usr/share/wireplumber/wireplumber.conf.d/90-bird.conf"
    echo "scripts /usr/share/wireplumber/scripts"
    echo "client.conf /usr/share/pipewire/client.conf"
    echo "bird.conf /usr/share/pipewire/bird.conf"
}

restart() {     # bird-init starts both again a second after they die
    for p in /proc/[0-9]*; do
        case $(cat "$p/comm" 2>/dev/null) in pipewire|wireplumber) kill -9 "${p#/proc/}" ;; esac
    done
}

case ${1:-} in
build)
    [ $# = 3 ] && [ ! -e "$3" ] || { echo "usage: $0 build VOLUME OUT (a new folder)" >&2; exit 2; }
    docker volume inspect "$2" >/dev/null       # run would create a missing one
    mkdir -p "$3"
    out=$(cd "$3" && pwd)
    mkdir "$out/source"
    trap 'rm -f "$out/source/pipewire" "$out/source/wireplumber"; rmdir "$out/source"' EXIT
    echo "$sources" | while read -r hash name version; do
        [ -n "$hash" ] || continue
        curl --proto '=https' -fsSL --retry 3 -o "$out/source/$name" \
            "https://gitlab.freedesktop.org/pipewire/$name/-/archive/$version/$name-$version.tar.bz2"
        echo "$hash  $out/source/$name" | shasum -a 256 -c - >&2
    done
    docker run --rm --platform linux/arm64 --network none --pull never --init -v "$2:/work:ro" \
        -v "$here:/recipe:ro" -v "$out/source:/source:ro" bird-source:2025.02.20 \
        bash -eo pipefail -c "$(declare -f compile); exec 3>&1 >&2; compile" | tar xf - -C "$out"
    cp "$here/pipewire-trial.sh" "$here/headset-trial.sh" "$out/"
    ;;
on)
    [ ! -e "$mark" ] || { echo "already on" >&2; exit 1; }
    # Builds 11 to 13 lack this line, and with it all Bluetooth sound.
    sed '/metadata.sm-settings/d; s/^    support.settings = required$/    metadata.sm-settings = required\n&/' \
        /usr/share/wireplumber/wireplumber.conf.d/90-bird.conf >"$here/90-bird.conf"
    pairs >"$mark.pairs"
    while read -r new old; do
        [ -e "$here/$new" ] && [ -e "$old" ] || { echo "missing: $new or $old" >&2; rm "$mark.pairs"; exit 1; }
    done <"$mark.pairs"
    while read -r new old; do mount --bind "$here/$new" "$old"; done <"$mark.pairs"
    mv "$mark.pairs" "$mark"
    restart
    ;;
off)
    [ -e "$mark" ] || { echo "not on" >&2; exit 1; }
    while read -r new old; do umount -l "$old"; done <"$mark"
    rm "$mark"
    restart
    ;;
*)  sed -n '2,12s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
