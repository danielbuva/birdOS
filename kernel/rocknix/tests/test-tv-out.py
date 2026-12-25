#!/usr/bin/env python3
"""TV output (docs/HDMI.md) is off, no build has a trace of it, and with it on the panel's own
code only learns where the blanks come from."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
RECIPE = (ROOT / "tools/system/kernel.sh").read_text()
PATCH = (ROOT / "tools/system/h700-tv.patch").read_text()
AUDIO = (ROOT / "tools/system/bird-audio.h").read_text()
STANDBY = (ROOT / "tools/system/bird-standby.c").read_text()

for switch in ("hdmi_modules", "tv_out"):
    assert re.findall(rf"^{switch}=(.*)$", RECIPE, re.M) == ["0"], switch
assert '[ "$tv_out" = 0 ] || [ "$hdmi_modules" = 1 ]\n' in RECIPE
assert '[ "$tv_out" = 0 ] || recipe_patch "$recipe/h700-tv.patch" -p1 --fuzz=0\n' in RECIPE
assert RECIPE.count("h700-tv") == 1
# It touches files that other display patches change, so it comes after all of them.
assert RECIPE.index("h700-tv.patch") > max(RECIPE.rindex(f"$recipe/{name}.patch") for name in
                                           ("h700-panel-light", "h700-reclock", "h700-retime"))

files = {}
for part in re.split(r"^(?=--- (?:a/|/dev/null))", PATCH, flags=re.M)[1:]:
    name = re.search(r"^\+\+\+ b/(\S+)$", part, re.M)[1]
    files[name] = part
new = {name for name, part in files.items() if part.startswith("--- /dev/null")}
drm, sound = "drivers/gpu/drm/sun4i/", "sound/soc/sunxi/"
assert new == {drm + "bird_tv.c", drm + "bird_tv_picture.dtso", drm + "bird_tv_sound.dtso", sound + "sun50i-h616-ahub.c"}
assert set(files) - new == {drm + name for name in ("Kconfig", "Makefile", "sun4i_crtc.c", "sun4i_crtc.h", "sun4i_tcon.c", "sun4i_tcon.h")} | \
    {sound + "Kconfig", sound + "Makefile"}
# Nothing before the menu waits for it, and it can't be built in.
assert re.search(r"^\+config DRM_SUN4I_BIRD_TV\n\+\ttristate", files[drm + "Kconfig"], re.M)
assert re.search(r"^\+\tdepends on OF_OVERLAY .*&& m$", files[drm + "Kconfig"], re.M)

# The module, the sound session and standby agree on the two files.
source = files[drm + "bird_tv.c"]
for name in ("picture", "sound"):
    assert f"module_param_cb({name}, " in source
assert '"/sys/module/bird_tv/parameters/sound"' in AUDIO
assert '"/sys/module/bird_tv/parameters/picture"' in STANDBY
assert "bird-tv-y" in files[drm + "Makefile"]
print("TV output is off, and its patch stays inside the display and sound drivers")
