# Third Vulkan trial: a window on the panel

What it finds out: whether a program can draw with Vulkan in a window under bird-kiosk, through our SDL, and at how
many pictures a second. It takes about 35 seconds: a page with a turning cube, twice for 9 seconds, then the checks.

1. Copy this folder to /run/vulkan-trial-3, `chmod +x bin/*`, `mkdir shaders`.
2. Copy VulkanTrial.sh to /storage/roms/ports. It is the only file that touches the card.
3. Start it as the menu starts a port (request `3`, empty line, `Vulkan trial`, `/storage/roms/ports/VulkanTrial.sh`).
4. A screenshot of the panel about 5 seconds in would settle the colours. Then the menu comes back by itself.
5. Wanted back: output.txt, new dmesg lines, the screenshot, bird-kiosk's own log if something fails.
6. Delete /storage/roms/ports/VulkanTrial.sh and /run/vulkan-trial-3.

Risk: unlike the first kit this shares the graphics chip with the compositor, so a fault can leave the panel black
or hang the chip. Use the watchdog (WATCHDOG.md), with a limit of 90 seconds.
