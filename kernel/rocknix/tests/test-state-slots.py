#!/usr/bin/env python3
"""Where a new save state goes (tools/system/bird-slots.h), for RetroArch and the small
player: never over a state somebody still has, whatever they looked at and whatever the
card says or fails to say."""
import ctypes
import errno
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
CC = os.environ.get("CC", "cc")
if sys.platform != "linux":
    print("SKIP: needs Linux")
    sys.exit(77)

HOST = r"""
#include <dirent.h>
#include <errno.h>
#include <sys/stat.h>
#include <stdlib.h>
#include <unistd.h>
int fail_open = -1, fail_read = -1, fail_look = -1, looks;     /* the call that fails, counted down */
char *gone;     /* leaves once the folder was read */
static int failing(int *which) { if (*which < 0 || (*which)--) return 0; errno = EIO; return 1; }
static DIR *open_folder(const char *p) { return failing(&fail_open) ? 0 : opendir(p); }
static struct dirent *read_folder(DIR *d)
{
    struct dirent *e = failing(&fail_read) ? 0 : readdir(d);
    if (!e && gone) { unlink(gone); gone = 0; errno = 0; }
    return e;
}
static int look(const char *p, struct stat *st) { looks++; return failing(&fail_look) ? -1 : lstat(p, st); }
#define opendir open_folder
#define readdir read_folder
#define lstat look
#include "bird-slots.h"
static struct bird_slots s;
int start(const char *path, unsigned keep) { return bird_slots_start(&s, path, keep); }
int next(const char *path, unsigned keep) { return bird_slots_next(&s, path, keep); }
int saved(const char *path, unsigned keep, int slot) { return bird_slots_saved(&s, path, keep, slot); }
"""


