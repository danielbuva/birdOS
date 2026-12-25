#!/bin/bash
# On the unit, with shadow.sh on. many-arms.sh   Makes the folders arms/old, arms/new and, for the PSP only, arms/new1 (every second picture instead of automatic) that many.py lays over the installed build.
# PSP: both show PPSSPP's own speed. The settings are written when the program starts, because start_ppsspp.sh rewrites AutoFrameSkip in the same file just before.
# RASTER is DepthRasterMode for new. For the Dreamcast old is main's core (fix/flycast.so) and new is fix/flycast-$FAST.so, order unless said otherwise. fix/n64.so and fix/psp/ppsspp-202 with fix/psp/assets are used when they are there.
cd /run/bird-lab || exit; S=/storage/.config/ppsspp/PSP/SYSTEM; grep -q "bird-shadow.* /storage/.config/ppsspp " /proc/self/mountinfo || { echo "the card is not covered"; exit 1; }
rm -rf arms; mkdir -p arms/old arms/new arms/new1; : > psp-orig
wrap() { # ARM PROGRAM SECTION/KEY=VALUE...
    a=$1 x=$2; shift 2; { echo '#!/bin/sh'; echo "f=$S/ppsspp.ini"
        for k in "$@"; do s=${k%%/*} v=${k#*/}; echo "if grep -q '^${v%%=*} = ' \$f; then sed -i 's/^${v%%=*} = .*/${v%%=*} = ${v#*=}/' \$f; else sed -i 's/^\\[$s\\].*/[$s]\\n${v%%=*} = ${v#*=}/' \$f; fi"; done
        echo "[ ! -s $PWD/scene ] || set -- \"\$@\" --state=\"\$(cat $PWD/scene)\""   # many.py with SCENES
        echo "exec $x \"\$@\""; } > arms/$a/ppsspp; chmod 755 arms/$a/ppsspp; cp -a $S arms/$a/SYSTEM
    printf 'PSP /usr/bin/ppsspp %s\nPSP arms/%s/SYSTEM %s\nPSP arms/%s/ppsspp /usr/bin/ppsspp\n' "$PWD/psp-orig" $a $S $a > arms/$a/binds; }
wrap old $PWD/psp-orig Graphics/iShowStatusFlags=6
new() { wrap $1 $PWD/fix/psp/ppsspp-202 Graphics/iShowStatusFlags=6 Graphics/FrameSkip=$2 Graphics/AutoFrameSkip=$3 Sound/AudioSyncMode=0 Graphics/DepthRasterMode=${RASTER:-0}; echo "PSP fix/psp/assets /storage/.config/ppsspp/assets" >> arms/$1/binds; }
new new 3 True; new new1 1 False
[ ! -e fix/n64.so ] || echo "N64 fix/n64.so /usr/lib/libretro/${N64:-mupen64plus_next}_libretro.so" >> arms/new/binds
O='/storage/.config/retroarch/config/ParaLLEl N64/ParaLLEl N64.opt'   # the new core's other renderers, each an arm of its own: gliden64, glide64, rice
# Emptied each time: a file an older core left wins over the new one's defaults (December 25: four times the points to draw, and nobody saw why).
[ ! -e fix/n64.so ] || grep -q "bird-shadow.* /storage/.config/retroarch " /proc/self/mountinfo || { echo "the settings are not covered"; exit 1; }
[ ! -e fix/n64.so ] || { mkdir -p "${O%/*}"; : > "$O"; for g in gliden64 glide64 gln64 rice; do mkdir -p arms/$g; printf 'parallel-n64-%s\n' "gfxplugin = \"$g\"" 'pak1 = "memory"' 'screensize = "640x480"' > arms/$g/opt
    { echo "N64 fix/n64.so /usr/lib/libretro/${N64:-mupen64plus_next}_libretro.so"; echo "N64 arms/$g/opt ${O// /%20}"; } > arms/$g/binds; done; }
# GLideN64 of the new core with the settings the present core has on a card: native draws at the console's own size, like19 also takes the others, nocopy is like19 without copying pictures back.
[ ! -e fix/n64.so ] || for g in native like19 nocopy; do mkdir -p arms/$g; { cat arms/gliden64/opt; echo 'parallel-n64-gliden64-EnableNativeResFactor = "1"'
    c=Async; [ $g != nocopy ] || c=Off
    [ $g = native ] || printf 'parallel-n64-gliden64-%s\n' 'EnableFragmentDepthWrite = "False"' "EnableCopyColorToRDRAM = \"$c\"" 'EnableCopyDepthToRDRAM = "Software"' 'EnableCopyAuxToRDRAM = "True"' \
        'EnableHWLighting = "True"' 'EnableLegacyBlending = "False"' 'EnableLODEmulation = "True"' 'EnableInaccurateTextureCoordinates = "False"' 'CorrectTexrectCoords = "Auto"' 'GLideN64IniBehaviour = "late"' \
        'BackgroundMode = "Stripped"' 'EnableNativeResTexrects = "Optimized"'; } > arms/$g/opt
    sed "s,arms/gliden64/,arms/$g/," arms/gliden64/binds > arms/$g/binds; done
