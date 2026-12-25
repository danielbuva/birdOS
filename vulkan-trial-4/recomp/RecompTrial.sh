#!/bin/bash
# A recomp's own start screen on the Vulkan add-on, without a game. Ends by itself.
cd "$(dirname "$(realpath "$0")")" || exit 1
out=$PWD/output.txt; exec >"$out" 2>&1
echo "from the hook: VK_DRIVER_FILES=${VK_DRIVER_FILES:-none} PANVK_CACHE_DIR=${PANVK_CACHE_DIR:-none}"
if [ -z "$VK_DRIVER_FILES" ]; then
    export VK_DRIVER_FILES=$PWD/../app/lib/driver.json PANVK_CACHE_DIR=$PWD/shaders; mkdir -p shaders
    LD_LIBRARY_PATH=$PWD/../app/lib:$LD_LIBRARY_PATH
fi
export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:$PWD/lib
free -k | sed -n 2p
cd game && chmod +x Zelda64Recompiled || exit 1
for run in first second; do
    echo "== $run start, uptime $(cut -d' ' -f1 /proc/uptime)"
    timeout -k 5 ${SECONDS_EACH:-60} ./Zelda64Recompiled & p=$!
    for i in 1 2 3 4 5 6 7 8 9 10 11; do
        sleep 5; r=$(pgrep -x Zelda64Recompil | tail -1); [ -n "$r" ] || break
        echo "$((i*5)) s: $(grep -E 'VmRSS|VmHWM|Threads' /proc/$r/status | tr -s '\t \n' ' ') cpu $(awk '{print $14+$15}' /proc/$r/stat) ticks, shaders kept $(find "$PANVK_CACHE_DIR" -type f 2>/dev/null | wc -l)"
    done
    wait $p; echo "== exit $?"
done
free -k | sed -n 2p
