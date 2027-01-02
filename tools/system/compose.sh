#!/bin/bash
# Inside the native arm64 builder. Download before disabling the network.
set -euo pipefail
export BR2_DL_DIR=/work/cache SOURCE_DATE_EPOCH=1794939800
cd /work
# volume lock
# Lock the volume itself before opening any output, including on first use. Stages that only read
# the base and write folders of their own share it (release.sh, BIRD_SIDE_BY_SIDE); any other one
# has it alone.
case $1 in
    kernel|firmware|start|early|cores|apps|apps-armhf|clients|saves) how=-s ;;
    *) how=-x ;;
esac
exec 9<.
flock $how -n 9 || { echo "Source volume already in use" >&2; exit 1; }
# Buildroot rewrites shared files at the volume's top even for otherwise independent targets:
# one stage at a time until its own work begins.
exec 8>.prepare.lock
flock 8
# end of volume lock
dpkg-query -W >host-packages
case $1 in
    kernel|firmware|start|early) hosthash=e7cd5331fffded55b49d33f1a81e27d78626e3cfa620d257c73ce56e94e4e19a ;;
    *) hosthash=cc381105c3e64a146b49c96e81d91121a1956372a1e489b96fefc98d415d82ca ;;
esac
echo "$hosthash  host-packages" | sha256sum -c -
config=/recipe/rg34xx_sp_defconfig
lock=2fc21b84aa2c66e66d4b8e799a41388e8ca4d417c88212423175bf12f870909a
if [[ $1 = *armhf ]]; then
    config=/recipe/armhf_defconfig
    lock=4f5755d24316e1b6e4d70f5529af52460cdcbe333c372d9ff9a01f648061ec38
fi
fingerprint=$(sha256sum /recipe/{Dockerfile,buildroot.patch,busybox.fragment,xkbcommon-compose.patch,systemd-syspath.patch,prepare-compose.c,mesa-builtins.patch,mesa-readpixels.patch,mesa-order.patch,mesa-start.txt,start-order.awk,mesa-mapped-bo.patch,sdl2-mappings.patch,sdl2-wayland.patch,pipewire-alloca.patch,pipewire-midi.patch,pipewire-tables.patch,pipewire-no-bus.patch} \
    "$config" /inputs/buildroot.tar.xz)
if [[ $1 = *armhf ]]; then
    fingerprint+=$(sha256sum /recipe/armhf.mk)
else
    fingerprint+=$(sha256sum /recipe/sdl2-{gamepad,pipewire}.patch)
fi
# The C library's half of kernel.sh's copy_ahead (docs/CORTEX_A53.md#copies-that-ask-early).
# On, the base needs a fresh volume. Off, nothing here changes.
libc_copy_ahead=0
if [[ $libc_copy_ahead = 1 && $1 != *armhf ]]; then
    fingerprint+=$(sha256sum /recipe/glibc-copy.patch)
fi
# A busy game no longer breaks its own sound (docs/SCHEDULING.md#sound-under-load), for both sides. On, the
# bases need fresh volumes. bird-audio.c does the server's half whatever this says.
pulse_thread=1
if [[ $pulse_thread = 1 ]]; then
    fingerprint+=$(sha256sum /recipe/pulse-thread.patch)
fi
# FFmpeg checks who it talks to, for streams over HTTPS. The base needs a fresh volume.
fingerprint+=$(sha256sum /recipe/ffmpeg-tls-verify.patch)
# FFmpeg's way to the video decoder (docs/VIDEO_DECODE.md), for the 64-bit side only.
# kernel.sh's video_decoder. On, the base needs a fresh volume. Off, nothing here changes.
video_decoder=0
if [[ $video_decoder = 1 && $1 != *armhf ]]; then
    fingerprint+=$(sha256sum /recipe/ffmpeg-v4l2-request.patch)
fi
# Mesa built from counts of real drawing (docs/MESA_COUNTED.md), for the 64-bit side only, with the
# upload patch the counts were taken with. On, the base needs a fresh volume. Off, nothing here changes.
mesa_counted=1
if [[ $mesa_counted = 1 && $1 != *armhf ]]; then
    fingerprint+=$(sha256sum /recipe/mesa-{upload.patch,half.patch,index.patch,counted.mk,counts.tar.xz,counts-check.sh})
