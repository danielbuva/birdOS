#!/usr/bin/env python3
"""Room for saves on a full card (tools/system/bird-room.h): held, given and taken back."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

if not sys.platform.startswith("linux"):
    print("SKIP: the menu's message goes through a Linux socket")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
HARNESS = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>
/* A card with FREE units left, of which the held file takes its own. */
static int small(const char *path, struct statvfs *fs)
{
    char held[512];
    struct stat st;
    snprintf(held, sizeof(held), "%s/Bird/room-for-saves", path);
    memset(fs, 0, sizeof(*fs));
    fs->f_frsize = 1024;
    fs->f_bavail = (fsblkcnt_t)(atoi(getenv("FREE")) - (!lstat(held, &st) && S_ISREG(st.st_mode) ? st.st_size / 1024 : 0));
    fs->f_flag = getenv("CLOSED") ? ST_RDONLY : 0;
    return getenv("SILENT") ? -1 : 0;
}
static int longer(int fd, off_t length)
{
    if (getenv("FULL")) {
        errno = ENOSPC;
        return -1;
    }
    return ftruncate(fd, length);
}
#define statvfs(path, fs) small(path, fs)
#define ftruncate longer
#define ROOM_MB 1024ULL
#include "tools/system/bird-room.h"
int main(int argc, char **argv)
{
    if (argc < 3)
        return 9;
    if (!strcmp(argv[1], "give"))
        return room_give(argv[2]) ? 0 : 1;
    room_look(argv[2], !strcmp(argv[1], "quiet"));
    return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    card, notice, program = Path(tmp) / "card", Path(tmp) / "notice", Path(tmp) / "room"
    (Path(tmp) / "room.c").write_text(HARNESS)
    subprocess.run([os.environ.get("CC", "cc"), "-Os", "-Wall", "-Wextra", "-Werror", f'-DBIRD_NOTICE_FILE="{notice}"',
                    f"-I{ROOT}", "-o", program, Path(tmp) / "room.c"], check=True)
    room = card / "Bird/room-for-saves"

    def look(free, how="look", **more):
        return subprocess.run([program, how, card], env={"FREE": str(free), **more}).returncode

    def held():
        return room.stat().st_size // 1024 if room.exists() else 0

    # Not a card of ours: nothing is made. An unfinished one is no reason to stop either.
    card.mkdir()
    assert look(1000) == 0 and not list(card.iterdir())
    (card / "Bird").mkdir()

    # Plenty: 64 are held, once. The menu has nothing to say.
    assert look(255) == 0 and held() == 0
    assert look(256) == 0 and held() == 64
    before = room.stat()
    assert look(256) == 0 and room.stat() == before and not notice.exists()

    # A person fills the card. From 32 beside it on nothing happens, below that it goes and the menu says why.
    assert look(64 + 32) == 0 and held() == 64 and not notice.exists()
    assert look(64 + 31) == 0 and held() == 0
    assert notice.read_text() == "warning 8000 almost-full\n"
    notice.unlink()
    # What it gave is not taken back at once, and with that much free there is nothing to say.
    assert look(64 + 31) == 0 and held() == 0 and not notice.exists()
    # Used up as well: said again, and there is nothing to give.
    assert look(31) == 0 and notice.exists() and look(31, "give") == 1
    notice.unlink()
    # Room was made.
    assert look(300) == 0 and held() == 64

    # A save waits for room: given at once, and never while there is room anyway.
    assert look(64 + 64, "give") == 1 and held() == 64
    assert look(64 + 63, "give") == 0 and held() == 0 and not notice.exists()

    # "A save is not on the card" is worse: the room goes and this keeps quiet.
    assert look(300) == 0 and look(64, "quiet") == 0 and held() == 0 and not notice.exists()

    # A card that can't be written, or doesn't say what is free, is left alone.
    assert look(300) == 0 and held() == 64
    for trouble in ("CLOSED", "SILENT"):
        assert look(64, **{trouble: "1"}) == 0 and look(64, "give", **{trouble: "1"}) == 1
        assert held() == 64 and not notice.exists()

    # Cut off before it had its size: finished by the next look. The card has no such piece: nothing stays.
    room.write_bytes(b"")
    assert look(300) == 0 and held() == 64
    room.unlink()
    assert look(300, FULL="1") == 0 and not room.exists()

    # Whatever else has this name isn't ours.
    other = Path(tmp) / "other"
    other.write_text("a save")
    room.symlink_to(other)
    assert look(300) == 0 and look(10) == 0 and look(10, "give") == 1
    assert room.is_symlink() and other.read_text() == "a save"
print("PASS room for saves")
