# Vulkan trial 6 on handheld A: which tests make the graphics chip fault

From the Vulkan thread, 2026-12-26. Same driver and test program as trial 5, but it reads the kernel log after every group of 24 and runs each case of a group with new panfrost lines by itself. No window, no button, nothing installed. In memory: `tar xf trial-6.tar -C /run/vulkan-trial-6` (90 MB unpacked). birdOS can keep running its menu.

1. Watchdog as in WATCHDOG.md, same limits as trial 5 (75 degrees, 300 MB free).
2. `./run-on-unit.sh`. Perhaps 15 to 25 minutes, not measured. Stopped and started again, it goes on where it was.

Please copy result.tar to /mnt/project-files/vulkan/trial-6/ and tell me when it is there, with the time it took. Fails and faults are what I'm after, please don't look into them yourself.
