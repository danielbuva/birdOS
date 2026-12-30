#!/usr/bin/env python3
"""P1: every declared local session key and generated game-menu path is documented."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
doc = (ROOT / "docs/GAME_SETTINGS_OWNERS.md").read_text()
reader = (ROOT / "tools/system/bird-session.h").read_text()
body, = re.findall(r"static const char \*const bird_keys\[\] = \{(.*?)\};", reader, re.S)
keys = re.findall(r'"([^"]+)"', body)
listed = re.findall(r"^\| `([^`]+)` \|", doc.split("## Native RetroArch system.cfg reader")[1], re.M)
assert len(keys) == len(set(keys)) and sorted(keys) == sorted(listed), (keys, listed)

menu = (ROOT / "launcher/menu.generated.h").read_text()
declared = dict(re.findall(r'\[SETTING_(\w+)\] = \{\s*"/storage/bird-data/Bird/state/([^"]+)"', menu))
menu_section = doc.split("## Menu and game/system choices")[1].split("The four game/system")[0]
paths = dict(re.findall(r"^\| `([^`]+)` \| `([^`]+)` \|", menu_section, re.M))
for key in ("power-mode", "resume-game", "read-ahead", "game-start", "ds-3d", "game-language"):
    assert paths[key] == declared[key.upper().replace("-", "_")]
choices = (ROOT / "launcher/bird-choices.h").read_text()
assert "#define CHOICES_ROWS 4U" in choices
assert "#define CHOICES_PATH CHOICES_DIR \"play-choices\"" in choices
print(f"PASS {len(keys)} exact local session keys, {len(paths)} game-menu paths, four shared game/system rows")