class Slots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="bird-slots-"))
        (cls.tmp / "host.c").write_text(HOST)
        subprocess.run([CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", "-I", ROOT / "tools/system",
                        cls.tmp / "host.c", "-o", cls.tmp / "host.so"], check=True)
        cls.so = ctypes.CDLL(str(cls.tmp / "host.so"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def setUp(self):
        self.folder = self.tmp / "states"
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir()
        self.base = self.folder / "Game.state"
        self.time = 1_700_000_000

    def file(self, slot):
        return pathlib.Path(f"{self.base}{slot or ''}")

    def put(self, *slots):
        for slot in slots:
            self.time += 10
            self.file(slot).write_text(str(self.time))
            os.utime(self.file(slot), (self.time, self.time))

    def upset(self, what, call=0):
        ctypes.c_int.in_dll(self.so, "fail_" + what).value = call

    def vanish(self, slot):
        self.name = os.fsencode(self.file(slot))      # C reads these bytes later
        ctypes.c_char_p.in_dll(self.so, "gone").value = self.name

    def path(self):
        return os.fsencode(self.base)

    def start(self, keep):
        return self.so.start(self.path(), keep)

    def next(self, keep):
        return self.so.next(self.path(), keep)

    def saved(self, keep, slot):
        return self.so.saved(self.path(), keep, slot)

    def test_first_ones(self):
        self.assertEqual((self.start(0), self.next(0)), (0, 1))
        self.assertEqual((self.start(3), self.next(3)), (3, 0))
        self.put(0, 1, 2)
        self.assertEqual((self.start(3), self.next(3)), (2, 3))
        self.assertEqual((self.start(0), self.next(0)), (2, 3))
        shutil.rmtree(self.folder)          # nobody saved with this emulator yet
        self.assertEqual((self.start(0), self.next(0)), (0, 1))

    def test_only_this_game(self):
        for name in ("Game.state07", "Game.state4.png", "Game.state5x", "Game.state.auto", "Game 2.state8", "Game.state99999999999"):
            (self.folder / name).write_text("")
        (self.folder / "Game.state6").mkdir()
        self.put(2)
        self.assertEqual((self.start(0), self.next(0)), (2, 3))

    def test_a_place_taken_meanwhile(self):
        """The state a start refused, or one that came over from another handheld."""
        self.put(0, 1, 2)
        self.start(0)
        self.put(3, 4)
        self.assertEqual(self.next(0), 5)
        self.start(9)
        (self.folder / "Game.state5").mkdir()
        self.assertEqual(self.next(9), 6)

    def test_one_lookup(self):
        self.put(0, 1, 2)
        self.start(0)
        looks = ctypes.c_int.in_dll(self.so, "looks")
        looks.value = 0
        self.assertEqual((self.next(0), looks.value), (3, 1))

    def test_a_card_that_does_not_answer(self):
        """Nothing is written until the folder was read to its end."""
        self.put(0, 1, 2)
        for keep in (0, 3):
            for what in ("open", "read"):
                for call in range(1 if what == "open" else 5):
                    with self.subTest(keep=keep, what=what, call=call):
                        self.upset(what, call)
                        self.assertEqual(self.start(keep), -1)
                        self.upset(what, call)
                        self.assertEqual(self.next(keep), -1)
                        self.assertEqual(self.next(keep), 3)    # it answers again
            self.upset("look")
            self.assertEqual((self.next(keep), self.next(keep)), (-1, 3))
        self.put(3)
        self.upset("read", 2)
        self.assertEqual(self.saved(3, 3), -1)                  # and nothing goes

    def test_the_power_went_before_the_oldest_did(self):
        self.put(2, 3, 0, 1)        # 2 is the oldest and was about to go
        self.assertEqual((self.start(3), self.next(3)), (1, 2))
        self.put(2)
        self.assertEqual(self.saved(3, 2), 3)

    def test_a_file_that_goes_while_the_folder_is_read(self):
        """The ring was full a moment ago. The gap is the place then."""
        self.put(0, 1, 2, 3)
        self.vanish(2)
        self.assertEqual(self.start(3), 1)
        self.assertEqual(self.next(3), 2)

    def test_another_limit(self):
        self.put(0, 1, 2, 3, 4)
        self.start(0)
        self.assertEqual(self.next(2), 0)       # 0, 1 and 2 are full, 2 is the newest of them
        self.assertEqual(self.next(9), 5)
        self.assertEqual(self.next(5000), 5)
        self.assertEqual(self.saved(5000, 5), -1)

    def test_any_life(self):
        """Saves, cuts, new starts, removed files: a save only ever lands on the oldest state of
        a full ring, and as many as were asked for stay. A ring with holes that somebody made is
        gone round in order, so there it is one of the older ones."""
        chance = random.Random(7)
        for life in range(150):
            shutil.rmtree(self.folder)
            self.folder.mkdir()
            keep = chance.choice((0, 0, 1, 2, 3, 7))
            holes = life % 2
            order = []      # places, the oldest first
            self.start(keep)
            for _ in range(60):
                event = chance.random()
                if event < 0.15:
                    self.start(keep)
                elif event < 0.25 and order and holes:
                    slot = order.pop(chance.randrange(len(order)))
                    self.file(slot).unlink()
                else:
                    slot = self.next(keep)
                    if self.file(slot).exists():
                        self.assertTrue(keep and len(order) == keep + 1, (life, order, slot))
                        self.assertTrue(slot == order[0] or holes and slot != order[-1], (life, order, slot))
                        order.remove(slot)
                    self.put(slot)
                    order.append(slot)
                    if chance.random() < 0.1:       # the power goes here
                        self.start(keep)
                        continue
                    gone = self.saved(keep, slot)
                    if gone >= 0:
                        self.assertEqual(len(order), keep + 1)
                        self.assertTrue(gone == order[0] or holes and gone != slot, (life, order, slot, gone))
                        order.remove(gone)
                        self.file(gone).unlink()
                    if keep:
                        self.assertLessEqual(len(order), keep)


if __name__ == "__main__":
    unittest.main()