fi
# Drawing faults of Mesa 24.0.9 on this graphics chip (docs/MESA_REPAIRS.md), for the 64-bit side only until
# a 32-bit port has been tried with them. On, the base needs a fresh volume. Off, nothing here changes.
mesa_repairs=1
if [[ $mesa_repairs = 1 && $1 != *armhf ]]; then
    fingerprint+=$(sha256sum /recipe/mesa-repairs/*.patch)
fi
# Less work before a program's first new shader and its first window (docs/MESA_FIRST.md), for the 64-bit side only.
# On, the base needs a fresh volume. Off, nothing here changes.
mesa_few=1
if [[ $mesa_few = 1 && $1 != *armhf ]]; then
    fingerprint+=$(sha256sum /recipe/mesa-few-{builtins,configs,steps}.patch)
fi
# The driver can read programs that were compiled with the build (docs/MESA_FIRST.md). Nobody names it such a
# file yet. On, the base needs a fresh volume. Off, nothing here changes.
mesa_ready=1
if [[ $mesa_ready = 1 && $1 != *armhf ]]; then
    fingerprint+=$(sha256sum /recipe/mesa-ready.patch)
fi
# Only sets of the four switches whose very driver has passed the picture tests on a handheld or is today's. The
# counts were taken with all four in the source, so without one of them they no longer fit.
case $mesa_repairs$mesa_few$mesa_counted$mesa_ready in
    0000|1000|1111) ;;
    *) echo "This set of graphics driver switches was never tested together" >&2; exit 1 ;;
esac
if [[ $1 == port-libs ]]; then
    [[ $(cat /base/prepared) = "$fingerprint" ]]
    bash /recipe/check-config.sh "$config" /base/root/.config
    exec bash /recipe/port-libs.sh "$1"
fi
if [[ ! -f prepared ]]; then
    mkdir fresh
    tar -xJf /inputs/buildroot.tar.xz --strip-components=1 -C fresh
    patch -d fresh -p1 --fuzz=0 </recipe/buildroot.patch
    cp /recipe/mesa-builtins.patch fresh/package/mesa3d/0099-bird-builtins.patch
    cp /recipe/mesa-readpixels.patch fresh/package/mesa3d/0100-bird-readpixels.patch
    # The driver laid out by use, with its two new files.
    {
        cat /recipe/mesa-order.patch
        for file in mesa-start.txt start-order.awk; do
            printf -- '--- /dev/null\n+++ b/src/gallium/targets/dri/%s\n@@ -0,0 +1,%d @@\n' \
                "$file" "$(wc -l <"/recipe/$file")"
            sed 's/^/+/' "/recipe/$file"
        done
    } >fresh/package/mesa3d/0101-bird-order.patch
    cp /recipe/mesa-mapped-bo.patch fresh/package/mesa3d/0102-bird-mapped-bo.patch
    if [[ $mesa_counted = 1 && $1 != *armhf ]]; then
        cp /recipe/mesa-upload.patch fresh/package/mesa3d/0103-bird-upload.patch
        cp /recipe/mesa-half.patch fresh/package/mesa3d/0104-bird-half.patch
        cp /recipe/mesa-index.patch fresh/package/mesa3d/0105-bird-index.patch
        # The compiler puts much-used functions into sections of their own name after ".text.hot".
        sed -i 's/ " .text." $1 ".\*)\\n"/ " .text." $1 ".* .text.hot." $1 " .text.hot." $1 ".*)\\n"/' fresh/package/mesa3d/0101-bird-order.patch
        grep -qF '.text.hot." $1 ".*)' fresh/package/mesa3d/0101-bird-order.patch
        sed -i '/^$(eval $(meson-package))$/d' fresh/package/mesa3d/mesa3d.mk
        cat /recipe/mesa-counted.mk >>fresh/package/mesa3d/mesa3d.mk
    fi
    if [[ $mesa_repairs = 1 && $1 != *armhf ]]; then
        for file in /recipe/mesa-repairs/*.patch; do
            cp "$file" "fresh/package/mesa3d/011${file##*/}"
        done
    fi
    if [[ $mesa_few = 1 && $1 != *armhf ]]; then
        cp /recipe/mesa-few-builtins.patch fresh/package/mesa3d/0120-bird-few-builtins.patch
        cp /recipe/mesa-few-configs.patch fresh/package/mesa3d/0121-bird-few-configs.patch
        cp /recipe/mesa-few-steps.patch fresh/package/mesa3d/0122-bird-few-steps.patch
    fi
    if [[ $mesa_ready = 1 && $1 != *armhf ]]; then
        cp /recipe/mesa-ready.patch fresh/package/mesa3d/0125-bird-ready.patch
    fi
    cp /recipe/sdl2-wayland.patch fresh/package/sdl2/0003-wayland-recreate.patch
    cp /recipe/sdl2-mappings.patch fresh/package/sdl2/0002-index-mappings.patch
    cp /recipe/pipewire-alloca.patch fresh/package/pipewire/0001-bound-alloca.patch
    cp /recipe/pipewire-midi.patch fresh/package/pipewire/0002-midi-finalize.patch
    cp /recipe/pipewire-tables.patch fresh/package/pipewire/0003-buffer-tables.patch
    cp /recipe/pipewire-no-bus.patch fresh/package/pipewire/0004-bird-no-bus.patch
    if [[ $pulse_thread = 1 ]]; then
        cp /recipe/pulse-thread.patch fresh/package/pulseaudio/0002-bird-thread.patch
    fi
    cp /recipe/xkbcommon-compose.patch fresh/package/libxkbcommon/0001-bird-compose.patch
    cp /recipe/systemd-syspath.patch fresh/package/systemd/0100-bird-syspath.patch
    if [[ $libc_copy_ahead = 1 && $1 != *armhf ]]; then
        cp /recipe/glibc-copy.patch fresh/package/glibc/0002-bird-copy-ahead.patch
    fi
    cp /recipe/ffmpeg-tls-verify.patch fresh/package/ffmpeg/0098-bird-tls-verify.patch
    if [[ $video_decoder = 1 && $1 != *armhf ]]; then
        cp /recipe/ffmpeg-v4l2-request.patch fresh/package/ffmpeg/0099-bird-v4l2-request.patch
        sed -i '/^$(eval $(autotools-package))$/i FFMPEG_CONF_OPTS += --enable-v4l2-request' fresh/package/ffmpeg/ffmpeg.mk
        grep -qx 'FFMPEG_CONF_OPTS += --enable-v4l2-request' fresh/package/ffmpeg/ffmpeg.mk
    fi
    if [[ $1 = *armhf ]]; then
        # Include after package definitions and before building targets.
        echo 'include /recipe/armhf.mk' >>fresh/Makefile
    else
        cp /recipe/sdl2-gamepad.patch fresh/package/sdl2/0001-wait-gamepad.patch
        # A second way to the sound process, without Pulse between, for a program whose SDL_AUDIODRIVER names it (bird-run.h).
        # Everything else goes on through Pulse, SDL's first choice. PipeWire is built first now, so it does without the
        # example program that wanted SDL2.
        cp /recipe/sdl2-pipewire.patch fresh/package/sdl2/0004-bird-pipewire.patch
        sed -i 's/^$(eval $(autotools-package))$/SDL2_CONF_OPTS += --enable-pipewire\nSDL2_DEPENDENCIES += pipewire\n\n&/' fresh/package/sdl2/sdl2.mk
        sed -i 's/^ifeq ($(BR2_PACKAGE_SDL2),y)$/ifeq (,y)/' fresh/package/pipewire/pipewire.mk
        [[ $(grep -cx 'SDL2_DEPENDENCIES += pipewire' fresh/package/sdl2/sdl2.mk) = 1 ]]
        [[ $(grep -cx 'ifeq (,y)' fresh/package/pipewire/pipewire.mk) = 1 ]]
    fi
    make -s -C fresh O=/work/root BR2_DEFCONFIG="$config" defconfig
    echo "$fingerprint" >prepared
