#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# A damaged file may be replaced only after its copy and the name of the copy
# are on the card. A retry must not lose an earlier one.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-kept.XXXXXX")
trap 'rm -rf "$tmp"' EXIT INT TERM HUP
"${CC:-cc}" -std=gnu11 -Wall -Wextra -Werror -I"$root/apps/kit" -x c -o "$tmp/test" - <<'C'
#include <assert.h>
#include <errno.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int refuse;
static int card_sync(int fd)
{
    struct stat st;
    assert(!fstat(fd, &st));
    if (refuse == (S_ISDIR(st.st_mode) ? 2 : 1)) {
        errno = EIO;
        return -1;
    }
    return fsync(fd);
}

#define fsync card_sync
#include "bird-write.h"

static void put(const char *bytes)
{
    FILE *out = bird_create("card/list");
    assert(out && fwrite(bytes, 1, 8, out) == 8 && !fclose(out));
}

int main(void)
{
    const char *path = "card/list", *kept = "card/list.damaged", *first = "abc\0def\n";
    assert(!mkdir("card", 0700));
    put(first);
    assert(!mkdir(kept, 0700) && !bird_keep_damaged(path) && !rmdir(kept));
    assert(!symlink("list", kept) && !bird_keep_damaged(path) && !unlink(kept));
    refuse = 1;
    assert(!bird_keep_damaged(path) && access(kept, F_OK));
    refuse = 2;
    assert(!bird_keep_damaged(path) && !access(kept, F_OK));
    assert(!bird_keep_damaged(path));
    refuse = 0;
    assert(bird_keep_damaged(path));
    put("another\n");
    assert(bird_keep_damaged(path));
    FILE *in = fopen(kept, "rb");
    char buf[9];
    assert(in && fread(buf, 1, sizeof(buf), in) == 8 && !memcmp(buf, first, 8) && !fclose(in));
    assert(!mkfifo("pipe", 0600) && !bird_keep_damaged("pipe") && access("pipe.damaged", F_OK));
    assert(!chdir("card") && bird_keep_damaged("list"));
}
C
(cd "$tmp" && ulimit -c 0 && ./test)
