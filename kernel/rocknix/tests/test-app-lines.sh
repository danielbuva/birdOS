#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The file budget in the shared reader includes line endings and skipped lines.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-lines.XXXXXX")
trap 'rm -rf "$tmp"' EXIT INT TERM HUP
"${CC:-cc}" -std=gnu11 -Wall -Wextra -Werror -I"$root/apps/kit" -x c -o "$tmp/read" - <<'C'
#include "bird-read.h"
#include <assert.h>
#include <string.h>

int main(void)
{
    const char rows[] = "\n\nx\0y\nlong\nok\nend\n";
    char line[4];
    FILE *file = tmpfile();
    assert(file && fwrite(rows, 1, sizeof(rows) - 1, file) == sizeof(rows) - 1);
    rewind(file);
    struct bird_lines in = { file, 14, false };
    assert(bird_line(&in, line, sizeof(line)) && !*line);
    assert(bird_line(&in, line, sizeof(line)) && !*line);
    assert(!in.damaged);
    assert(bird_line(&in, line, sizeof(line)) && !strcmp(line, "ok"));
    assert(in.damaged && !bird_line(&in, line, sizeof(line)));
    assert(!in.left && ftell(file) == 14);
    rewind(file);
    in = (struct bird_lines){ file, 1, false };
    assert(bird_line(&in, line, sizeof(line)) && !*line);
    assert(!bird_line(&in, line, sizeof(line)) && in.damaged && ftell(file) == 1);
    return fclose(file);
}
C
"$tmp/read"
