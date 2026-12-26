#!/bin/bash
XDG_DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
if [ -d "/opt/system/Tools/PortMaster/" ]; then controlfolder="/opt/system/Tools/PortMaster"
elif [ -d "/opt/tools/PortMaster/" ]; then controlfolder="/opt/tools/PortMaster"
elif [ -d "$XDG_DATA_HOME/PortMaster/" ]; then controlfolder="$XDG_DATA_HOME/PortMaster"
else controlfolder="/roms/ports/PortMaster"; fi
source $controlfolder/control.txt
[ -f "${controlfolder}/mod_${CFW_NAME}.txt" ] && source "${controlfolder}/mod_${CFW_NAME}.txt"
get_controls
GAMEDIR=/$directory/ports/zzbox
cd "$GAMEDIR"
> "$GAMEDIR/log.txt" && exec > >(tee "$GAMEDIR/log.txt") 2>&1
export ZZBOX=$GAMEDIR XDG_DATA_HOME=$GAMEDIR XDG_CONFIG_HOME=$GAMEDIR LOVE_GRAPHICS_USE_OPENGLES=1 BOX64_LOG=1 BOX64_EMULATED_LIBS=libmpg123.so.0
R=$controlfolder/runtimes/love_11.5
export BOX64_LD_LIBRARY_PATH=$R/libs.x86_64:$GAMEDIR/stubs:/usr/share/box64/lib
box64 $R/love.x86_64 "$GAMEDIR/game"
echo "ended $?"
pm_finish
