#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""bird-no-systemd.h against libsystemd itself: the ids and the object name that bird-scope
makes are the same, for good and for bad text. And the build that ships links no libsystemd."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
console = (ROOT / "tools/system/console.sh").read_text()
line = re.search(r"\n(?:.*\\\n)*.*-o usr/bin/bird-scope .*\n", console)[0]
assert "scope_flags=(-DBIRD_NO_SYSTEMD)" in console and '"${scope_flags[@]}"' in line and "systemd" not in line, line

from systemd_fixture import systemd_flags  # noqa: E402
cc, cflags, ldflags = systemd_flags()
MAIN = r'''
int main(void)
{
    static const char *const words[] = { "", "0", "0123456789abcdef0123456789ABCDEF",
        "01234567-89ab-cdef-0123-456789abcdef", "0123456789abcdef0123456789abcdeg",
        "0123456789abcdef0123456789abcde", "0123456789abcdef0123456789abcdef0",
        "0123456-789ab-cdef-0123-456789abcdef", "01234567-89ab-cdef-0123-456789abcde-",
        "01234567-89ab-cdef-0123-456789abcdef0", "00000000000000000000000000000000",
        " 123456789abcdef0123456789abcdef0", "ffffffffffffffffffffffffffffffff", "bird-content-0a.scope", "a b_c" };
    char text[SD_ID128_STRING_MAX];
    sd_id128_t first, last, boot, again;
    memset(&first, 0, sizeof(first));
    for (size_t i = 0; i < sizeof(words) / sizeof(*words); i++) {
        sd_id128_t id;
        memset(&id, 0, sizeof(id));
        int r = sd_id128_from_string(words[i], &id) < 0 ? -1 : 0;
        printf("%d %s %d %d\n", r, sd_id128_to_string(id, text), !!sd_id128_is_null(id), !!sd_id128_equal(id, first));
        printf(SD_ID128_FORMAT_STR "\n", SD_ID128_FORMAT_VAL(id));
        char *path = NULL;
        printf("%d", sd_bus_path_encode("/org/freedesktop/systemd1/unit", words[i], &path) < 0);
        printf(" %s\n", path);
        free(path);
        last = id;
    }
    printf("%d %d", sd_id128_get_boot(&boot) < 0, sd_id128_get_boot(&again) < 0);
    printf(" %d %s %d\n", !!sd_id128_equal(boot, again), sd_id128_to_string(boot, text), !!sd_id128_equal(boot, last));
    return 0;
}
'''
said = []
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "ids.c"
    source.write_text('#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#ifdef BIRD_NO_SYSTEMD\n'
                      f'#include "{ROOT}/tools/system/bird-no-systemd.h"\n#else\n#include <systemd/sd-bus.h>\n'
                      "#include <systemd/sd-id128.h>\n#endif\n" + MAIN)
    for flags, libraries in ((["-DBIRD_NO_SYSTEMD", "-fsanitize=address,undefined"], []), (cflags, ldflags)):
        subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", *flags, source, "-o", f"{tmp}/ids", *libraries], check=True)
        said.append(subprocess.run([f"{tmp}/ids"], capture_output=True, text=True, check=True).stdout.splitlines())
assert len(said[0]) == len(said[1]) == 15 * 3 + 1
for ours, theirs in zip(*said):
    assert ours == theirs, (ours, theirs)