fi
[[ $(cat prepared) = "$fingerprint" ]] || { echo "Changed base inputs require a fresh volume" >&2; exit 1; }
bash /recipe/check-config.sh "$config" root/.config
cd root
make -s show-info >packages.json
# Two of these sources exist only as archives a GitLab server packs when asked, and Buildroot's
# mirror has neither. The packing is the server's choice: in December 2026 PipeWire's came as gzip
# under its .tar.bz2 name, and no longer matched its recorded hash. The tar inside is what we
# check. Then pack it as the recorded hash expects; Buildroot still checks that file.
repacked() { # tar-sha256 packer dl-directory file url
    local tar=$1 pack=$2 out=$BR2_DL_DIR/$3/$4 url=$5 unpack=bzip2
    if [[ -e $out ]] || ! grep -qF "\"$4\"" packages.json; then return 0; fi
    mkdir -p "${out%/*}"
    curl --proto '=https' -fsSL --retry 3 "$url" -o "$out.served"
    if gzip -t "$out.served" 2>/dev/null; then unpack=gzip; fi
    "$unpack" -dc "$out.served" >"$out.tar"
    echo "$tar  $out.tar" | sha256sum -c --quiet - || { echo "Other contents than recorded: $url" >&2; exit 1; }
    $pack -c <"$out.tar" >"$out.part"
    mv "$out.part" "$out"
    rm "$out.served" "$out.tar"
}
gitlab=https://gitlab.freedesktop.org
repacked 6daaa5d26ffdaebcfb22f9434bd5df522dd608c54ce9011198c1615f9bd6bad0 'bzip2 -9' \
    pipewire pipewire-1.6.12.tar.bz2 $gitlab/pipewire/pipewire/-/archive/1.6.12/pipewire-1.6.12.tar.bz2
