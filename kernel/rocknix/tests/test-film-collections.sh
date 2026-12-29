#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The menu in tools/look must see and edit lists on either host.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-film.XXXXXX")
trap 'rm -rf "$tmp"' EXIT INT TERM HUP
mkdir -p "$tmp/storage/bird-data/Bird/state" "$tmp/storage/bird-data/Bird/players/2"
state="$tmp/storage/bird-data/Bird/state"
printf 'broken' >"$state/home-tiles"
printf 'broken' >"$state/look"
printf 'first' >"$state/recent.txt"
mkdir "$state/home-tiles.damaged" "$state/look.damaged"
clang -O0 -w -std=gnu11 -I"$root/launcher" -I"$root/tools/look" -x c -o "$tmp/check" - <<'C'
#include <assert.h>
#define main film_main
#define FILM_PLAIN 1
#include "film.c"
#undef main
#include "kit/kept.h"

static void damaged_settings(void) {
    const char *path = "/storage/bird-data/Bird/state/look";
    const char *temp = "/storage/bird-data/Bird/state/look.tmp";
    u8 kept = KEPT_DAMAGED;
    int moved;
    char text[16];
    /* A directory at the backup name is not an earlier copy. */
    assert(!home_file_is_free(&moved));
    assert(kept_store(temp, path, "new", 3, &kept) && kept == KEPT_DAMAGED);
    assert(read_small_file(path, text, sizeof(text)) == 6 && !strcmp(text, "broken"));
    assert(read_small_file(HOME_TILES_PATH, text, sizeof(text)) == 6 && !strcmp(text, "broken"));
    char name[1024];
    assert(!rmdir(film_path(HOME_TILES_PATH ".damaged", name, sizeof(name))));
    assert(!rmdir(film_path("/storage/bird-data/Bird/state/look.damaged", name, sizeof(name))));
    config_dir_fd = (int)fixed_open("/storage/bird-data/Bird/state", O_RDONLY);
    assert(config_dir_fd >= 0);
    assert(!store_setting(temp, HOME_TILES_PATH ".damaged", ""));
    assert(!home_file_is_free(&moved));
    assert(!fixed_unlink(HOME_TILES_PATH ".damaged"));
    assert(home_file_is_free(&moved) && moved);
    /* A new edit won the name in the meantime. Keep both files. */
    assert(!store_setting(temp, HOME_TILES_PATH, "tools"));
    assert(move_to_free_name(HOME_TILES_PATH ".damaged", HOME_TILES_PATH) == -17);
    /* Failing to create the replacement restores the original. */
    assert(kept_store("/missing/dir/look.tmp", path, "new", 3, &kept));
    assert(read_small_file(path, text, sizeof(text)) == 6 && !strcmp(text, "broken"));
    assert(!kept_store(temp, path, "new", 3, &kept) && kept == KEPT_FINE);
    kept = KEPT_DAMAGED;
    assert(!kept_store(temp, path, "again", 5, &kept));
    sys_close(config_dir_fd);
    config_dir_fd = -1;
}

int main(int argc, char **argv) {
    assert(argc == 2);
    film_root = argv[1];
    long recent = fixed_create(RECENT_PATH, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
    assert(recent >= 0 && sys_write((int)recent, "\nnext\n", 6) == 6);
    sys_close((int)recent);
    const char *address = "/storage/roms/GB/One.gb";
    /* Enough entries that the menu must read the folder more than once. */
    for (int i = 24; i; i--) {
        char name[64];
        snprintf(name, sizeof(name), "List %02d for a trip with friends", i);
        assert(!write_collection(name, address, 1));
    }
    read_collections();
    assert(collections_read && collection_count == 24);
    assert(!strcmp(collection_file[23], "List 24 for a trip with friends"));
    char from[COLLECTION_PATH_BYTES], to[COLLECTION_PATH_BYTES];
    collection_path(collection_file[0], ".txt", from);
    collection_path(collection_file[1], ".txt", to);
    assert(syscall6(276, AT_FDCWD, (long)from, AT_FDCWD, (long)to, 1, 0) == -17);
    assert(!write_collection(collection_file[0], address, 0));
    strcpy(person_id, "2");
    read_collections();
    assert(collections_read && !collection_count);
    assert(!write_collection("Other", address, 1));
    read_collections();
    assert(collections_read && collection_count == 1 && !strcmp(collection_file[0], "Other"));
    *person_id = 0;
    read_collections();
    assert(collections_read && collection_count == 23);
    assert(!strcmp(collection_file[0], "List 02 for a trip with friends"));
    damaged_settings();
}
C
"$tmp/check" "$tmp"
test "$(cat "$state/home-tiles.damaged")" = broken
test "$(cat "$state/home-tiles")" = tools
test "$(cat "$state/look.damaged")" = broken
test "$(cat "$state/look")" = again
test "$(cat "$state/recent.txt")" = "$(printf 'first\nnext')"
test "$(cat "$tmp/storage/bird-data/Bird/players/2/collections/Other.txt")" = /storage/roms/GB/One.gb
