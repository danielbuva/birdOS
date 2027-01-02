#!/bin/bash
# Build against a private copy of the completed target SDK. Never add
# application headers or libraries to Buildroot's own package sysroot.
set -eo pipefail
recipe_patch_label() {
    printf 'Applying patch: %s\n' "$1" >&2
}
recipe_patch() {
    local file=$1
    shift
    recipe_patch_label "$file"
    patch "$@" <"$file"
}
recipe_git_apply() {
    local file=$1
    recipe_patch_label "$file"
    git apply "$file"
}
# Source preparation shared with the rootless patch audit. The caller owns
# the otherwise empty build tree and the pinned, read-only source cache.
apps_unpack() {
    local inputs=$1
    shift
    mkdir -p "$2"
    tar --strip-components=1 -xf "$inputs/$1.tgz" -C "$2"
}
apps_prepare_mpv_sources() {
    local inputs=$1 recipe=$2 bird=$3
    apps_unpack "$inputs" mpv mpv
    recipe_patch "$recipe/mpv-chroma-rotation.patch" -d mpv -p1 --fuzz=0
    recipe_patch "$recipe/bird-mpv.patch" -d mpv -p1 --fuzz=0
    # A decoded film goes to the display plane in its own colours (docs/VIDEO_DECODE.md).
    if (( video_decoder )); then recipe_patch "$recipe/mpv-plane-color.patch" -d mpv -p1 --fuzz=0; fi
    cp "$recipe/bird-mpv.h" "$bird/bird-position.h" mpv/player/
}
# The production caller performs the SDK adapter check before this edit.
apps_prepare_mpv_lua() {
    sed -i -E 's@^#include <(lua|lualib|lauxlib)\.h>@#include <luajit-2.1/\1.h>@' mpv/player/lua.c
}
apps_prepare_frontend_inputs() {
    local inputs=$1
    apps_unpack "$inputs" source retroarch
    tar --strip-components=7 -xf "$inputs/patches.tgz" --wildcards \
        '*/projects/ROCKNIX/packages/emulators/libretro/retroarch/patches/*.patch' \
        '*/projects/ROCKNIX/packages/emulators/libretro/retroarch/retroarch-joypads/gamepads/H700 Gamepad.cfg'
    tar -xOf "$inputs/patches.tgz" --wildcards \
        '*/projects/ROCKNIX/packages/rocknix/sources/scripts/setsettings.sh' >setsettings.sh
}
# A game's sound falls to silence and rises again instead of breaking off (docs/AUDIO_SESSION.md, "Clicks at a
# game's edges"). Off until a build with it has been heard on C and leaving a game was timed.
soft_edge=0
# Isolated timing trials only (tools/a53/press). No observers in a normal game.
press_trial=0
# RetroArch opens five libraries when it first needs them (later-libs.py, docs/EMULATORS.md): xz patches, a
# search for fonts, programs beside a compositor, keyboards with letters. Off until it was timed on a handheld.
later_libs=0
# kernel.sh's video_decoder (docs/VIDEO_DECODE.md).
video_decoder=0
# The caller has changed into the extracted RetroArch directory.
apps_patch_frontend() {
    local recipe=$1 contract=$2 patch
    # Achievements that the card answers (docs/ACHIEVEMENTS.md).
    local cheevos=${CHEEVOS:-$recipe/../../apps/achievements}
    sed -i 's/g_drm_connector->modes\[i\].vrefresh);/drm_calc_refresh_rate(\&g_drm_connector->modes[i]));/' ../patches/0004-*.patch
    for patch in ../patches/*.patch; do recipe_git_apply "$patch"; done
    recipe_git_apply "$recipe/h700-pad.patch"
    recipe_git_apply "$recipe/bird-session.patch"
    recipe_git_apply "$recipe/bird-resume.patch"
    recipe_git_apply "$recipe/bird-publish.patch"
    recipe_git_apply "$recipe/bird-exit.patch"
    recipe_git_apply "$recipe/rewind.patch"
    recipe_git_apply "$recipe/bird-media.patch"
    recipe_git_apply "$recipe/bird-pair.patch"
    recipe_git_apply "$recipe/bird-start.patch"
    recipe_git_apply "$recipe/bird-handover.patch"
    recipe_git_apply "$recipe/bird-compress.patch"
    recipe_git_apply "$recipe/bird-load-box.patch"
    recipe_git_apply "$recipe/bird-refresh.patch"
    recipe_git_apply "$recipe/bird-pipewire.patch"
    recipe_git_apply "$recipe/bird-sound-gate.patch"
    recipe_git_apply "$recipe/bird-pace.patch"
    recipe_git_apply "$recipe/bird-exact.patch"
    recipe_git_apply "$recipe/bird-input.patch"
    recipe_git_apply "$recipe/bird-repeat.patch"
    recipe_git_apply "$recipe/bird-leave.patch"
    recipe_git_apply "$recipe/bird-arrive.patch"
    recipe_git_apply "$recipe/bird-lean.patch"
    recipe_git_apply "$recipe/bird-order.patch"
    recipe_git_apply "$cheevos/emulator/retroarch.patch"
    # A frame and a screen effect on a display plane (docs/PICTURE_FRAMES.md).
    recipe_git_apply "$recipe/bird-frame.patch"
    # The performance display on a plane of its own (docs/PERFORMANCE_DISPLAY.md).
    recipe_git_apply "$recipe/bird-stats.patch"
    # Last time and Keep this song (docs/LAST_TIME.md, docs/KEEP_SONG.md).
    recipe_git_apply "$recipe/bird-song.patch"
    # The in-game menu, on the highest plane while it is open (docs/GAME_MENU.md).
    recipe_git_apply "$recipe/bird-menu.patch"
    # Zoom in a game, after the frame's plane and the menu (docs/ZOOM.md).
    recipe_git_apply "$recipe/bird-zoom.patch"
    # Commands only from this handheld (docs/NETPLAY.md#who-can-reach-it).
    recipe_git_apply "$recipe/bird-local.patch"
    # A closing arcade game's state is copied beside the closing (docs/RETURN_PATH.md).
    recipe_git_apply "$recipe/bird-early.patch"
    # Only the core options somebody chose are written down (docs/GAMING_STACK.md#core-options-on-a-card).
    recipe_git_apply "$recipe/bird-options.patch"
    # Our volume and brightness bar in place of a message (docs/MENU.md, The level bar).
    recipe_git_apply "$recipe/bird-level.patch"
    # Its messages over a game drawn as ours (docs/MENU.md, Messages over a game).
    recipe_git_apply "$recipe/bird-message.patch"
    # Undo load and the in-game saves on the card, a start at the title screen (docs/DATA_V1.md).
    recipe_git_apply "$recipe/bird-kept.patch"
    # A big position is packed and unpacked by three threads (docs/GAME_LAUNCH.md, A saved position).
    recipe_git_apply "$recipe/bird-unpack.patch"
    recipe_git_apply "$recipe/bird-game-launch.patch"
    recipe_git_apply "$recipe/bird-gl-programs.patch"
    if (( soft_edge )); then recipe_git_apply "$recipe/sound-soft-edge.patch"; fi
    cp "$recipe/bird-menu.h" "$recipe/bird-menu-plane.h" "$recipe/bird-zoom.h" "$recipe/bird-player.h" .
    cp "${GAME_MENU:-$recipe/../../apps/game-menu}/game-menu.h" bird-game-menu.h
    cp "$cheevos/emulator/bird-cheevos.h" .
    cp "$cheevos/store.h" bird-cheevos-store.h
    cp "$recipe/bird-session.h" "$recipe/bird-resume.h" "$recipe/bird-save.h" "$recipe/bird-close.h" "$recipe/bird-pair.h" "$recipe/bird-sha256.h" "$recipe/bird-kept.h" "$recipe/bird-slots.h" "$recipe/bird-handover.h" "$recipe/bird-pace.h" "$recipe/bird-input.h" "$recipe/bird-arrive.h" "$recipe/bird-udev.h" "$recipe/bird-frame.h" "$recipe/bird-plane-find.h" "$recipe/bird-pip.h" "$recipe/bird-stats.h" "$recipe/bird-stats-choice.h" "$recipe/bird-recap.h" "$recipe/bird-song.h" "$recipe/bird-picture.h" "$recipe/start-order.awk" "$recipe/retroarch-start.txt" .
    cp "${BIRD_LABEL:-$recipe/../../launcher/bird-label.h}" bird-label.h
    cp "${BIRD_WORDS:-$recipe/../../launcher/bird-words.h}" bird-words.h
    cp "$recipe/bird-level.h" "$recipe/bird-osd.h" "$recipe/bird-osd-words.h" .
    cp "${LEVEL_DRAW:-$recipe/../../launcher/bird-level-draw.h}" bird-level-draw.h
    python3 -B "$recipe/h700-pad.py" "../retroarch-joypads/gamepads/H700 Gamepad.cfg" ../setsettings.sh \
        "$contract/bird-device-contract.h" >tasks/bird_h700.h
}
# The source-preparation audit can source these exact functions without
# entering the production build or touching its paths.
if [[ ${BASH_SOURCE[0]} != "$0" ]]; then return 0; fi
host=/work/root/host
export PATH=$host/bin:$host/sbin:$PATH SOURCE_DATE_EPOCH=1794939800
prefix=aarch64-birdos-linux-gnu-
cc=${prefix}gcc
panel=()
if [[ -f /contract/panel.h ]]; then panel=(-include /recipe/selected-panel.h); fi
cxx=${prefix}g++
base=$("$cc" -print-sysroot)
work=/work/apps
sdk=$work/sdk
dest=$work/root
mkdir "$work"
cd "$work"
mkdir -p "$dest/usr/bin" "$dest/usr/lib" licenses
cp -a "$base" "$sdk"
sed "s|$base|$sdk|g" "$host/etc/meson/cross-compilation.conf" >cross
grep -F "$sdk" cross
unpack() { apps_unpack /inputs "$@"; }
meson_build() (
    src=$1
    shift
    meson setup "$src/build" "$src" --cross-file="$work/cross" --buildtype=release \
        --wrap-mode=nodownload --prefix=/usr --libdir=lib -Db_ndebug=true "$@"
    ninja -C "$src/build" -j4
    DESTDIR="$sdk" ninja -C "$src/build" install
)
media() {
    # WirePlumber uses Lua 5.4. Keep the 5.1 JIT ABI private to MPV.
    unpack luajit luajit
    make -C luajit -j4 PREFIX=/usr STATIC_CC="$cc" DYNAMIC_CC="$cc -fPIC" \
        HOST_CC=/usr/bin/gcc TARGET_LD="$cc" TARGET_AR="${prefix}ar rcus" TARGET_STRIP=true \
        TARGET_CFLAGS="-mcpu=cortex-a53 -O2"
    make -C luajit PREFIX=/usr DESTDIR="$sdk" LDCONFIG=true install
    cp luajit/COPYRIGHT licenses/LuaJIT
    unpack placebo placebo
    unpack glad placebo/3rdparty/glad
    unpack vulkan-headers placebo/3rdparty/Vulkan-Headers
    meson_build placebo -Dvulkan=disabled -Dopengl=enabled -Ddemos=false -Dtests=false
    cp placebo/LICENSE licenses/libplacebo
    cp placebo/3rdparty/glad/LICENSE licenses/glad
    cp placebo/3rdparty/Vulkan-Headers/LICENSE.txt licenses/Vulkan-Headers
    apps_prepare_mpv_sources /inputs /recipe /bird
    # Check the retained adapter against the pinned public headers.
    # The independent player handles the same records in its own load path.
    "$cc" --sysroot="$sdk" -D_GNU_SOURCE -DBIRD_MPV_SDK -I"$work/mpv" \
        -fsyntax-only -Wall -Wextra -Werror /bird/mpv-stock.c
    # The SDK's top-level lua.h belongs to WirePlumber's Lua 5.4. Meson
    # puts that directory before LuaJIT's even with -Dlua=luajit.
    apps_prepare_mpv_lua
    meson_build mpv -Dbuild-date=false -Dlibmpv=true -Dsdl2=enabled -Dlua=luajit -Dpipewire=enabled \
        -Dalsa=enabled -Dpulse=enabled -Ddrm=enabled -Dwayland=enabled -Dx11=disabled \
        -Degl=enabled -Degl-wayland=enabled -Degl-drm=enabled -Dvulkan=disabled
    ninja -C mpv/build -t deps >mpv.headers
    grep -Fq '/luajit-2.1/lua.h' mpv.headers
    ! grep -q '/usr/include/lua.h' mpv.headers || exit 1
    cp mpv/LICENSE.* licenses/
    cp -a "$sdk"/usr/lib/{libluajit-5.1,libplacebo}.so.* "$dest/usr/lib/"
    cp "$sdk/usr/bin/mpv" "$dest/usr/bin/"
    # The video window over a game (docs/PIP.md): MPV as a library, and the program
    # that draws with it into the game's top layer. Nothing runs until it is chosen.
    cp -a "$sdk"/usr/lib/libmpv.so.* "$dest/usr/lib/"
    local pip_panel=("${panel[@]}")
    if (( ${#panel[@]} )); then pip_panel+=(-DKIT_COMPACT_HINTS); fi
    "$cc" --sysroot="$sdk" -mcpu=cortex-a53 -O2 -std=gnu11 -Wall -Wextra -Werror -s -fpie -pie \
        -Wl,-z,relro,-z,now "${pip_panel[@]}" -I/recipe -I/kit/apps/kit /kit/tools/pip/bird-pip.c \
        /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c -lmpv -o "$dest/usr/bin/bird-pip"
}
kiosk() (
    export PKG_CONFIG_SYSROOT_DIR=$sdk PKG_CONFIG_LIBDIR=$sdk/usr/lib/pkgconfig:$sdk/usr/share/pkgconfig
    xdg=$sdk/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml
    wayland-scanner server-header "$xdg" xdg-shell-protocol.h
    wayland-scanner client-header "$xdg" xdg-shell-client-protocol.h
    libs=(wlroots-0.19 wayland-server xkbcommon libinput libdrm)
    flags=$(pkg-config --cflags --libs "${libs[@]}")
    cp "${LEVEL_DRAW:-/project/launcher/bird-level-draw.h}" bird-level-draw.h
    # Keep the launcher's freestanding objects separate from the kiosk.
    "$cc" --sysroot="$sdk" -mcpu=cortex-a53 -O2 -std=c11 -ffunction-sections -fdata-sections \
        -Wall -Wextra -Werror "${panel[@]}" -I. -I"${GAME_MENU:-/project/apps/game-menu}" -I/recipe -I/bird/kiosk-protocols /bird/bird-kiosk.c $flags \
        -Wl,-z,now,-z,relro,--gc-sections,--as-needed -o "$dest/usr/bin/bird-kiosk"
)
frontend() (
    # GCC 14.4 needs more than the Docker default stack in cunrolli.
    ulimit -s 65536
    # Each chunk of a state is a complete zlib stream. Link only the reader.
    # The ordinary reader handles short reads and retries. All writes still use zlib.
    unpack libdeflate libdeflate
    cmake -G Ninja -S libdeflate -B libdeflate/build -DCMAKE_TOOLCHAIN_FILE="$host/share/buildroot/toolchainfile.cmake" \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DCMAKE_C_FLAGS_RELEASE="-O3 -mcpu=cortex-a53 -DNDEBUG -fvisibility=hidden" -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
        -DLIBDEFLATE_BUILD_SHARED_LIB=OFF -DLIBDEFLATE_COMPRESSION_SUPPORT=OFF -DLIBDEFLATE_INSTALL=OFF
    python3 -B /recipe/opt-check.py libdeflate/build 3 --last
    ninja -C libdeflate/build -j4
    cp libdeflate/libdeflate.h libdeflate/build/
    cp libdeflate/COPYING licenses/libdeflate
    export CC=$cc CXX=$cxx CFLAGS="--sysroot=$sdk -mcpu=cortex-a53 -O2 -DUDEV_TOUCH_SUPPORT" LDFLAGS="--sysroot=$sdk"
    if (( ${#panel[@]} )); then CFLAGS+=" ${panel[*]}"; fi
    export CXXFLAGS="$CFLAGS" PKG_CONFIG=$host/bin/pkg-config PKG_CONF_PATH=$host/bin/pkg-config
    export PKG_CONFIG_SYSROOT_DIR=$sdk PKG_CONFIG_LIBDIR=$sdk/usr/lib/pkgconfig:$sdk/usr/share/pkgconfig
    apps_prepare_frontend_inputs /inputs
    install -Dm644 'retroarch-joypads/gamepads/H700 Gamepad.cfg' "$dest/usr/share/libretro/autoconfig/H700 Gamepad.cfg"
    # Keep the client stage's RGUI subset aligned with the reviewed
    # final-stage exclusions in assets.sh (checked by the host test).
    tar --strip-components=1 -xf /inputs/assets.tgz -C "$dest/usr/share" \
        --exclude='*/rgui/wallpaper/gadsby_*' --exclude='*/rgui/wallpaper/c1902*' \
        --exclude='*/rgui/wallpaper/jcpenny*' --wildcards '*/rgui/*'
    mkdir "$dest/usr/share/retroarch-assets"
    mv "$dest/usr/share/rgui" "$dest/usr/share/retroarch-assets/"
    cd retroarch
    apps_patch_frontend /recipe /contract
    if (( press_trial )); then
        # Include the observers only in matched lab controls and trials.
        # Drop unused function sections so they still fit the read-ahead budget.
        CFLAGS+=" -DBIRD_PACE_TRIAL"
        LDFLAGS+=" -Wl,--gc-sections"
    fi
    python3 -B /recipe/game-programs.py prepare
    # Exercise the generated table against scoped settings on the builder.
    /usr/bin/cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror "${panel[@]}" -I. /recipe/check-session.c -o ../check-session
    ../check-session
    /usr/bin/cc -std=gnu11 -DHAVE_REWIND -I. -Ilibretro-common/include /recipe/check-rewind.c -o ../check-rewind
    ../check-rewind
    grep -q '"/var/run/drmMode"' gfx/common/drm_common.c
    ./configure --prefix=/usr --host="${prefix%-}" --disable-qt --disable-x11 \
        --disable-alsa --disable-tinyalsa --disable-oss --disable-pulse --enable-udev --enable-zlib --disable-builtinzlib --enable-freetype --disable-sdl2 \
        --enable-kms --enable-ffmpeg --enable-wayland --disable-discord --disable-vg \
        --disable-sdl --disable-neon --enable-opengles --enable-opengles3 --enable-opengles3_1 \
        --disable-opengl --disable-opengl1 --disable-vulkan
    grep -qx "HAVE_BUILTINZLIB = 0" config.mk
    # Only the final frontend takes the archive. start.ld passes LDFLAGS
    # to a C source probe and the media module never opens a save.
    printf 'CFLAGS += -DBIRD_LIBDEFLATE -I%s/libdeflate/build\nretroarch: LIBS += %s/libdeflate/build/libdeflate.a\n' \
        "$work" "$work" >Makefile.local
    if (( later_libs )); then
        python3 -B /recipe/later-libs.py \
            liblzma.so.5=lzma_code,lzma_end,lzma_lzma_preset,lzma_stream_decoder,lzma_stream_encoder \
            libfontconfig.so.1=FcConfigDestroy,FcConfigSubstitute,FcDefaultSubstitute,FcFontMatch,FcInitLoadConfigAndFonts,FcLangNormalize,FcNameParse,FcPatternAdd,FcPatternDestroy,FcPatternGetInteger,FcPatternGetString,FcStrFree \
            libwayland-egl.so.1=wl_egl_window_create,wl_egl_window_destroy,wl_egl_window_resize \
            libwayland-cursor.so.0=wl_cursor_image_get_buffer,wl_cursor_theme_destroy,wl_cursor_theme_get_cursor,wl_cursor_theme_load \
            libxkbcommon.so.0=xkb_context_new,xkb_context_unref,xkb_keymap_mod_get_index,xkb_keymap_new_from_names,xkb_keymap_new_from_string,xkb_keymap_unref,xkb_keysym_to_utf32,xkb_state_key_get_syms,xkb_state_mod_index_is_active,xkb_state_new,xkb_state_unref,xkb_state_update_key,xkb_state_update_mask \
            >bird-later.S
        $CC $CFLAGS -fPIE -c bird-later.S -o bird-later-at.o
        $CC $CFLAGS -fPIE -Wall -Wextra -Werror -c /recipe/bird-later.c -o bird-later.o
        # Only the program's own link, the media module keeps its libraries. A function missing above ends that link.
        printf 'BIRD_LATER = bird-later-at.o bird-later.o $(filter-out -llzma -lfontconfig -lwayland-egl -lwayland-cursor -lxkbcommon,$(LIBS))\n' \
            >>Makefile.local
        sed -i '/^\t$(Q)$(LINK) -o $@ $(RARCH_OBJ)/s/ $(LIBS) / $(BIRD_LATER) /' Makefile
        [[ $(grep -c ' $(BIRD_LATER) ' Makefile) = 1 ]]
    fi
    for flag in KMS UDEV PIPEWIRE DYNAMIC OVERLAY OPENGLES3_1 FFMPEG SSA WAYLAND XKBCOMMON; do
        grep -qx "HAVE_$flag = 1" config.mk || { echo "Missing $flag"; exit 1; }
    done
    # No Cloud Sync: it keeps one record for the save folder, and a game of another system has another
    # folder, so it takes the saves it saw before for deleted and deletes them on the server.
    make -j4 HAVE_UPDATE_ASSETS=0 HAVE_LIBRETRODB=1 HAVE_BLUETOOTH=0 HAVE_NETWORKING=1 HAVE_CLOUDSYNC=0 \
        HAVE_ZARCH=1 HAVE_QT=0 HAVE_LANGEXTRA=1 retroarch libretroarch-media.so
    "${prefix}nm" retroarch | grep ' libdeflate_zlib_decompress_ex$'
    if grep -qa manifest.server retroarch libretroarch-media.so; then  # the sync task's own file
        echo "RetroArch has Cloud Sync in it"; exit 1
    fi
    cp libretroarch-media.so "$dest/usr/lib/"
    cp retroarch "$dest/usr/bin/"
    cp COPYING "$work/licenses/RetroArch"
    for spec in gfx/video_filters:video:filt libretro-common/audio/dsp_filters:audio:dsp; do
        IFS=: read -r folder category ext <<<"$spec"
        make -C "$folder" -j4 compiler="$CC" extra_flags="$CFLAGS"
        install -Dm644 -t "$dest/usr/share/retroarch/filters/64bit/$category" "$folder"/*.so "$folder"/*."$ext"
    done
)
# Full RELRO resolves every symbol before main, so a library added to the
# frontend is paid for at each game start. Bound that, and play a file through
# the module to prove that it loads from the stripped output.
check_frontend() (
    lib=/work/root/target/usr/lib
    path=$dest/usr/lib:$lib:$lib/pulseaudio
    name=retroarch loader=$lib/ld-linux-aarch64.so.1
    if (( press_trial )); then
        grep -aq BIRD_PACE_BUDGET_US "$dest/usr/bin/$name"
    elif grep -aEq 'BIRD_PACE_BUDGET_US|bird_pace_(measure|pull)|Bird late reading' "$dest/usr/bin/$name"; then
        echo "Frame timing hooks in the ordinary frontend" >&2
        exit 1
    fi
    mkdir "$work/media-check"
    cd "$work/media-check"
    run() { HOME=$PWD timeout 60 "$loader" --library-path "$path" "$dest/usr/bin/$name" "$@"; }
    "$loader" --library-path "$path" --list "$dest/usr/bin/$name" >libraries
    if (( later_libs )); then ! grep -E 'lib(lzma|fontconfig|wayland-egl|wayland-cursor|xkbcommon)\.so' libraries || exit 1; fi
    ! grep -E 'not found|lib(av|sw)[a-z]+\.so|libgnutls|libxml2|libass|libSDL|libpulse|libasound' libraries || exit 1
    "${prefix}readelf" -dW "$dest/usr/bin/$name" "$dest/usr/lib/libretroarch-media.so" >dynamic
    [[ $(grep -c 'FLAGS_1.*NOW' dynamic) = 2 ]]
    LD_DEBUG=statistics run --version >statistics 2>&1
    # The last record is the frontend's. timeout prints its own first.
    count=$(awk '/ number of relocations:/ { n=$NF } END { print n+0 }' statistics)
    echo "$name symbol relocations: $count"
    ((count > 0 && count < 8000))
    python3 -c 'import sys; sys.stdout.buffer.write(b"YUV4MPEG2 W32 H32 F25:1 Ip A1:1 C420jpeg\n" + (b"FRAME\n" + bytes(1536)) * 5)' >test.y4m
    printf '%s = "null"\n' video_driver audio_driver input_driver input_joypad_driver >null.cfg
    # There is no display here. The player starts before video setup fails.
    run -v --max-frames=3 -c null.cfg -L ffmpeg test.y4m >play 2>&1 || true
    grep -F '[FFMPEG] Configured worker threads' play || { cat play; exit 1; }
    ! grep -F '[Media]' play || exit 1
)
bluetooth_audio() (
    # These are loaded by the server even for an armhf client.
    # Do not expose codec headers to the general SDK or FFmpeg.
    local stage=$work/codecs pw=/work/root/build/pipewire-1.6.12
    mkdir -p "$stage"
    cd "$stage"
    unpack ldacbt ldac
    unpack libldac ldac/libldac
    unpack freeaptx aptx
    unpack fdk-aac aac
    cp ldac/LICENSE "$work/licenses/ldacBT"
    cp ldac/libldac/LICENSE "$work/licenses/libldac"
    cp ldac/libldac/NOTICE "$work/licenses/libldac.NOTICE"
    cp aptx/COPYING "$work/licenses/libfreeaptx"
    cp aac/NOTICE "$work/licenses/fdk-aac"
    for src in aac ldac; do
        cmake -G Ninja -S "$src" -B "$src/build" -DCMAKE_TOOLCHAIN_FILE="$host/share/buildroot/toolchainfile.cmake" \
            -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
            -DCMAKE_C_FLAGS_RELEASE="-O3 -mcpu=cortex-a53 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O3 -mcpu=cortex-a53 -DNDEBUG" \
            -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS=ON -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
        python3 -B /recipe/opt-check.py "$src/build" 3
        ninja -C "$src/build" -j4
        DESTDIR=$stage ninja -C "$src/build" install
    done
    cp -a usr/lib/lib{ldacBT_*,fdk-aac}.so.* "$dest/usr/lib/"
    plugins="$dest/usr/lib/spa-0.2/bluez5"
    mkdir -p "$plugins"
    for codec in aac ldac aptx; do
        case $codec in
            aac) args=(-lfdk-aac) ;;
            ldac) args=(-DENABLE_LDAC_ABR -Iusr/include/ldac -lldacBT_abr -lldacBT_enc) ;;
            aptx) args=(-Iaptx aptx/freeaptx.c -lsbc) ;;
        esac
        "$cc" -mcpu=cortex-a53 -O2 -fPIC -shared -fvisibility=hidden -fno-strict-aliasing \
            -D_GNU_SOURCE -DCODEC_PLUGIN -DFASTPATH -I"$pw/buildroot-build" -I"$pw/spa/include" \
            -I"$pw/spa/include-private" -Iusr/include -Lusr/lib -Wl,-z,defs,-z,now,-z,relro \
            "$pw/spa/plugins/bluez5"/{a2dp-codec-"$codec",media-codecs}.c "${args[@]}" \
            -o "$plugins/libspa-codec-bluez5-$codec.so"
    done
)
media
kiosk
bluetooth_audio
frontend
find "$dest/usr/bin" "$dest/usr/lib" "$dest/usr/share/retroarch/filters" -type f \
    \( -name '*.so*' -o -path "$dest/usr/bin/*" \) -exec "${prefix}strip" {} +
# Check the stripped executable. A section crossing one boundary costs a whole read.
python3 -B /recipe/game-programs.py check "$dest/usr/bin/retroarch"
check_frontend
(cd "$dest" && find . -type f -print0 | sort -z | xargs -0 sha256sum) >manifest.sha256
pw=/work/root/build/pipewire-1.6.12
"$cc" -std=gnu11 -mcpu=cortex-a53 -O2 -Wall -Werror -I"$pw/spa/include" -I"$pw/spa/plugins/bluez5" \
    /tools/a53/bluez-probe.c -o bluez-probe -ldl
dir=/work/root/target/usr/lib
for codec in aac aptx ldac; do
    "$dir/ld-linux-aarch64.so.1" --library-path "$dest/usr/lib:$dir" ./bluez-probe \
        "$dest/usr/lib/spa-0.2/bluez5/libspa-codec-bluez5-$codec.so" "$codec"
done >bluez-results
# C/C reference vectors. Ignore the final wall-clock field only.
diff -u <(cut -d" " -f1-5 bluez-results) - <<"VECTORS"
aac 48000 32768 20673 b846e525
aac 44100 32768 21851 fab174e0
aptx 48000 32000 32000 d192b8e0
aptx 44100 32000 32000 d192b8e0
ldac 48000 12288 21536 a83623ad
ldac 44100 12288 21536 e02623ed
VECTORS