# native with one of 19's settings, or with the options winning over the core's own table of games
one() { [ ! -e fix/n64.so ] || { mkdir -p arms/$1; { cat arms/native/opt; [ $# = 1 ] || printf 'parallel-n64-gliden64-%s\n' "${@:2}"; } > arms/$1/opt; sed "s,arms/native/,arms/$1/," arms/native/binds > arms/$1/binds; }; }
for t in tdepth:EnableCopyDepthToRDRAM:Off tfb:EnableFBEmulation:False tcmp:EnableN64DepthCompare:True; do g=${t%%:*} v=${t#*:}   # GLideN64 as it is, and one setting
    [ ! -e fix/n64.so ] || { mkdir -p arms/$g; { cat arms/gliden64/opt; echo "parallel-n64-gliden64-${v%:*} = \"${v#*:}\""; } > arms/$g/opt; sed "s,arms/gliden64/,arms/$g/," arms/gliden64/binds > arms/$g/binds; }; done
[ ! -e fix/n64.so ] || { mkdir -p arms/fdon; echo 'parallel-n64-gliden64-EnableFragmentDepthWrite = "True"' > arms/fdon/opt; sed 's,arms/native/,arms/fdon/,' arms/native/binds > arms/fdon/binds; }   # nothing but this one, against the core's own settings
[ ! -e fix/n64.so ] || { mkdir -p arms/copyoff; echo 'parallel-n64-gliden64-EnableCopyColorToRDRAM = "Off"' > arms/copyoff/opt; sed 's,arms/native/,arms/copyoff/,' arms/native/binds > arms/copyoff/binds; }   # the same, only without the copy of a finished picture into the console's memory
one nodcopy 'EnableCopyDepthToRDRAM = "Off"'; one hwlight 'EnableHWLighting = "True"'; one noblend 'EnableLegacyBlending = "False"'; one early 'GLideN64IniBehaviour = "early"' 'EnableN64DepthCompare = "False"'; one depth 'EnableFragmentDepthWrite = "False"'; one bg 'BackgroundMode = "Stripped"'; one texrect 'EnableNativeResTexrects = "Optimized"'
one bars 'RemoveFBBlackBars = "disabled"'; one nocolor 'EnableCopyColorToRDRAM = "Off"'; one nocopies 'EnableCopyColorToRDRAM = "Off"' 'EnableCopyDepthToRDRAM = "Off"'; one ccolor 'EnableCopyColorToRDRAM = "Async"'; one cdepth 'EnableCopyDepthToRDRAM = "Software"'; one caux 'EnableCopyAuxToRDRAM = "True"'
# own is glN64 for a game that the core's own list sends elsewhere (the list wins over the option gln64): a copy with another number in its header, fix/own.zip, laid over the game fix/own.name.
[ ! -e fix/n64.so ] || [ ! -e fix/own.zip ] || { H="/storage/roms/N64/$(cat fix/own.name)"; mkdir -p arms/own; { head -1 arms/gliden64/binds; echo "N64 fix/own.zip ${H// /%20}"; } > arms/own/binds; }
[ -z "$LOG" ] || sed -i 's/^libretro_log_level = .*/libretro_log_level = "0"/; s/^frontend_log_level = .*/frontend_log_level = "0"/' /storage/.config/retroarch/retroarch.cfg
[ ! -e fix/flycast.so ] || echo "DREAMCAST fix/flycast.so /usr/lib/libretro/flycast2021_libretro.so" >> arms/old/binds   # main: a unit's build may be older than the fixes there
[ ! -e fix/flycast-${FAST:-order}.so ] || echo "DREAMCAST fix/flycast-${FAST:-order}.so /usr/lib/libretro/flycast2021_libretro.so" >> arms/new/binds
# The optimizer's Dreamcast core with every picture waited for: arm new; newoff is the same core with the settings as they are.
F=/storage/.config/retroarch/config/Flycast/Flycast.opt; [ ! -e fix/flycast-opt.so ] || { mkdir -p arms/newoff; sed -i /^DREAMCAST/d arms/new/binds; echo "DREAMCAST fix/flycast-opt.so /usr/lib/libretro/flycast2021_libretro.so" | tee -a arms/new/binds > arms/newoff/binds
    sed 's/^flycast2021_synchronous_rendering = .*/flycast2021_synchronous_rendering = "enabled"/' "$F" > arms/new/opt; grep -q '^flycast2021_synchronous_rendering = "enabled"' arms/new/opt || exit 1; cp "$F" arms/newoff/opt; for g in new newoff; do echo "DREAMCAST arms/$g/opt $F" >> arms/$g/binds; done; }
[ -e fix/flycast-${FAST:-order}.so ] || [ -e fix/n64.so ] || echo 'arms/new: PSP only'
grep . arms/*/binds; cat arms/new/ppsspp
