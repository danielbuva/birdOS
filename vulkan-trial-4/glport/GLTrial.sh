#!/bin/bash
# A trial, not a real port: the same small OpenGL program with and without PortMaster's
# get_controls. Ends by itself after about 25 seconds. Nothing here is for keeping.
D=${GLTRIAL:-/run/vulkan-trial-4/glport}
{
    echo "== add-on: ${VK_DRIVER_FILES:-none}, LD_LIBRARY_PATH ${LD_LIBRARY_PATH:-none}"
    "$D/gl" 10
    echo "exit $?"
    for controlfolder in /opt/system/Tools/PortMaster /opt/tools/PortMaster "$XDG_DATA_HOME/PortMaster" /storage/roms/ports/PortMaster /roms/ports/PortMaster /storage/.config/PortMaster; do
        [ -f "$controlfolder/control.txt" ] && break
    done
    source "$controlfolder/control.txt"
    get_controls
    echo "== after get_controls from $controlfolder: LD_LIBRARY_PATH ${LD_LIBRARY_PATH:-none}"
    "$D/gl" 10
    echo "exit $?"
} >>"$D/output.txt" 2>&1
