#!/bin/bash
# One isolated build per selected core. No installed packs or ROMs.
set -euo pipefail
recipe_patch_label() {
    printf 'Applying patch: %s\n' "$1" >&2
}
recipe_patch() {
    local file=$1
    shift
    recipe_patch_label "$file"
    patch "$@" <"$file"
}
cores_with_discs="beetle_pce_fast flycast2021 genesis_plus_gx neocd pcsx_rearmed picodrive puae2021 yabasanshiro"
# The faster Saturn (docs/SATURN.md): nuubOS's three patches, our translator, tiles and sprites,
# twelve smaller ones and the waiting loops. They were compared with the old emulator as one set, so they go on together, in this order.
# Off until docs/SATURN.md, "Before the Saturn changes go on", has passed.
saturn_fast=0
saturn_changes="nuub-atlas nuub-dirty-bitmap nuub-scsp-idle sh2 draw \
    scroll slots dsp-run effects musashi-bus scu-rest transfer decode block-bases high read map01 wait-loop"
# Repairs to the N64 pictures written after build 20's emulator was closed. All off is build 21's emulator: 20's, and
# Yoshi's Story with GLideN64. Each goes on alone, in the build that C plays the games it names with
# (docs/HANDHELD_CHECKS.md, "N64 repairs, one at a time"). Any mix applies (tools/cloud/check-n64-switches.py).
# Yoshi's Story on gles2n64: texts put together in a second picture, for every game.
n64_second=0
# Rocket: Robot on Wheels is black on gles2n64: a drawing area set once, in the first list.
n64_area=0
# Vigilante 8 on gles2n64: the sky.
n64_sky=0
# Snowboard Kids 2's round blend between two pages.
n64_mask=0
# Less work with the depth picture in GLideN64's games. No picture changes.
n64_nearer=0
# Gauntlet Legends: triangles handed to the picture chip itself.
n64_left=0
# World Driver Championship's and Stunt Racer 64's graphics lists read by GLideN64, not run in the interpreter.
# Off until C has shown both beside the interpreter (tools/a53/gaming-trial/PARALLEL.md, "Boss Game Studios' program").
n64_boss=0
# An N64 position carries the picture on the screen, so a page the game draws once is there again after coming
# back. Off until C has timed leaving a game with it (docs/HANDHELD_CHECKS.md, "N64 pages after coming back").
n64_page=0
# The N64 translator's shorter ways: interrupts off and on, and conditional branches joined to their target.
# Off until build 20 is signed and C has played with it (PARALLEL.md, "Shorter ways for the translator").
n64_shorter=0
# The programs of N64 games compiled with the build (docs/MESA_FIRST.md, "Compiled with the build"): the emulator names
# them to the driver, and image.sh makes them. Off until B has shown a first picture with and without them.
n64_ready=0
# Leave the initially empty N64 tables alone on first use (docs/GAME_LAUNCH.md).
n64_first=1
# Ask Linux for the Ari64 address map pages during N64 power-on (docs/GAME_LAUNCH.md).
n64_map=0
# The N64 translator asks about all 29 registers at once instead of one after the other. It writes the same code.
# Fewer long pauses (PARALLEL.md, "Pauses while a game is translated"). On since build 25.
n64_translate=1
# A rectangle's texture is no larger than what the rectangle reads: a game made 30 of 1,024 by 256 dots for one
# picture (PARALLEL.md, "Textures larger than what is drawn"). On since build 25.
n64_corner=1
# A loaded Game Boy Advance state goes on just as it did when it was saved (docs/GO_BACK.md, "The repair alone").
# For build 22, off until then. The build then checks it with check-runahead.py --mended.
mgba_rest=0
# Less work in the six light cores, the same pictures, sound and states bit for bit. Each name is a patch.
# Timed on B with build 24 (tools/a53/light/RESULTS.md, "On a handheld").
light_changes="gambatte-palette gambatte-steps nestopia-sprites genesis-envelopes genesis-planes \
pce-io pce-rows pce-ram pce-wave snes9x-backdrop snes9x-voices snes9x-palette snes9x-half \
mgba-objects mgba-thumb mgba-arm mgba-stall mgba-region \
mgba-jump mgba-change mgba-flags mgba-multiply mgba-blocks mgba-thumb-hold mgba-thumb-ram mgba-arm-hold mgba-arm-ram"
light() {
    [[ " $light_changes " = *" $1 "* ]] || return 0
    case "$1" in
        nestopia-sprites) sed -i 's/\r$//' source/core/NstPpu.[ch]pp ;;
        genesis-envelopes) sed -i 's/\r$//' core/sound/ym2612.c ;;
        mgba-multiply|mgba-thumb-ram|mgba-arm-ram) cp "$recipe/mgba-near.h" include/mgba/internal/arm/near.h ;;
    esac
    recipe_patch "$recipe/$1.patch" -p1 --fuzz=0
}
# Pinned core source preparation. Production supplies its existing aarch64
# vendor work tree; the audit supplies a disposable tree with the same paths.
cores_vendor_inputs() {
    local inputs=$1
    tar --strip-components=6 -xf "$inputs/patches.tgz" --wildcards '*/projects/ROCKNIX/packages/emulators/libretro/*/patches/*'
}
# package and sha intentionally return the root lock's values to the caller:
# the real build's per-core flags still use that exact source revision.
cores_prepare_source() {
    local inputs=$1 recipe=$2 vendor=$3 core=$4 arch=$5
    local hash owner pkg path repo revision file patch
    package= sha=
    while read -r hash owner pkg path repo revision; do
        [[ $owner = "$core" ]] || continue
        file=$inputs/core/$owner.tgz
        if [[ $path = . ]]; then
            package=$pkg
            sha=$revision
        else
            mkdir -p "$path"
            file=$inputs/core/$owner-${path##*/}.tgz
        fi
        echo "$hash  $file" | sha256sum -c -
        tar -xf "$file" --strip-components=1 -C "$path"
    done <"$recipe/cores.lock"
    [[ -n $package && -n $sha ]]
    for patch in "$vendor/$package"/patches/{,"$arch"/}*.patch; do
        if [[ -f $patch ]]; then
            # The PlayStation core has another drawing thread now, and pcsx-options.patch turns it on.
            if [[ $patch = */pcsx_rearmed-patch-enable-threaded-rendering.patch ]]; then
                printf 'Not needed any more: %s\n' "$patch" >&2
            else
                recipe_patch_label "$patch"
                sed 's/@DEVICE@/H700/g' "$patch" | patch -p1 --fuzz=0
            fi
        fi
    done
    case "$core" in
        gambatte|beetle_pce_fast|nestopia|genesis_plus_gx) bash "$recipe/core-options.sh" "$core" ;;
    esac
    # The -pixels patches keep the output and let the color lookups overlap: see
    # docs/CORTEX_A53.md. The others mend what a core loses.
    # Preserve cartridge flash through reopening, snapshots and remaps.
    case "$core" in
        a5200)
            recipe_patch "$recipe/a5200-analog-response.patch" -p1 --fuzz=0
            recipe_patch "$recipe/a5200-rgb565.patch" -p1 --fuzz=0 ;;
        freeintv)
            sed -i 's/\r$//' src/cart.c src/memory.[ch] src/ivoice.c
            recipe_patch "$recipe/freeintv-voice-state.patch" -p1 --fuzz=0
            recipe_patch "$recipe/freeintv-method4-ram.patch" -p1 --fuzz=0 ;;
        o2em)
            sed -i 's/\r$//' src/vdc.c
            recipe_patch "$recipe/o2em-quad-height.patch" -p1 --fuzz=0 ;;
        prosystem)
            sed -i 's/\r$//' core/Cartridge.c
            recipe_patch "$recipe/prosystem-mapper-bits.patch" -p1 --fuzz=0 ;;
        arq_gba)
            recipe_patch "$recipe/arqgba-crc.patch" -p1 --fuzz=0
            recipe_patch "$recipe/arqgba-arrive.patch" -p1 --fuzz=0
            recipe_patch "$recipe/arqgba-states.patch" -p1 --fuzz=0
            recipe_patch "$recipe/arqgba-sound.patch" -p1 --fuzz=0
            recipe_patch "$recipe/arqgba-tilt.patch" -p1 --fuzz=0 ;;
        beetle_ngp) recipe_patch "$recipe/ngp-flash.patch" -p1 --fuzz=0; recipe_patch "$recipe/ngp-lineage.patch" -p1 --fuzz=0 ;;
        mgba)
            recipe_patch "$recipe/mgba-log-filter.patch" -p1 --fuzz=0
            recipe_patch "$recipe/mgba-bank.patch" -p1 --fuzz=0
            light mgba-objects
            recipe_patch "$recipe/mgba-settle.patch" -p1 --fuzz=0
            recipe_patch "$recipe/mgba-arrive.patch" -p1 --fuzz=0
            light mgba-thumb
            light mgba-arm
            recipe_patch "$recipe/mgba-fast.patch" -p1 --fuzz=0
            light mgba-stall
            recipe_patch "$recipe/mgba-small-save.patch" -p1 --fuzz=0
            recipe_patch "$recipe/mgba-lists.patch" -p1 --fuzz=0
            if (( mgba_rest )); then recipe_patch "$recipe/mgba-rest.patch" -p1 --fuzz=0; fi
            light mgba-region
            recipe_patch "$recipe/mgba-tilt.patch" -p1 --fuzz=0
            # Black until a game shows its first line, not the white of a display that is still off.
            recipe_patch "$recipe/mgba-first.patch" -p1 --fuzz=0
            light mgba-jump
            light mgba-change
            light mgba-flags
            light mgba-multiply
            light mgba-blocks
            light mgba-thumb-hold
            light mgba-thumb-ram
            light mgba-arm-hold
            light mgba-arm-ram
            # A start on plain white or gray is shown as black, here and in the Game Boy emulator.
            cp "$recipe/bird-white.h" src/platform/libretro/
            recipe_patch "$recipe/mgba-white.patch" -p1 --fuzz=0 ;;
        # One memory card, no message over the game, and both helper threads. Then the picture after a
        # load, and BIOS files of other regions left alone.
        pcsx_rearmed)
            recipe_patch "$recipe/pcsx-options.patch" -p1 --fuzz=0
            recipe_patch "$recipe/pcsx-still.patch" -p1 --fuzz=0
            recipe_patch "$recipe/pcsx-bios.patch" -p1 --fuzz=0
            # The project's repairs of December 2026, then code that a game replaces while
            # the second thread still translates it.
            recipe_patch "$recipe/pcsx-fixes.patch" -p1 --fuzz=0
            recipe_patch "$recipe/pcsx-thread.patch" -p1 --fuzz=0 ;;
        # Keep the copy unit and the bank of a loaded state inside their memory.
        potator) recipe_patch "$recipe/potator-bounds.patch" -p1 --fuzz=0 ;;
        pokemini|handy) recipe_patch "$recipe/$core-battery.patch" -p1 --fuzz=0 ;;
        # Find a game by a number instead of 24,858 names, unpack its files on three
        # cores while the driver asks for them, and unscramble the graphics on four.
        fbneo)
            recipe_patch "$recipe/fbneo-start.patch" -p1 --fuzz=0
            # The Z80 without the Spectrum's bookkeeping, two FM voices after a load, and the
            # SH-2 of November 2026 (Street Fighter III) with states and transfers as before.
            recipe_patch "$recipe/fbneo-z80.patch" -p1 --fuzz=0
            recipe_patch "$recipe/fbneo-pan.patch" -p1 --fuzz=0
            recipe_patch "$recipe/fbneo-sh2.patch" -p1 --fuzz=0
            # Cave's later shooters: the project's faster SH-3 and drawing of December 2026.
            # With saved positions of half the size.
            recipe_patch "$recipe/fbneo-cv1k.patch" -p1 --fuzz=0
            recipe_patch "$recipe/fbneo-vram.patch" -p1 --fuzz=0
            python3 -B "$recipe/fbneo-names.py" src/dep/generated/driverlist.h ;;
        # Say so when a state was refused. Then keep the sound still on its way and
        # what no register tells, and don't let saving move the machine.
        gambatte)
            recipe_patch "$recipe/gambatte-refuse.patch" -p1 --fuzz=0
            light gambatte-palette
            recipe_patch "$recipe/gambatte-state.patch" -p1 --fuzz=0
            light gambatte-steps
            # The game's clock when the handheld's went back.
            recipe_patch "$recipe/gambatte-clock.patch" -p1 --fuzz=0
            # The link cable over Wi-Fi: docs/NETPLAY.md.
            recipe_patch "$recipe/gambatte-link.patch" -p1 --fuzz=0
            cp "$recipe/bird-white.h" libgambatte/libretro/
            recipe_patch "$recipe/gambatte-white.patch" -p1 --fuzz=0 ;;
        puae2021)
            recipe_patch "$recipe/puae-refuse.patch" -p1 --fuzz=0
            recipe_patch "$recipe/puae-load.patch" -p1 --fuzz=0 ;;
        vice_x64|vice_xvic|vice_xplus4|vice_x128|vice_xpet)
            sed -i 's/\r$//' libretro/libretro-core.c
            recipe_patch "$recipe/vice-load.patch" -p1 --fuzz=0
            # The C128's first picture claimed a width its canvas did not have.
            if [ "$core" = vice_x128 ]; then recipe_patch "$recipe/vice-crop.patch" -p1 --fuzz=0; fi ;;
        # The PC-98's ADPCM-B sources are missing from upstream's list: the core would not load.
        np2kai)
            sed -i 's/\r$//' sdl/Makefile.common sdl/libretro/libretro.c sdl/libretro/libretro_core_options.h
            recipe_patch "$recipe/np2kai-adpcm.patch" -p1 --fuzz=0
            recipe_patch "$recipe/np2kai-pad-state.patch" -p1 --fuzz=0 ;;
        # No firmware of Apple or of the clone makers: the person's own, from BIOS/apple2.
        applewin) recipe_patch "$recipe/applewin-roms.patch" -p1 --fuzz=0 ;;
        # No recorded arcade samples are shipped, and it could hang on leaving without unload.
        hypseushw) recipe_patch "$recipe/hypseushw.patch" -p1 --fuzz=0 ;;
        # A game's folder holds many files and the menu lists one, an empty .ecwolf beside them.
        ecwolf) recipe_patch "$recipe/ecwolf-marker.patch" -p1 --fuzz=0 ;;
        nestopia)
            sed -i 's/\r$//' source/core/NstApu.cpp source/core/NstVideoFilterNone.cpp \
                source/core/Nst{Cartridge,CartridgeInes,Crc32,ImageDatabase}.cpp source/core/NstImageDatabase.hpp \
                source/core/api/NstApiCartridge.[ch]pp
            sed -i 's/\r$//' source/core/board/NstBoardNamcot163.cpp
            recipe_patch "$recipe/nestopia-n163-rate.patch" -p1 --fuzz=0
            recipe_patch "$recipe/nestopia-state.patch" -p1 --fuzz=0
            light nestopia-sprites
            recipe_patch "$recipe/nestopia-pixels.patch" -p1 --fuzz=0
            recipe_patch "$recipe/nestopia-start.patch" -p1 --fuzz=0 ;;
        # FM busy time, bus refresh, pads and the sound still on its way.
        genesis_plus_gx)
            sed -i 's/\r$//' core/state.[ch] core/system.[ch] core/sound/sound.[ch] core/input_hw/gamepad.[ch] core/vdp_render.c core/loadrom.c core/z80/z80.c libretro/libretro.c
            light genesis-envelopes
            recipe_patch "$recipe/genesis-state.patch" -p1 --fuzz=0
            recipe_patch "$recipe/genesis-pixels.patch" -p1 --fuzz=0
            light genesis-planes
            recipe_patch "$recipe/genesis-start.patch" -p1 --fuzz=0 ;;
        # Each channel's last level and the sound still on its way. Look before a load.
        beetle_pce_fast)
            sed -i 's/\r$//' mednafen/pce_fast/pcecd.h
            light pce-wave
            light pce-io
            recipe_patch "$recipe/pce-fast-state.patch" -p1 --fuzz=0
            light pce-rows
            recipe_patch "$recipe/pce-pixels.patch" -p1 --fuzz=0
            light pce-ram
            recipe_patch "$recipe/pce-start.patch" -p1 --fuzz=0
            # Later repairs of the project's own: lists of discs, a line buffer that was too short.
            recipe_patch "$recipe/pce-discs.patch" -p1 --fuzz=0 ;;
        # A game file may be refused, but never end the frontend. No fingerprints of the game.
        snes9x)
            light snes9x-backdrop
            recipe_patch "$recipe/snes9x-load.patch" -p1 --fuzz=0
            light snes9x-voices
            recipe_patch "$recipe/snes9x-pixels.patch" -p1 --fuzz=0
            light snes9x-palette
            light snes9x-half
            recipe_patch "$recipe/snes9x-start.patch" -p1 --fuzz=0
            # Later repairs of the project's own to the SuperFX and Top Gear 3000's chip.
            recipe_patch "$recipe/snes9x-chips.patch" -p1 --fuzz=0
            recipe_patch "$recipe/snes9x-cpu.patch" -p1 --fuzz=0 ;;
        # Load a state right after saving one, as undo does. Tell the driver each
        # draw's vertex range. Unpack large disc reads beside the game, at a steady
        # pace, which pays for the pictures the range adds: they belong together. The
        # new name of the option keeps old saved settings from turning that off.
        # The console's language follows the menu's, under a new name for the same reason.
        # The sound channels and the display lists give the same results in fewer cycles.
        # A state never gets longer than its place, and one that did loads or is refused.
        # The machine stands still behind the menu while it loads too, and always closes.
        flycast2021)
            recipe_patch "$recipe/flycast-lock.patch" -p1 --fuzz=0
            recipe_patch "$recipe/flycast-range.patch" -p1 --fuzz=0
            sed -i 's/"_gdrom_fast_loading"/"_disc_fast_loading"/' core/libretro/libretro.cpp core/libretro/libretro_core_options{,_intl}.h
            recipe_patch "$recipe/flycast-ahead.patch" -p1 --fuzz=0
            sed -i 's/"_language"/"_console_language"/' core/libretro/libretro.cpp core/libretro/libretro_core_options{,_intl}.h
            recipe_patch "$recipe/flycast-language.patch" -p1 --fuzz=0
            recipe_patch "$recipe/flycast-voices.patch" -p1 --fuzz=0
            recipe_patch "$recipe/flycast-lists.patch" -p1 --fuzz=0
            recipe_patch "$recipe/flycast-state-size.patch" -p1 --fuzz=0
            recipe_patch "$recipe/flycast-pause.patch" -p1 --fuzz=0
            recipe_patch "$recipe/flycast-extract.patch" -p1 --fuzz=0 ;;
        # ParaLLEl N64. It keeps the name of the core before it, which every card's
        # catalogue and saves use. Without Angrylion, which has no license file, and
        # without paraLLEl, which needs Vulkan. GLideN64 wants two files of its folder.
        mupen64plus_next)
            recipe_patch "$recipe/parallel-angrylion.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-start.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-gamma.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-repeat.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-microcode.patch" -p1 --fuzz=0
            sed -i 's/\r$//' mupen64plus-video-gliden64/src/{Graphics/OpenGLContext/GLFunctions.h,PluginAPI.c}
            recipe_patch "$recipe/parallel-renderer.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-files.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-backgrounds.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-textures.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-commands.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-drawing.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-lookups.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-memory.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-rectangles.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-readback.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-programs.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-colours.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-direct.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-aside.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-small.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-screen.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-again.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-edges.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-ordinary.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-fog.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-factor5.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-pixels.patch" -p1 --fuzz=0
            if (( n64_page )); then recipe_patch "$recipe/parallel-return.patch" -p1 --fuzz=0; fi
            recipe_patch "$recipe/parallel-late.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-leave.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-haze.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-dots.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-twice.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-rows.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-wrap.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-turn.patch" -p1 --fuzz=0
            recipe_patch "$recipe/parallel-border.patch" -p1 --fuzz=0
            if (( n64_second )); then recipe_patch "$recipe/parallel-second.patch" -p1 --fuzz=0; fi
            if (( n64_area )); then recipe_patch "$recipe/parallel-area.patch" -p1 --fuzz=0; fi
            if (( n64_sky )); then recipe_patch "$recipe/parallel-sky.patch" -p1 --fuzz=0; fi
            if (( n64_mask )); then recipe_patch "$recipe/parallel-mask.patch" -p1 --fuzz=0; fi
            if (( n64_nearer )); then recipe_patch "$recipe/parallel-nearer.patch" -p1 --fuzz=0; fi
            if (( n64_left )); then recipe_patch "$recipe/parallel-left.patch" -p1 --fuzz=0; fi
            if (( n64_boss )); then recipe_patch "$recipe/parallel-boss.patch" -p1 --fuzz=0; fi
            if (( n64_shorter )); then
                recipe_patch "$recipe/parallel-interrupts.patch" -p1 --fuzz=0
                recipe_patch "$recipe/parallel-joined.patch" -p1 --fuzz=0
            fi
            if (( n64_translate )); then recipe_patch "$recipe/parallel-translate.patch" -p1 --fuzz=0; fi
            if (( n64_corner )); then recipe_patch "$recipe/parallel-corner.patch" -p1 --fuzz=0; fi
            if (( n64_ready )); then recipe_patch "$recipe/parallel-ready.patch" -p1 --fuzz=0; fi
            if (( n64_first )); then recipe_patch "$recipe/parallel-first.patch" -p1 --fuzz=0; fi
            if (( n64_map )); then recipe_patch "$recipe/parallel-map.patch" -p1 --fuzz=0; fi
            rm -rf mupen64plus-video-angrylion mupen64plus-rsp-paraLLEl ;;
        mame2003_plus)
            recipe_patch "$recipe/mame-start.patch" -p1 --fuzz=0 ;;
        # Saves go with every other core's, not beside the game among the ROMs.
        # A new save is written beside the old one, which stays whole until then.
        easyrpg)
            recipe_patch "$recipe/easyrpg-saves.patch" -p1 --fuzz=0
            cp "$recipe/bird-beside.h" "$recipe/bird-save.h" src/
            recipe_patch "$recipe/easyrpg-beside.patch" -p1 --fuzz=0 ;;
        dosbox_pure)
            cp "$recipe/dos-save.h" "$recipe/bird-save.h" src/dos/
            recipe_patch "$recipe/dosbox-saves.patch" -p1 --fuzz=0
            # No line about a MIDI output nobody can set up over every game.
            recipe_patch "$recipe/dosbox-midi.patch" -p1 --fuzz=0 ;;
        # The engine data is in the system, not on the card. Upstream's Makefile would
        # also clone its two dependencies, which the lock file already unpacked.
        scummvm)
            recipe_patch "$recipe/scummvm-data.patch" -p1 --fuzz=0
            # An empty .scummvm file, as the card's index leaves one, means "find out".
            recipe_patch "$recipe/scummvm-hook.patch" -p1 --fuzz=0
            # Leaving always gets through to the engine, saves first and skips its pauses.
            recipe_patch "$recipe/scummvm-leave.patch" -p1 --fuzz=0
            cp "$recipe/bird-beside.h" "$recipe/bird-save.h" backends/platform/libretro/include/
            recipe_patch "$recipe/scummvm-saves.patch" -p1 --fuzz=0
            printf '#!/bin/sh\necho 0\n' >backends/platform/libretro/scripts/configure_submodules.sh ;;
        # Carry the sound still on its way to the speaker in states, and
        # Gearsystem's sound chip.
        stella|fuse|gearsystem)
            recipe_patch "$recipe/$core-state.patch" -p1 --fuzz=0
            # Registers as they are after switching on must not lead outside the picture memory.
            if [[ $core = gearsystem ]]; then
                recipe_patch "$recipe/gearsystem-fm-output.patch" -p1 --fuzz=0
                recipe_patch "$recipe/gearsystem-start.patch" -p1 --fuzz=0
                recipe_patch "$recipe/gearsystem-old-modes.patch" -p1 --fuzz=0
            fi
            if [[ $core = stella ]]; then recipe_patch "$recipe/stella-start.patch" -p1 --fuzz=0; fi ;;
        # A sound thread that can sleep, off by default.
        yabasanshiro)
            sed -i 's/\r$//' yabause/src/yabause.c
            recipe_patch "$recipe/saturn-sound.patch" -p1 --fuzz=0
            recipe_patch "$recipe/saturn-state.patch" -p1 --fuzz=0
            recipe_patch "$recipe/saturn-start.patch" -p1 --fuzz=0
            recipe_patch "$recipe/saturn-pal.patch" -p1 --fuzz=0
            if (( saturn_fast )); then
                sed -i 's/\r$//' yabause/src/vidogl.c yabause/src/scu.c
                for patch in $saturn_changes; do recipe_patch "$recipe/saturn-$patch.patch" -p1 --batch --fuzz=0; done
            fi ;;
    esac
    # Compressed disc images, with the same bytes in under half the work.
    if [[ " $cores_with_discs " = *" $core "* ]]; then python3 -B "$recipe/disc/disc-fast.py" .; fi
}
# Read a made-up image through the core's own objects, in the folder it was built in.
cores_check_disc() {
    local recipe=$1 probe=$2 header
    shift 2
    local -a objects
    header=$(find . -path '*/include/libchdr/chd.h' -not -path '*libretro-common*')
    mapfile -t objects < <(find . -type f -name '*.o' | grep -E '/(libchdr|lzma|7zip|zlib|libz|zstd|flac|libretro-common)[^/]*/' | sort)
    # The unpackers name a few helpers of the core that reading an image never calls.
    "$CC" -O2 -DINLINE=inline -I"${header%/libchdr/chd.h}" $(find . -name retro_inline.h -printf "-I%h ") "$recipe/disc/check-disc.c" "${objects[@]}" \
        -Wl,--warn-unresolved-symbols -lm -lpthread -o "$probe"
    # Not the SDK's, which has no lzma.
    /usr/bin/python3 -B "$recipe/disc/check-disc.py" "$@" "$probe"
}
# These pre-build source edits were interleaved with the per-core build
# argument cases. The production callers remain at those same positions.
cores_build_source_edits() {
    case "$1" in
        fbneo)
            sed -i 's/-static-libgcc -static-libstdc++/-static-libgcc/' src/burner/libretro/Makefile ;;
        flycast2021)
            sed -i 's/define CORE_OPTION_NAME "reicast"/define CORE_OPTION_NAME "flycast2021"/g' core/libretro/libretro_core_option_defines.h
            # A block comment in SelectFramebuffer also swallows Render.
            # Restore the matching allocation, draw and deletion methods.
            sed -i '/^void PostProcessor::Init()/,$ {s|/\*||g; s|\*/||g;}' core/rend/gles/postprocess.cpp
            echo '53c6c56a7374f323a7085f73faf7ff12935b039e060a1ec4087160bc27aeb547  core/rend/gles/postprocess.cpp' | sha256sum -c - ;;
    esac
}
setup() {
    export PATH=/work/root/host/bin:$PATH SOURCE_DATE_EPOCH=1794939800
    arch=aarch64
    prefix=aarch64-birdos-linux-gnu-
    export CC=${prefix}gcc CXX=${prefix}g++ AR=${prefix}ar RANLIB=${prefix}ranlib STRIP=${prefix}strip
    export CFLAGS="-mcpu=cortex-a53 -O2" CXXFLAGS="-mcpu=cortex-a53 -O2"
    export BUILD_SYSROOT=$("$CC" -print-sysroot)
    base=/work/cores
    mkdir -p "$base"
    # Always the same folder, so that a path which ends up in a program can't make two
    # builds of one emulator differ. One build at a time therefore.
    exec 9>"$base/build.lock"
    flock -n 9 || { echo "another build of emulators works in $base" >&2; exit 1; }
    work=$base/build
    rm -rf "$work"
    mkdir "$work"
    trap 'rm -rf "$work"' EXIT
    cd "$work"
    cores_vendor_inputs /inputs
    mkdir info
    tar --strip-components=1 -xf /inputs/info.tgz -C info
    # The ELF export list cannot detect an unresolved call inside the core.
    # Reuse the optimizer's metadata probe with only the new target libraries.
    tar -xf /inputs/source.tgz --strip-components=3 --wildcards '*/libretro-common/include/libretro.h'
    "$CC" -I. -O2 /tools/a53/core-probe.c -ldl -o probe
    "$CC" -I. -O2 /tools/a53/core-observe.c -ldl -o observe
    "$CC" -I. -O2 /recipe/check-tilt.c -ldl -o tilt
    python3 -B /tools/a53/frame_roms.py games
    lib=/work/root/target/usr/lib
    loader=("$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib")
    # The toolchain file takes a Release build's -O3 away (opt-check.py).
    export CMAKE_EXPORT_COMPILE_COMMANDS=ON
    o3=(-DCMAKE_C_FLAGS_RELEASE="-O3 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O3 -DNDEBUG")
}
check_load() {
    local file=$1
    "${loader[@]}" --list "$file" >"$work/imports"
    awk -v dir="$lib/" '
        $1 == "linux-vdso.so.1" || index($1,dir) == 1 { next }
        $2 != "=>" || index($3,dir) != 1 { print; exit 1 }
    ' "$work/imports"
    timeout 8 "${loader[@]}" "$work/probe" "$file"
}
# Link the recipe's checks to the same objects as the core.
check_flash() {
    local probe="$work/flash-$1" saves="$work/saves-$1" before
    local -a objects flags
    mapfile -t objects < <(find . -name '*.o' -type f | sort)
    run() { timeout 60 "${loader[@]}" "$probe" "$@"; }
    if [[ $1 = mgba ]]; then
        # The core's own compile line for its battery code, from CMake.
        mapfile -t flags < <(python3 -B -c 'import json, shlex
for entry in json.load(open("build/compile_commands.json")):
    if entry["file"].endswith("/src/gba/savedata.c") and "mgba_libretro.dir" in entry["command"]:
        print("\n".join(t for t in shlex.split(entry["command"]) if t.startswith(("-D", "-I"))))
        break')
        (( ${#flags[@]} ))
        mapfile -t objects < <(find build/CMakeFiles/mgba_libretro.dir -name '*.o' -type f | sort)
        "$CC" -O1 -std=gnu11 "${flags[@]}" -Iinclude -Isrc /recipe/check-mgba.c "${objects[@]}" -lm -lpthread -o "$probe"
        run >/dev/null
        # This one includes the frontend interface to reach its battery.
        mapfile -t objects < <(printf '%s\n' "${objects[@]}" | grep -v '/platform/libretro/libretro\.c\.o$')
        "$CC" -O1 -std=gnu11 "${flags[@]}" -Iinclude -Isrc -I. /recipe/check-mgba-state.c "${objects[@]}" -lm -lpthread -o "$probe"
        run
        return
    fi
    "$CC" -O1 -Ilibretro-common/include -c /recipe/check-ngp.c -o "$probe.o"
    "$CXX" "$probe.o" "${objects[@]}" -lm -o "$probe"
    mkdir "$saves"
    size() { [[ $(stat -c %s "$saves/test.flash") = "$1" ]]; }
    run "$saves" w201000=34 w201100=66 w201200=79; size 784
    run "$saves" s w201100=87 s; size 784
    run "$saves" w201100=88; size 784
    run "$saves" e201000=34 e201100=88 e201200=79
    before=$(stat -c %i.%y "$saves/test.flash")
    run "$saves"; [[ $(stat -c %i.%y "$saves/test.flash") = "$before" ]]
    run "$saves" w201100=99 f; size 784
    run "$saves" e201100=88 w203000=12 c
    run "$saves" e203000=12 R210000+180=5a s; run "$saves" e210000=5a e21ff00=5a e227f00=5a
    head -c 100 "$saves/test.flash" >"$saves/cut"; cp "$saves/cut" "$saves/test.flash"
    run "$saves" w201000=34
    cmp "$saves/cut" "$saves/test.flash.damaged0"
    run "$saves" e201000=34
    # A chosen older state alone leaves the newer file. A save after it wins.
    rm "$saves"/*
    run "$saves" pempty w201000=34 pold w201000=35
    run "$saves" lempty e201000=0; run "$saves" e201000=35
    run "$saves" lold e201000=34; run "$saves" e201000=35
    run "$saves" w201000=38 lold; run "$saves" e201000=38
    run "$saves" lold w201100=44; run "$saves" e201000=34 e201100=44
    # Run-ahead loads the state it just saved. The page still needs saving.
    run "$saves" w201000=45 s s; run "$saves" e201000=45
    # Automatic states. The normal exit, then each half arriving alone.
    run "$saves" w201000=50 pauto; cp "$saves/test.flash" "$saves/before"
    run "$saves" rauto e201000=50 w201000=51 pnext; run "$saves" e201000=51
    run "$saves" xauto e201000=51 rnext e201000=51; run "$saves" e201000=51
    cp "$saves/before" "$saves/test.flash"
    run "$saves" e201000=50 rnext e201000=51; run "$saves" e201000=51
    rm "$saves/test.flash"
    run "$saves" rnext e201000=51; run "$saves" e201000=51
    # An older slot, resumed later without another save in the game.
    run "$saves" lauto e201000=50 pheld k; run "$saves" rheld e201000=50 pheld
    run "$saves" e201000=51 rheld e201000=50
    # Refused input leaves the cartridge alone.
    head -c 64 /dev/zero >"$saves/zero"; head -c 4000 "$saves/auto" >"$saves/short"
    run "$saves" xzero xshort e201000=51; run "$saves" e201000=51
}
# Both builds must play the cartridges alike: same pictures, samples and memory.
train() {
    local counts="$work/counts-$core" game
    play() {
        for game in "$@"; do
            timeout 300 "${loader[@]}" "$work/observe" "$so" "$work/games/$game" play 60 600 0
        done
    }
    build "-fprofile-generate -fprofile-dir=$counts"
    play "$@" >"$counts.first"
    [[ -s $counts.first && -n $(find "$counts" -name '*.gcda' -size +0 -print -quit) ]]
    find . -name '*.o' -delete
    rm "$so"
    # Functions the cartridges never reach are compiled as usual, not for size.
    build "-fprofile-use=$counts -fprofile-partial-training -Wno-missing-profile"
    play "$@" | cmp "$counts.first" -
}

# What EasyRPG needs and the system doesn't have, built into the core. The rest
# (pixman, expat, PNG, zlib, FreeType, libsndfile) is the system's own.
easyrpg_libraries() {
    local deps=$PWD/deps/install toolchain=/work/root/host/share/buildroot/toolchainfile.cmake
    mkdir -p "$deps/include" "$deps/lib"
    # The toolchain file only looks in the system root: add ours after it.
    printf 'list(APPEND CMAKE_FIND_ROOT_PATH "%s")\n' "$deps" >deps/find.cmake
    dep() { # name source options...
        local name=$1 source=$2
        shift 2
        cmake -S "$source" -B "deps/build-$name" -DCMAKE_TOOLCHAIN_FILE="$toolchain" \
            -DCMAKE_PROJECT_INCLUDE="$PWD/deps/find.cmake" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
            -DBUILD_TESTING=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_INSTALL_PREFIX="$deps" \
            -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_PREFIX_PATH="$deps" -DCMAKE_POLICY_VERSION_MINIMUM=3.5 "${o3[@]}" "$@"
        python3 -B /recipe/opt-check.py "deps/build-$name" 3
        cmake --build "deps/build-$name" -j4
        cmake --install "deps/build-$name"
    }
    dep fmt deps/fmt -DFMT_TEST=OFF -DFMT_DOC=OFF
    dep ogg deps/ogg
    dep vorbis deps/vorbis
    dep samplerate deps/libsamplerate -DLIBSAMPLERATE_EXAMPLES=OFF
    dep mpg123 deps/mpg123/ports/cmake -DBUILD_PROGRAMS=OFF -DBUILD_LIBOUT123=OFF
    # inih has no CMake project. CFLAGS are split into words on purpose.
    "$CC" $CFLAGS -fPIC -c deps/inih/ini.c -o deps/inih/ini.o
    "$AR" rcs "$deps/lib/libinih.a" deps/inih/ini.o
    cp deps/inih/ini.h "$deps/include/"
    # Without ICU: a game's text in another encoding than Latin shows wrong.
    dep lcf deps/liblcf -DLIBLCF_WITH_ICU=OFF -DLIBLCF_UPDATE_MIMEDB=OFF
}
one() (
    core=$1
    target="$base/core-${core//_/-}"
    [[ ! -e $target ]] || { echo "$target exists" >&2; exit 1; }
    mkdir "$work/src-$core"
    cd "$work/src-$core"
    cores_prepare_source /inputs /recipe "$work" "$core" "$arch"
    output=${core}_libretro
    metadata=$output
    args=()
    # These carry tens to hundreds of thousands of addresses to correct. As a plain
    # table they are 36 MB of the first four. Packed (RELR) that is under 1 MB, but
    # up to 13 MB of pages were still read, unpacked, changed and copied at every
    # game start. Linked for an address of their own, where nothing else lies, the C
    # library leaves them alone (0001-no-packed-relocations-at-offset-zero.patch). Only
    # one core is ever loaded, so one address does for all. If it is taken, they
    # load elsewhere as before.
    fixed=
    case "$core" in
        fbneo|mame2003_plus|genesis_plus_gx|stella|flycast2021|mgba|beetle_wswan|puae2021)
            fixed="-Wl,-z,pack-relative-relocs -Wl,-Ttext-segment=0x1000000000"
            export LDFLAGS=$fixed ;;
    esac
    case "$core" in
        a5200|cap32|dosbox_pure|freeintv|neocd|pokemini|prosystem) ;;
        atari800|freechaf|nxengine|o2em|prboom|px68k|tyrquake) ;;
        81|hatari|jaxe|uzem) args=(-f Makefile.libretro) ;;
        opera|quasi88) args=(platform=unix) ;;
        x1) args=(-C libretro -f Makefile.libretro platform=unix) ;;
        # Upstream asks Git for the version.
        np2kai) args=(-C sdl -f Makefile.libretro platform=unix "NP2KAI_VERSION=rev" "NP2KAI_HASH=${sha:0:7}") ;;
        vice_xvic|vice_xplus4|vice_x128|vice_xpet) args=(EMUTYPE="${core#vice_}") ;;
        nano_j2me)
            # No network: it would need libcurl, which a card without Wi-Fi may lack.
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DCMAKE_BUILD_TYPE=Release -DNJ_BUILD_POSIX_NETWORK=OFF -DNJ_BUILD_TESTS=OFF -DNJ_BUILD_CLI=OFF -DNJ_BUILD_SDL2=OFF -DNJ_BUILD_EMBEDDED_PORTS=OFF "${o3[@]}"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build nano_j2me_libretro) ;;
        applewin)
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DCMAKE_BUILD_TYPE=Release -DBUILD_LIBRETRO=ON "${o3[@]}"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build applewin_libretro) ;;
        hypseushw)
            rm -rf core/sound core/screenshots core/midi core/roms
            # It takes fopen over, which Buildroot's _FILE_OFFSET_BITS=64 prevents.
            # AArch64 file offsets are 64 bits without it.
            cmake -S libretro -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DCMAKE_BUILD_TYPE=Release "${o3[@]}" \
                "-DCMAKE_C_FLAGS=$CFLAGS -D_FORTIFY_SOURCE=1" "-DCMAKE_CXX_FLAGS=$CXXFLAGS -D_FORTIFY_SOURCE=1"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build hypseushw_libretro) ;;
        ecwolf) args=(-C src/libretro platform=unix) ;;
        cannonball) args=(platform=unix) ;;
        # Its libraries and the engine come as one archive beside the release, not in the repository.
        onscripter)
            tar -C deps -xf /inputs/onscripter-deps.tar.xz
            chmod -R u+w deps
            cp -r deps.overlay/. deps/
            # The game's end, and leaving, ended the whole emulator with exit().
            recipe_patch /recipe/onscripter-exit.patch -p1 --fuzz=0
            sed -i 's#vf, char \*initial#vf, const char *initial#' deps/sdl-mixer/dynamic_ogg.h
            sed -i 's#^\treturn;#\treturn 0;#' deps/sdl-mixer/music_mad.c
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
                "-DCMAKE_C_FLAGS=$CFLAGS -std=gnu17 -w" "-DCMAKE_CXX_FLAGS=$CXXFLAGS -std=gnu++14 -w -fpermissive" \
                "${o3[@]}"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build) ;;
        sameduck) args=(-C libretro) ;;
        # The Makefile wants the archive mode inside AR, and a later assignment wins.
        scummvm) args=(-C backends/platform/libretro platform=unix FORCE_OPENGLES2=1 "AR=$AR cru") ;;
        fmsx) args=(-f /recipe/msx.mk) ;;
        puae2021) args=("LDFLAGS=-Wl,--no-undefined $fixed -lm -lpthread") ;;
        beetle_pce_fast)
            output=${core/beetle/mednafen}_libretro
            metadata=$output
            # Pin the version even when the archive sits inside another Git checkout.
            args=("GIT_VERSION=\" ${sha:0:7}\"") ;;
        beetle_*) output=${core/beetle/mednafen}_libretro; metadata=$output ;;
        fuse|genesis_plus_gx|gw) args=(-f Makefile.libretro) ;;
        gambatte) args=(-f Makefile.libretro platform=unix "GIT_VERSION=\" ${sha:0:10}\"") ;;
        fake08) args=(-C platform/libretro) ;;
        gearcoleco|gearsystem) args=(-C platforms/libretro) ;;
        handy) args=(platform=emuelec) ;;
        mgba)
            # Upstream builds the core with CMake only. Keep the flags of the
            # old goadvance make route, retargeted to the A53: fast math,
            # vectorizing and LTO. The target appends its own -O3.
            fast="-Ofast -march=armv8-a+crc+fp+simd -mcpu=cortex-a53 -flto -frename-registers -ftree-vectorize -fomit-frame-pointer -fno-ident"
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DLIBMGBA_ONLY=ON -DBUILD_LIBRETRO=ON -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
                "-DCMAKE_C_FLAGS=$fast -ffast-math" "-DCMAKE_SHARED_LINKER_FLAGS=$fast -ffast-math $fixed"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build mgba_libretro) ;;
        arq_gba)
            # The second GBA emulator (other_cores in run-content.sh). -Ofast and -mcpu as mGBA has
            # them; -mcpu also turns on the CRC32 instructions arqgba-crc.patch uses.
            fast="-Ofast -mcpu=cortex-a53 -flto=4 -frename-registers -fomit-frame-pointer -fno-ident"
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DCMAKE_BUILD_TYPE=Release "-DCMAKE_C_FLAGS=$fast" "-DCMAKE_SHARED_LINKER_FLAGS=$fast" \
                "-DCMAKE_AR=/work/root/host/bin/${prefix}gcc-ar" \
                "-DCMAKE_RANLIB=/work/root/host/bin/${prefix}gcc-ranlib"  # plain ar can't index -flto objects
            python3 -B /recipe/opt-check.py build 3
            args=(-C build arq_gba_libretro) ;;
        nestopia|snes9x) args=(-C libretro) ;;
        pcsx_rearmed) args=(-f Makefile.libretro platform=H700 GIT_VERSION="$sha") ;;
        picodrive)
            # Its own Ogg reader, whatever the SDK has.
            args=(-f Makefile.libretro PLATFORM_TREMOR=1)
            export CFLAGS="$CFLAGS -Wno-error=incompatible-pointer-types" ;;
        potator) args=(-C platform/libretro platform=unix "GIT_VERSION=\" ${sha:0:7}\"") ;;
        stella) args=(-C src/os/libretro platform=aarch64) ;;
        vice_x64) args=(EMUTYPE=x64) ;;
        mame2003_plus) args=(ARCH= NATIVE_CC=/usr/bin/gcc LD="$CC") ;;
        fbneo)
            args=(-C src/burner/libretro USE_CYCLONE=0 profile=performance NEON_FLAGS=)
            cores_build_source_edits "$core" ;;
        flycast2021)
            output=flycast_libretro
            metadata=$output
            cores_build_source_edits "$core"
            args=(platform=H700 "LDFLAGS_END=-Wl,--no-undefined $fixed" ARCH=aarch64 HAVE_OPENMP=0 HAVE_LTCG=0 FORCE_GLES=1 GIT_VERSION="${sha:0:7}") ;;
        mupen64plus_next)
            output=parallel_n64_libretro
            metadata=$output
            args=(platform=unix ARCH=aarch64 FORCE_GLES=1 GLES3=1 HAVE_PARALLEL=0 HAVE_PARALLEL_RSP=0 HAVE_THR_AL=0
                  "GIT_VERSION=\" ${sha:0:7}\"") ;;
        vecx) args=(-f Makefile.libretro HAS_GPU=1 HAS_GLES=1) ;;
        yabasanshiro)
            export CFLAGS="$CFLAGS -Wno-implicit-function-declaration"
            args=(-C yabause/src/libretro FORCE_GLES=1 platform=rockpro64 HAVE_NEON=0) ;;
        easyrpg)
            easyrpg_libraries
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DCMAKE_PROJECT_INCLUDE="$PWD/deps/find.cmake" -DCMAKE_PREFIX_PATH="$PWD/deps/install" \
                -DCMAKE_BUILD_TYPE=Release -DPLAYER_TARGET_PLATFORM=libretro -DBUILD_SHARED_LIBS=ON \
                -DPLAYER_AUDIO_RESAMPLER=samplerate \
                -DPLAYER_WITH_{HARFBUZZ,LHASA,NLOHMANN_JSON,OPUS,WILDMIDI,FLUIDSYNTH,FLUIDLITE,XMP}=OFF "${o3[@]}"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build) ;;
        arduous)
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 "${o3[@]}"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build) ;;
        vircon32)
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DPLATFORM=EMUELEC -DENABLE_OPENGLES2=1 -DOPENGL_LIBRARIES=GLESv2 \
                -DOPENGL_INCLUDE_DIR="$BUILD_SYSROOT/usr/include" -DCMAKE_BUILD_TYPE=Release "${o3[@]}"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build) ;;
        wasm4)
            # The runtime calls libm and upstream does not link it.
            cmake -S runtimes/native -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DLIBRETRO=ON -DCMAKE_C_STANDARD_LIBRARIES=-lm -DCMAKE_BUILD_TYPE=Release "${o3[@]}"
            python3 -B /recipe/opt-check.py build 3
            args=(-C build) ;;
        tic80)
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DBUILD_DEMO_CARTS=OFF -DBUILD_EDITORS=OFF -DBUILD_LIBRETRO=ON -DBUILD_PLAYER=OFF \
                -DBUILD_PRO=OFF -DBUILD_SDL=OFF -DBUILD_SDLGPU=OFF -DBUILD_SOKOL=OFF \
                -DBUILD_STATIC=ON -DBUILD_TOOLS=OFF -DBUILD_TOUCH_INPUT=ON -DBUILD_WITH_ALL=OFF \
                -DBUILD_WITH_{FENNEL,LUA,WREN,ZLIB}=ON \
                -DBUILD_WITH_{JANET,MRUBY,POCKETPY,QUICKJS,SCHEME,SQUIRREL,WASM}=OFF \
                -DCMAKE_BUILD_TYPE=Release
            python3 -B /recipe/opt-check.py build 2
            args=(-C build) ;;
        *) exit 2 ;;
    esac
    build() {
        make -j4 CC="$CC${1:+ $1}" CXX="$CXX${1:+ $1}" AR="$AR" RANLIB="$RANLIB" "${args[@]}"
        so=$(find . -name "$output.so" -type f)
        test -f "$so"
    }
    # These five are built twice. The first build counts what runs while it plays the
    # frame tools' cartridges, the second is laid out for that (docs/CORTEX_A53.md).
    case "$core" in
        beetle_pce_fast) train Frame.pce ;;
        gambatte) train Frame.gb ;;
        genesis_plus_gx) train Frame.md Frame.sms ;;
        nestopia) train Frame.nes ;;
        snes9x) train Frame.sfc ;;
        *) build ;;
    esac
    if [[ " $cores_with_discs " = *" $core "* ]]; then cores_check_disc /recipe "$work/check-disc" "${loader[@]}"; fi
    # The stick as a game's tilt sensor and gyro (docs/TILT.md).
    if [[ $core = mgba || $core = arq_gba ]]; then
        mkdir "$work/tilt-$core"
        timeout 120 "${loader[@]}" "$work/tilt" "$so" "$work/tilt-$core"
    fi
    case "$core" in
        beetle_ngp|mgba) check_flash "$core" ;;
        puae2021)
            mapfile -t objects < <(find build -name '*.o' -type f | sort)
            "$CC" -O2 -I"$work" -I/tools/a53 -Wl,--wrap=m68k_go /recipe/check-puae.c \
                "${objects[@]}" -lm -lpthread -o "$work/check-puae"
            mkdir "$work/amiga"
            (cd "$work/amiga"
             truncate -s 901120 Test.adf
             timeout -k 1 60 "${loader[@]}" "$work/check-puae" "$PWD/Test.adf") ;;
        yabasanshiro)
            # The core's own objects under both sound threads, without libretro.c.
            mapfile -t objects < <(find yabause/src -name '*.o' ! -name libretro.c.o -type f | sort)
            "$CC" -O2 -std=gnu11 -w -DAARCH64 -DDYNAREC_DEVMIYAX=1 -DIMPROVED_SAVESTATES -DARCH_IS_LINUX=1 \
                -DHAVE_MUSASHI=1 -DHAVE_SYS_PARAM_H -DHAVE_STDINT_H=1 -DHAVE_C99_VARIADIC_MACROS=1 -DNO_CLI \
                -D__LIBRETRO__ -D_OGLES3_ -DHAVE_OPENGLES -DHAVE_OPENGLES3 -DHAVE_GLSYM_PRIVATE \
                -Iyabause/src/libretro -Iyabause/src -Iyabause/src/libretro/libretro-common/include \
                -c /recipe/check-saturn.c -o "$work/check-saturn.o"
            "$CXX" "$work/check-saturn.o" "${objects[@]}" \
                -Wl,--wrap=setM68kCounter,--wrap=setM68kDoneCounter,--wrap=ScspClock,--wrap=YabThreadStart \
                -lGLESv2 -lm -lpthread -o "$work/check-saturn"
            python3 -B /recipe/check-saturn.py run "$work/check-saturn" "${loader[@]}" ;;
        mupen64plus_next)
            # Runs the core without a frontend, for image.sh. It stays beside the pack's usr, so in no SYSTEM.
            if (( n64_ready )); then
                mkdir -p "$work/pack"
                "$CC" -O2 -w -DLRHOST_GL -Ilibretro-common/include tools/lrhost.c libretro-common/features/features_cpu.c \
                    libretro-common/compat/compat_strl.c -lEGL -ldl -lpthread -lm -o "$work/pack/n64-host"
            fi ;;
    esac
    info="$work/info/$metadata.info"
    if [[ $core = fake08 ]]; then info=platform/libretro/fake08_libretro.info; fi
    if [[ $core = arq_gba ]]; then info=libretro/arq_gba_libretro.info; fi
    # Newer than the pinned info files, which ship their own.
    if [[ $core = nano_j2me ]]; then info=src/port/libretro/nano_j2me_libretro.info; fi
    if [[ $core = hypseushw ]]; then info=libretro/hypseushw_libretro.info; fi
    dest="$work/pack/usr/lib/libretro"
    mkdir -p "$dest"
    "$STRIP" -o "$dest/${core}_libretro.so" "$so"
    chmod 0755 "$dest/${core}_libretro.so"
    install -m 644 "$info" "$dest/${core}_libretro.info"
    # Themes, fonts and engine files. Upstream's own list, copied instead of zipped.
    if [[ $core = scummvm ]]; then
        mkdir -p "$work/shim" "$work/pack/usr/share/scummvm-core"
        printf '#!/bin/sh\ncp -a "$3"/. "$BIRD_DATA"\n' >"$work/shim/zip"
        chmod 755 "$work/shim/zip"
        PATH="$work/shim:$PATH" BIRD_DATA="$work/pack/usr/share/scummvm-core" \
            bash backends/platform/libretro/scripts/bundle_datafiles.sh "$PWD/backends/platform/libretro" "$PWD" bundle
        test -s "$work/pack/usr/share/scummvm-core/theme/scummmodern.zip"
        test -s "$work/pack/usr/share/scummvm-core/extra/fonts.dat"
        # Two large files few games need, each a part a card can leave out
        # (alpha-parts.py). ScummVM finds them through a link, and says it
        # lacks them where the part is absent.
        for one in cjk:fonts-cjk.dat ultima:ultima.dat; do
            mkdir -p "$work/pack/usr/share/scummvm-${one%%:*}"
            test -s "$work/pack/usr/share/scummvm-core/extra/${one#*:}"
            mv "$work/pack/usr/share/scummvm-core/extra/${one#*:}" "$work/pack/usr/share/scummvm-${one%%:*}/"
            ln -s "/usr/share/scummvm-${one%%:*}/${one#*:}" "$work/pack/usr/share/scummvm-core/extra/${one#*:}"
        done
    fi
    cd "$dest"
    "${prefix}readelf" -h "$core"_libretro.so | grep -q 'Machine:.*AArch64'
    # A linker without RELR support ignores the option in silence, and so does a
    # Makefile that sets its own flags.
    if [[ -n $fixed ]]; then
        "${prefix}readelf" -SW "$core"_libretro.so | grep -qF ' .relr.dyn '
        "${prefix}readelf" -lW "$core"_libretro.so | grep -qE ' LOAD +0x0+ 0x0*1000000000 '
    fi
    "${prefix}nm" -D --defined-only "$core"_libretro.so >"$work/exports"
    for symbol in api_version init deinit get_system_info load_game run serialize unserialize; do
        grep -q " retro_$symbol$" "$work/exports"
    done
    check_load "$dest/${core}_libretro.so"
    if [[ $core = potator ]]; then
        "$CC" -O2 -I"$work" /recipe/check-potator.c -ldl -o "$work/check-potator"
        timeout 120 "${loader[@]}" "$work/check-potator" "$dest/potator_libretro.so"
    fi
    if [[ $core = pcsx_rearmed ]]; then
        "$CC" -O2 -I"$work" /recipe/ps-bench.c -ldl -o "$work/ps-bench"
        python3 -B /recipe/check-pcsx.py "$dest/pcsx_rearmed_libretro.so" "${loader[@]}" "$work/ps-bench"
        python3 -B /recipe/check-pcsx-code.py "$dest/pcsx_rearmed_libretro.so" "${loader[@]}" "$work/ps-bench"
    fi
    if [[ $core = nestopia || $core = fmsx || $core = snes9x ]]; then
        python3 -B "/recipe/check-$core.py" "$dest/${core}_libretro.so" "${loader[@]}" "$work/observe"
    fi
    if [[ $core = stella || $core = fuse || $core = gearsystem || $core = genesis_plus_gx || $core = beetle_pce_fast || $core = gambatte ]]; then
        python3 -B /recipe/check-continuity.py "$core" "$dest/${core}_libretro.so" "${loader[@]}" "$work/observe"
    fi
    # A core that may run ahead must play on from a state as if nothing had happened.
    if grep -q "\"$core\"" /recipe/bird-exact.patch; then
        "$CC" -O2 -rdynamic -I"$work" -I/tools/a53 /recipe/check-runahead.c -ldl -o "$work/check-runahead"
        python3 -B /recipe/check-runahead.py --frames 1000 "$dest/${core}_libretro.so" -- "${loader[@]}" "$work/check-runahead"
    fi
    # It may not run ahead, but a loaded state has to go on exactly.
    if [[ $core = mgba ]] && (( mgba_rest )); then
        "$CC" -O2 -rdynamic -I"$work" -I/tools/a53 /recipe/check-runahead.c -ldl -o "$work/check-runahead"
        python3 -B /recipe/check-runahead.py --mended --frames 1000 "$dest/mgba_libretro.so" -- "${loader[@]}" "$work/check-runahead"
    fi
    sha256sum "$core"_libretro.*
    cd "$work"
    # release.sh's key for what was just built. It goes wherever the folder goes.
    awk -v name="$core" '$1 == name {print $2}' <<<"${BIRD_CORE_KEYS:-}" >pack/core-key
    [[ -s pack/core-key ]] || rm pack/core-key
    mv -T pack "$target"
    rm -rf "$work/src-$core"
)
# The source-preparation audit, and the loop below, can source these exact
# functions without entering the production build or touching its paths.
if [[ ${BASH_SOURCE[0]} != "$0" ]]; then return 0; fi
if [[ $# = 0 ]]; then
    set -- $(awk '$4 == "." {print $2}' /recipe/cores.lock)
fi
for name in "$@"; do
    [[ $name =~ ^[a-z0-9_]+$ ]] || exit 2
done
# Each emulator is built by this script as it alone sees it (core-recipe.py), and by
# nothing else of it: that text is what release.sh keys a kept build on.
setup
slices=$work/slices
mkdir "$slices"
for name in "$@"; do
    python3 -B /recipe/core-recipe.py /recipe/cores.sh "$name" >"$slices/$name.sh"
    start=$SECONDS
    (
        unset -f $(compgen -A function)
        . "$slices/$name.sh"
        one "$name"
    )
    echo "emulator $name: $((SECONDS - start)) s"
done
