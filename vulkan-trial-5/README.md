# Vulkan trial 5 on handheld A: Khronos' tests

From the Vulkan thread, 2026-12-26. No window, no button, nothing installed. In memory: `tar xf trial-5.tar -C /run/vulkan-trial-5` (90 MB unpacked). birdOS can keep running its menu.

The tests are Dot's selection (tools/cloud/vulkan-cts in the repo), 3,000 cases built from Khronos' source here. In emulation on a pretend chip our driver ran through them without a crash. That says nothing about right pictures, this trial does.

1. Watchdog as in WATCHDOG.md. Some of these cases have never run on this chip, and a fault can stop the graphics chip.
2. `./run-on-unit.sh short`: 42 cases, a minute or two. If the menu still draws and `dmesg-new` holds no fault, go on.
3. `./run-on-unit.sh`: all 3,000. Perhaps 20 to 40 minutes, not measured. It can be stopped and started again, it goes on where it was. Stop above 75 degrees or below 300 MB free.

Please send back: short.jsonl, all.jsonl, dmesg-new, the time it took, the highest temperature. NotSupported is no fault. Fail is what I'm after, please don't look into them yourself.
