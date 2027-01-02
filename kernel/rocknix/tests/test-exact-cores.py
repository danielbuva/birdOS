#!/usr/bin/env python3
"""Run-ahead and preemptive frames only on cores that play exactly from a state.

bird-exact.patch puts the list in RetroArch, past every setting, override and menu.
check-runahead.py owns the result for each core. This keeps the two the same and
runs the patched functions as the build applies them."""
import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"
spec = importlib.util.spec_from_file_location("runahead", SYSTEM/"check-runahead.py")
runahead = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runahead)

patch = (SYSTEM/"bird-exact.patch").read_text()
assert "apps_patch_frontend /recipe /contract" in (SYSTEM/"apps.sh").read_text()
assert 'recipe_git_apply "$recipe/bird-exact.patch"' in (SYSTEM/"apps.sh").read_text()
recipe = (SYSTEM/"cores.sh").read_text()
assert 'if [[ $core = mgba ]] || grep -q "\\"$core\\"" /recipe/bird-exact.patch' in recipe and "/recipe/check-runahead.py" in recipe
hunk = patch[patch.index("+/* birdOS: the cores that"):]
code = "\n".join(line[1:] for line in hunk.splitlines() if line[:1] in "+ ") + "\n"

# birdOS's file names. The probe calls Beetle by its library name.
files = {"mednafen_pce_fast": "beetle_pce_fast"}
built = {line.split()[1] for line in (SYSTEM/"cores.lock").read_text().splitlines()}
exact = {files.get(name, name) for name, (_, _, known) in runahead.CORES.items() if not known}
listed, = re.findall(r"exact\[\] = \{([^}]*)\}", code)
assert set(re.findall(r'"([a-z0-9_]+)"', listed)) == exact, (listed, exact)
assert exact < built

HARNESS = r"""
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
enum { RARCH_PATH_CORE, CORE_INFO_SAVESTATE_DETERMINISTIC };
static const char *core; static bool level;
static const char *path_get(int type) { return type == RARCH_PATH_CORE ? core : NULL; }
static const char *path_basename_nocompression(const char *p)
{ const char *s = strrchr(p, '/'); return s ? s + 1 : p; }
static bool core_info_current_supports_savestate_level(int min) { return min && level; }
""" + code + r"""
int main(int argc, char **argv)
{
   for (int i = 1; i < argc; i++) {
      core = argv[i]; level = true; bool yes = core_info_current_supports_runahead();
      level = false; if (core_info_current_supports_runahead()) return 1;
      puts(yes ? "yes" : "no");
   }
   core = NULL; level = true;
   return core_info_current_supports_runahead();
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp)/"exact.c"
    source.write_text(HARNESS)
    subprocess.run([shutil.which("cc") or "clang", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    source, "-o", Path(tmp)/"exact"], check=True)

    def ask(*paths):
        return subprocess.run([Path(tmp)/"exact", *paths], check=True, capture_output=True,
                              text=True).stdout.split()

    for folder in ("/usr/lib/libretro/", "/run/bird/pack/usr/lib/libretro/", ""):
        for name in sorted(built):
            assert ask(f"{folder}{name}_libretro.so") == ["yes" if name in exact else "no"], name
    assert set(ask("", "/usr/lib/libretro/", "nestopia", "nestopia_libretro.so.old", "nestopia_libretro.info",
                   "xnestopia_libretro.so", "nestopia2_libretro.so", "nestopia_libretro.so/")) == {"no"}
print("PASS only cores found exact can run ahead:", " ".join(sorted(exact)))