repacked 4932f780b7de725d7deec7352bec67d8cc7243ce49f3262c3d46a362529d07b6 'gzip -9n' \
    wlroots wlroots-0.19.3.tar.gz $gitlab/wlroots/wlroots/-/archive/0.19.3/wlroots-0.19.3.tar.gz
make source
# Require the exact selected archive set, including host tools and patches.
python3 - <<'PY' >archives
import json
with open("packages.json") as f:
    paths = {p["dl_dir"] + "/" + d["source"] for p in json.load(f).values()
             for d in p.get("downloads", [])}
print(*sorted(paths), sep="\n")
PY
(cd "$BR2_DL_DIR" && xargs sha256sum </work/root/archives) >archives.sha256
echo "$lock  archives.sha256" | sha256sum -c -
exec 8>&-
case $1 in
    fetch|fetch-armhf) exit 0 ;;
    fetch-native-apps|native-apps|fetch-providers|providers) exec bash /recipe/providers.sh "$1" ;;
    system|system-native|system-full|system-multilib|system-packs) exec bash /recipe/image.sh "$1" ;;
    clients) exec python3 -B /tools/system/clients.py ;;
    apps-armhf) exec bash /recipe/armhf.sh ;;
    apps|reader|dsperate|kernel|firmware|start|early) exec bash "/recipe/$1.sh" ;;
    cores) shift; exec bash /recipe/cores.sh "$@" ;;
    saves)
        # The built frontend and core, stopped before every file change.
        lib=/work/root/target/usr/lib
        build=(/work/root/host/bin/aarch64-birdos-linux-gnu-gcc -shared -fPIC -O1 -Wall -Werror)
        run=("$lib/ld-linux-aarch64.so.1" --library-path "/work/apps/root/usr/lib:$lib:$lib/pulseaudio:/work/apps/sdk/usr/lib"
            --preload /tmp/stop.so /work/apps/root/usr/bin/retroarch)
        "${build[@]}" /recipe/check-stop.c -o /tmp/stop.so -ldl
        python3 -B /recipe/check-handover.py /tmp/stop.so /work/cores/core-gambatte/usr/lib/libretro/gambatte_libretro.so "${run[@]}"
        python3 -B /recipe/check-pairs.py /tmp/stop.so /work/cores/core-gambatte/usr/lib/libretro/gambatte_libretro.so "${run[@]}"
        python3 -B /recipe/check-song.py /tmp/stop.so /work/cores/core-gambatte/usr/lib/libretro/gambatte_libretro.so "${run[@]}"
        # Link the same objects with four menu actions on test hotkeys.
        # Leave the production frontend, bindings and core API unchanged.
        PATH=/work/root/host/bin:$PATH make -s -C /work/apps/retroarch -f Makefile -f - \
            HAVE_UPDATE_ASSETS=0 HAVE_LIBRETRODB=1 HAVE_BLUETOOTH=0 HAVE_NETWORKING=1 HAVE_CLOUDSYNC=0 \
            HAVE_ZARCH=1 HAVE_QT=0 HAVE_LANGEXTRA=1 check-load <<'MAKE'
