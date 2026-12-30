#!/usr/bin/env python3
"""P1: every declared local session key and generated game-menu path is documented."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

ROOT = Path(__file__).resolve().parents[3]
doc = (ROOT / "docs/GAME_SETTINGS_OWNERS.md").read_text()
# Ask the actual compiled policy for its key table and ordinary mapped values,
# using the existing check-session host definitions rather than parsing C.
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    # Keep the original documentation check on hosts without a native compiler.
    reader = (ROOT / "tools/system/bird-session.h").read_text()
    body, = re.findall(r"static const char \*const bird_keys\[\] = \{(.*?)\};", reader, re.S)
    keys = re.findall(r'"([^"]+)"', body)
    print("Native session lookup unavailable; running structural owner inventory")
else:
    source = (ROOT / "kernel/rocknix/tests/test-source-system.sh").read_text()
    defaults, = re.findall(r"cat >bird_defaults.h <<'EOF'\n(.*?)\nEOF", source, re.S)
    with tempfile.TemporaryDirectory(prefix="bird-settings-owners-") as name:
        temp = Path(name)
        (temp / "bird_defaults.h").write_text(defaults + "\n")
        probe = temp / "owners.c"
        probe.write_text(textwrap.dedent(r"""
    #define main original_check_session_main
    #include "check-session.c"
    #undef main
    int main(void)
    {
        struct bird_session session = {0};
        for (size_t i = 0; i < BIRD_KEY_COUNT; i++)
            snprintf(session.value[i], sizeof(session.value[i]), "example-%zu", i);
        for (size_t i = 0; i < BIRD_KEY_COUNT; i++) {
            assert(!strcmp(bird_value(&session, bird_keys[i]), session.value[i]));
            puts(bird_keys[i]);
        }
        return 0;
    }
    """))
        exe = temp / "owners"
        subprocess.run([CC, "-std=c11", "-D_GNU_SOURCE", "-O1", "-Wall", "-Wextra",
                        "-Werror", "-I", temp, "-I", ROOT / "tools/system",
                        "-I", ROOT / "apps/achievements/emulator", "-o", exe, probe], check=True)
        keys = subprocess.check_output([exe], text=True, timeout=10).splitlines()
        print(f"PASS {len(keys)} actual native key lookups")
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
