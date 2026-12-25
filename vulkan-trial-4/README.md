## 1. The add-on as a player would have it
`app/` is what `tools/apps/app.py pack app KEY OUT` packs (app.py with the hook commits, or it refuses `use vulkan`). Sign with the test apps key, add it the way packages are added on A.
- Tools > VULKAN opens the page. Nobody can press B, so end it as you end other apps.
- Expect a cube, a number near 60, and `shaders/` in the app's folder afterwards.

## 2. Two ordinary OpenGL ports beside it
One from PortMaster that calls `get_controls`, one that doesn't, each twice: without the add-on and with it.
- With it, `/proc/PID/maps` shows libSDL2 from the add-on's lib/ and the EGL and GLES of the system. PANVK_CACHE_DIR is in its environment and stays unused.
- Same picture, sound, pictures a second and start time within the usual spread. Memory (PSS) of both.
- Then switch the add-on off or remove it: the environment is as before.

## 3. A real recomp, without a game
`recomp/RecompTrial.sh`, started as a port with the add-on present (it says so in the first line of output.txt; without the hook it takes app/lib itself). It is the official Linux ARM64 release 1.2.2 of Zelda 64: Recompiled (GPL-3.0, github.com/Zelda64Recomp/Zelda64Recomp). No game data is in it. It shows its own start screen, which asks for a game. We don't press anything. Two runs of 60 s, then it ends by itself.
- `recomp/lib` has empty stand-ins for GTK, which the recomp links only for its file window. Source: lib-gtk-source.c.
- Watchdog as in WATCHDOG.md, please: this program has never run on a Mali-G31. Watch heat and free memory; stop under 300 MB free.
- The first run compiles for perhaps 15 s before anything shows. Screenshots at about 10, 25 and 50 s of both runs.
- In emulation the start screen appears on a software Vulkan driver. With our driver it gets as far as the window, because the pretend chip can show nothing.

Please send: output.txt, new kernel lines, the screenshots in words, and anything left behind.