check-load:
	$(CC) $(CPPFLAGS) $(CFLAGS) $(DEFINES) -fPIC -shared /recipe/check-load.c -o /tmp/test_libretro.so
	$(CC) $(CPPFLAGS) $(CFLAGS) $(DEFINES) -DCHECK_COMMANDS -c /recipe/check-load.c -o /tmp/actions.o
	$(LINK) -o /tmp/check-load /tmp/actions.o $(RARCH_OBJ) -Wl,--wrap=command_event,--wrap=runloop_task_msg_queue_push,--wrap=bird_menu_panel_open,--wrap=bird_menu_panel_show,--as-needed,--dynamic-list=media.list $(LIBS) $(LDFLAGS) $(LIBRARY_DIRS)
MAKE
        printf '%s = "%s"\n' display_name Test supported_extensions tst savestate true \
            savestate_features deterministic >/tmp/test_libretro.info
        python3 -B /recipe/check-load.py /tmp/test_libretro.so "${run[@]:0:${#run[@]}-1}" /tmp/check-load
        python3 -B /recipe/check-kept.py /tmp/test_libretro.so /work/cores/core-gambatte/usr/lib/libretro/gambatte_libretro.so \
            "${run[@]:0:${#run[@]}-1}" /tmp/check-load
        # Stand-ins for cores which write files of their own.
        build+=(-I/work/apps/retroarch/libretro-common/include /recipe/check-files.c)
        "${build[@]}" -DNAME='"DeSmuME"' -DFILE_NAME='"Pair.dsv"' -DLATE=0 -o /tmp/early_libretro.so
        "${build[@]}" -DNAME='"FinalBurn Neo"' -DFILE_NAME='"fbneo/Pair.fs"' -DLATE=1 -o /tmp/late_libretro.so
        "${build[@]}" -DNAME='"MAME 2003-Plus"' -DFILE_NAME='"mame2003-plus/hi/Pair.hi"' -DLATE=1 -o /tmp/deep_libretro.so
        "${build[@]}" -DNAME='"Flycast"' -DFILE_NAME='"dc/vmu_save_A1.bin"' -DLATE=0 -DSYSTEM=1 -o /tmp/card_libretro.so
        for core in early late deep card; do
            printf '%s = "%s"\n' display_name "$core" supported_extensions tst savestate true \
                savestate_features deterministic >"/tmp/${core}_libretro.info"
        done
        python3 -B /recipe/check-files.py /tmp/early_libretro.so /tmp/late_libretro.so /tmp/deep_libretro.so /tmp/card_libretro.so "${run[@]}"
        exec python3 -B /recipe/check-refuse.py /work/cores "${run[@]}" ;;
    base|armhf)
        make
        make legal-info
        if [[ $1 = armhf ]]; then exit 0; fi
        ;;
    *) exit 2 ;;
esac
# Source input to the existing birdOS early overlay generator.
tar -xOf /inputs/patches.tgz --wildcards 'distribution-*/projects/ROCKNIX/packages/sysutils/busybox/scripts/init' |
    sed 's/@KERNEL_NAME@/KERNEL/g; s/@DISTRONAME@/ROCKNIX/g' >init.template
echo '3473415af0cf5df44e70259c3392817b1df421a12a617ec083ec018ff51dbc48  init.template' | sha256sum -c -
