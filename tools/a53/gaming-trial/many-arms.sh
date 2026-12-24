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
[ ! -e fix/n64.so ] || { mkdir -p "${O%/*}"; [ -e "$O" ] || : > "$O"; for g in gliden64 glide64 rice; do mkdir -p arms/$g; printf 'parallel-n64-%s\n' "gfxplugin = \"$g\"" 'pak1 = "memory"' 'screensize = "640x480"' > arms/$g/opt
    { echo "N64 fix/n64.so /usr/lib/libretro/${N64:-mupen64plus_next}_libretro.so"; echo "N64 arms/$g/opt ${O// /%20}"; } > arms/$g/binds; done; }
[ -z "$LOG" ] || sed -i 's/^libretro_log_level = .*/libretro_log_level = "0"/; s/^frontend_log_level = .*/frontend_log_level = "0"/' /storage/.config/retroarch/retroarch.cfg
[ ! -e fix/flycast.so ] || echo "DREAMCAST fix/flycast.so /usr/lib/libretro/flycast2021_libretro.so" >> arms/old/binds   # main: a unit's build may be older than the fixes there
[ ! -e fix/flycast-${FAST:-order}.so ] || echo "DREAMCAST fix/flycast-${FAST:-order}.so /usr/lib/libretro/flycast2021_libretro.so" >> arms/new/binds
[ -e fix/flycast-${FAST:-order}.so ] || [ -e fix/n64.so ] || echo 'arms/new: PSP only'
grep . arms/*/binds; cat arms/new/ppsspp
