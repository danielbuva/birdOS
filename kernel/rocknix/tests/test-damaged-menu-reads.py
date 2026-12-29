#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The menu waits for none of its small files: not for one with a damaged
length, not for a pipe in a file's place. And a setting is on the card once it
is written, whoever plays."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
MENU = (ROOT/"launcher/bird-launcher.c").read_text()
PROGRAM = r'''
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#define CATALOG_PATH_MAX_BYTES 1023U
#define MENU_DIM_SETTING_DIRECTORY "/storage/bird-data/Bird/state"
static unsigned long long bytes;
static long fixed_open(const char *path, int flags) { printf("open %s\n", path); return open(path, flags); }
static long fixed_create(const char *path, int flags, int mode) { return open(path, flags, mode); }
static long fixed_rename(const char *a, const char *b) { return rename(a, b); }
static long fixed_unlink(const char *path) { return unlink(path); }
static long sys_read(int fd, void *to, u64 length) { long n = read(fd, to, length); bytes += n > 0 ? n : 0; return n; }
static long sys_close(int fd) { return close(fd); }
static long sys_fsync(int fd) { return fsync(fd); }
static int write_exact(int fd, const char *text, u64 n) { return write(fd, text, n) == (long)n ? 0 : -1; }
static char person_id[20];
static const char *totals, *journal;
#define PLAYED_TOTALS totals
#define PLAYED_LOG journal
#include "bird-played.h"
FUNCTIONS
int main(int argc, char **argv) {
    static char text[64], temp[600];
    (void)argc;
    if (!strcmp(argv[1], "played")) {
        totals = argv[2], journal = argv[3];
        unsigned long long played = played_seconds("/a.gba");
        printf("%llu %llu\n", played, bytes);
    } else if (!strcmp(argv[1], "small")) {
        printf("%ld\n", read_small_file(argv[2], text, sizeof(text)));
    } else {
        snprintf(temp, sizeof(temp), "%s.new", argv[2]);
        printf("%d\n", store_setting_bytes(temp, argv[2], "on", 2));
    }
    return 0;
}
'''


def function(name):
    found = re.search(r"^static [^;{]*\b" + name + r"\([^;{]*\{.*?^\}\n", MENU, re.M | re.S)
    return found[0]


class MenuReads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.top = Path(cls.folder.name)
        (cls.top/"host.c").write_text(PROGRAM.replace("FUNCTIONS", function("read_small_file") + function("store_setting_bytes")))
        subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-I", ROOT/"launcher",
                        cls.top/"host.c", "-o", cls.top/"host"], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def run_it(self, *args):
        return subprocess.run([self.top/"host", *args], capture_output=True, text=True, timeout=10, check=True).stdout.split("\n")

    def test_playtime_with_a_damaged_length(self):
        good = b"bird-playtime 1\nt 1000 3 1700000000 /a.gba\n"
        for name in "totals", "journal":
            (self.top/name).write_bytes(good if name == "totals" else b"")
        self.assertEqual(self.run_it("played", self.top/"totals", self.top/"journal")[-2], f"1000 {len(good)}")
        for name in "totals", "journal":
            with self.subTest(name):
                os.truncate(self.top/name, 5 << 30)
        seconds, read = map(int, self.run_it("played", self.top/"totals", self.top/"journal")[-2].split())
        self.assertEqual(seconds, 1000)
        self.assertLessEqual(read, 8 << 20)

    def test_a_pipe_in_a_files_place(self):
        pipe = self.top/"pipe"
        os.mkfifo(pipe)
        self.assertEqual(self.run_it("small", pipe)[-2], "0")
        self.assertEqual(self.run_it("played", pipe, pipe)[-2], "0 0")

    def test_a_setting_syncs_its_own_folder(self):
        folder = self.top/"Bird/players/kim"
        folder.mkdir(parents=True)
        said = self.run_it("store", folder/"setting")
        self.assertEqual((folder/"setting").read_text(), "on")
        self.assertEqual(said[:2], [f"open {folder}", "0"])


if __name__ == "__main__":
    unittest.main()
