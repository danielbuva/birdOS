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

menu_section = doc.split("## Menu and game/system choices")[1].split("The four game/system")[0]
paths = dict(re.findall(r"^\| `([^`]+)` \| `([^`]+)` \|", menu_section, re.M))
menu_keys = ("power-mode", "resume-game", "read-ahead", "game-start", "ds-3d", "game-language")
clang = shutil.which("clang")
if sys.platform == "linux" and clang:
    with tempfile.TemporaryDirectory(prefix="bird-menu-owners-") as name:
        temp = Path(name)
        probe = temp / "menu.c"
        probe.write_text(r"""
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "bird-launcher.c"
#undef pollfd
#undef timespec
static const char *wanted_path, *value;
static unsigned opens, reads, closes;
long bird_test_syscall6(long n,long a,long b,long c,long d,long e,long f)
{
    (void)d;(void)e;(void)f;
    if(n==56) {
        assert(a==AT_FDCWD && !strcmp((const char *)b,wanted_path));
        opens++;
        return 1000;
    }
    if(n==63) {
        assert(a==1000 && c >= (long)strlen(value));
        reads++;
        memcpy((void *)b,value,strlen(value));
        return strlen(value);
    }
    if(n==57) { assert(a==1000); closes++; return 0; }
    abort();
}
int main(void)
{
    const unsigned rows[]={SETTING_POWER_MODE, SETTING_RESUME_GAME,
        SETTING_READ_AHEAD, SETTING_GAME_START, SETTING_DS_3D, SETTING_GAME_LANGUAGE};
    const char *const keys[]={"POWER_MODE","RESUME_GAME","READ_AHEAD","GAME_START","DS_3D","GAME_LANGUAGE"};
    const char *const expected[][3]={{"","performance","saver"},{"","always","off"},
        {"","on",NULL},{"","title",NULL},{"","sharper",NULL},{"","off",NULL}};
    for(unsigned n=0;n<sizeof(rows)/sizeof(*rows);n++) {
        const struct menu_setting *s=&menu_setting[rows[n]];
        assert(s->count==(expected[n][2]?3U:2U));
        wanted_path=s->path;
        printf("%s\t%s\n",keys[n],wanted_path);
        for(unsigned j=1;j<s->count;j++) {
            char text[32];
            assert(!strcmp(s->choice[j].value,expected[n][j]));
            assert(snprintf(text,sizeof(text),"%s \n",expected[n][j])>0);
            value=text;
            opens=reads=closes=0;
            assert(read_setting(rows[n])==j);
            assert(opens==1 && reads==1 && closes==1);
        }
    }
    assert(CHOICES_ROWS==4 && !strcmp(CHOICES_PATH,CHOICES_DIR "play-choices"));
    return 0;
}
""")
        exe = temp / "menu"
        subprocess.run([clang, "-std=gnu11", "-O1", "-w", "-ffunction-sections",
                        "-fdata-sections", "-Wl,--gc-sections", "-I", ROOT / "launcher",
                        probe, "-o", exe], check=True)
        declared = dict(row.split("\t",1) for row in subprocess.check_output(
            [exe],text=True,timeout=10).splitlines())
        declared = {key: value.removeprefix("/storage/bird-data/Bird/state/")
                    for key,value in declared.items()}
    print("PASS six actual menu owner paths, eight exact nondefault values and one-read behavior")
else:
    menu = (ROOT / "launcher/menu.generated.h").read_text()
    declared = dict(re.findall(r'\[SETTING_(\w+)\] = \{\s*"/storage/bird-data/Bird/state/([^"]+)"', menu))
    choices = (ROOT / "launcher/bird-choices.h").read_text()
    assert "#define CHOICES_ROWS 4U" in choices
    assert '#define CHOICES_PATH CHOICES_DIR "play-choices"' in choices
for key in menu_keys:
    assert paths[key] == declared[key.upper().replace("-", "_")]
print(f"PASS {len(keys)} exact local session keys, {len(paths)} game-menu paths, four shared game/system rows")
