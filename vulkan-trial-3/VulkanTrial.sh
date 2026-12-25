#!/bin/bash
# A trial, not a real port: opens the Vulkan add-on's page from /run and leaves
# by itself, because nobody can press B. Delete this file afterwards.
D=/run/vulkan-trial-3
export LD_LIBRARY_PATH=$D/lib VK_DRIVER_FILES=$D/lib/driver.json PANVK_CACHE_DIR=$D/shaders BIRD_APP=$D
cd $D || exit 1
{
	echo "display ${WAYLAND_DISPLAY:-none}, SDL ${SDL_VIDEODRIVER:-any}"
	timeout -k 3 9 bin/vulkan
	echo "first run: exit $?"
	timeout -k 3 9 bin/vulkan
	echo "second run, shaders kept: exit $?"
	timeout -k 3 20 bin/check 6
	echo "checks: exit $?, kept $(du -sk shaders | cut -f 1) kB"
} >output.txt 2>&1
exit 0
