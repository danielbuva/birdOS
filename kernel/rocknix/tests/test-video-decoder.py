#!/usr/bin/env python3
"""The video decoder's switch (docs/VIDEO_DECODE.md): four recipes carry it, they agree,
and it is off until a handheld has passed its checks. Every piece sits behind it."""
import re
from pathlib import Path

SYSTEM = Path(__file__).resolve().parents[3] / "tools/system"
texts = {name: (SYSTEM / name).read_text() for name in ("kernel.sh", "compose.sh", "apps.sh", "console.sh")}
values = {name: re.findall(r"^video_decoder=(\d)$", text, re.M) for name, text in texts.items()}
assert set(map(tuple, values.values())) == {("0",)}, f"one switch, off, in each recipe: {values}"

kernel = texts["kernel.sh"]
block = kernel[kernel.index('if [ "$video_decoder" = 1 ]; then'):]
block = block[:block.index("\nfi\n")]
for patch in ("h700-plane", "h700-video", "h700-video-plane"):
    line = f'recipe_patch "$recipe/{patch}.patch" -p1 --fuzz=0'
    assert line in block and kernel.count(line) == 1, patch
assert kernel.index("h700-panel-id.patch") < kernel.index("h700-plane.patch") < kernel.index("h700-tv.patch")
assert '[ "$video_decoder" = 0 ] || overlays="$overlays h700-video"' in kernel
assert "--module VIDEO_SUNXI_CEDRUS" in kernel
assert "$video_decoder = 1 && $1 != *armhf" in texts["compose.sh"]
assert 'if (( video_decoder )); then recipe_patch "$recipe/mpv-plane-color.patch"' in texts["apps.sh"]
# The device exists from the start, so only a blacklist keeps the driver off every boot.
assert """[ "$video_decoder" = 0 ] || echo 'blacklist sunxi-cedrus' >""" in texts["console.sh"]
print("ok - the video decoder is off in all four recipes, and each piece is behind the switch")
