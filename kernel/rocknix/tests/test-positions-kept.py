#!/usr/bin/env python3
"""Kept positions (tools/system/check-positions-kept.py): each answer it can give, with a small
emulator made here. It counts pictures, draws the count and keeps it in its in-game save."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/system/check-positions-kept.py"
CORE = r'''
#include "play-libretro.h"
#include <string.h>
#ifndef FORMAT
#define FORMAT 1
#endif
static struct { unsigned format, count, start; } now = {FORMAT, 0, 0};
static unsigned char save[64];
static retro_video_refresh_t video;
static retro_input_state_t input;
void retro_set_environment(retro_environment_t e) { enum retro_pixel_format f = RETRO_PIXEL_FORMAT_XRGB8888; e(10, &f); }
void retro_set_video_refresh(retro_video_refresh_t v) { video = v; }
void retro_set_audio_sample(retro_audio_sample_t a) { (void)a; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t a) { (void)a; }
void retro_set_input_poll(retro_input_poll_t p) { (void)p; }
void retro_set_input_state(retro_input_state_t i) { input = i; }
void retro_init(void) {}
void retro_get_system_info(struct retro_system_info *i) { i->library_name = "Counter"; }
void retro_get_system_av_info(struct retro_system_av_info *a) { a->geometry.max_width = 8; }
void retro_set_controller_port_device(unsigned p, unsigned d) { (void)p; (void)d; }
bool retro_load_game(const struct retro_game_info *g) { now.start = *(const unsigned char *)g->data; return true; }
void retro_run(void)
{
    static unsigned dots[64];
    now.count += 1 + (input(0, RETRO_DEVICE_JOYPAD, 0, RETRO_DEVICE_ID_JOYPAD_A) != 0);
    memcpy(save, &now.count, sizeof(now.count));
    for (unsigned i = 0; i < 64; i++) dots[i] = (now.count + now.start) * COLOR;
    video(dots, 8, 8, 32);
}
size_t retro_serialize_size(void) { return sizeof(now); }
bool retro_serialize(void *d, size_t n) { memcpy(d, &now, n); if (LONGER) ((char *)d)[n] = 0; return true; }
bool retro_unserialize(const void *d, size_t n)
{
    if (((const unsigned *)d)[0] != FORMAT) return false;
    memcpy(&now, d, n);
#ifdef CRASH
    __builtin_trap();
#endif
    return true;
}
void *retro_get_memory_data(unsigned id) { return id ? 0 : save; }
size_t retro_get_memory_size(unsigned id) { return id ? 0 : sizeof(save); }
'''


class Kept(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="positions-kept-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / "core.c").write_text(CORE)
        (self.tmp / "games/counter").mkdir(parents=True)
        (self.tmp / "games/counter/one.bin").write_bytes(b"\5")
        disc = self.tmp / "games/counter/a disc"
        disc.mkdir()
        (disc / "a.bin").write_bytes(b"\7")
        (disc / "disc.cue").write_bytes(b"\11")

    def build(self, name, *flags):
        folder = self.tmp / name
        folder.mkdir()
        given = " ".join(flags)
        flags = [*flags, *(f"-D{k}={v}" for k, v in (("COLOR", 1), ("LONGER", 0)) if f"-D{k}" not in given)]
        subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-I", ROOT / "apps/player", *flags,
                        self.tmp / "core.c", "-o", folder / "counter_libretro.so"], check=True)
        return folder

    def run_tool(self, *args, status=0):
        p = subprocess.run([sys.executable, "-B", TOOL, "--no-gl", *map(str, args)], capture_output=True, text=True)
        self.assertEqual(p.returncode, status, p.stdout + p.stderr)
        return p.stdout

    def test_answers(self):
        first, kept = self.build("first"), self.tmp / "set"
        said = self.run_tool("make", first, self.tmp / "games", kept)
        self.assertIn("2 made", said)
        about = json.loads((kept / "counter/a disc/after.json").read_text())
        self.assertEqual((about["start"], about["steady"], about["moves"]), ("disc.cue", True, 120))
        self.assertIn("2 the same", self.run_tool("open", first, kept))
        self.assertIn("2 the same", self.run_tool("open", self.build("rebuilt", "-O2"), kept))
        self.assertIn("2 alike", self.run_tool("open", self.build("shade", "-DCOLOR=(1+(now.count==950))"), kept))
        self.assertIn("2 DIFFERENT", self.run_tool("open", self.build("other", "-DCOLOR=0x10101"), kept, status=1))
        self.assertIn("2 refused", self.run_tool("open", self.build("newer", "-DFORMAT=2"), kept, status=1))
        self.assertIn("2 FAILED", self.run_tool("open", self.build("crash", "-DCRASH"), kept, status=1))
        self.assertIn("2 NOT TESTED", self.run_tool("open", self.tmp / "games", kept, status=1))

    def test_games_stay_away(self):
        first, kept = self.build("first"), self.tmp / "set"
        self.run_tool("make", first, self.tmp / "games", kept, "--without-games")
        self.assertFalse(list(kept.glob("counter/*/game")))
        self.assertIn("2 NOT TESTED", self.run_tool("open", first, kept, status=1))
        self.assertIn("2 the same", self.run_tool("open", first, kept, "--games", self.tmp / "games"))
        (self.tmp / "games/counter/one.bin").write_bytes(b"\6")
        self.assertIn("another version", self.run_tool("open", first, kept, "--games", self.tmp / "games", status=1))

    def test_longer_than_its_size(self):
        said = self.run_tool("make", self.build("longer", "-DLONGER=1"), self.tmp / "games", self.tmp / "set", status=1)
        self.assertIn("longer than its size", said)


if __name__ == "__main__":
    unittest.main()
