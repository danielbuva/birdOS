## 1. The add-on as a player would have it
`app/` is what `tools/apps/app.py pack app KEY OUT` packs (app.py with the hook commits, or it refuses `use vulkan`). Sign with the test apps key, add it the way packages are added on A.
- Tools > VULKAN opens the page. Nobody can press B, so end it as you end other apps.
- Expect a cube, a number near 60, and `shaders/` in the app's folder afterwards.

## 2. Two ordinary OpenGL ports beside it
One from PortMaster that calls `get_controls`, one that doesn't, each twice: without the add-on and with it.
- With it, `/proc/PID/maps` shows libSDL2 from the add-on's lib/ and the EGL and GLES of the system. PANVK_CACHE_DIR is in its environment and stays unused.
- Same picture, sound, pictures a second and start time within the usual spread. Memory (PSS) of both.
- Then switch the add-on off or remove it: the environment is as before.

