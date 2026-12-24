#!/usr/bin/env python3
"""The small game player (apps/player): which games it takes, with a made-up core that
counts its pictures. tools/system/check-player.py compares it with RetroArch on real cores,
apps/player/guest/run.py watches it on a whole emulated machine."""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[3]
PLAYER = ROOT / "apps/player"
CC = os.environ.get("CC", "cc")
if sys.platform != "linux" or subprocess.run([CC, "-x", "c", "-", "-lz", "-o", "/dev/null"], capture_output=True,
                                             input=b"#include <zlib.h>\n#include <drm/drm.h>\n#include <sound/asound.h>\n"
                                                   b"int main(void) { return !zlibVersion(); }").returncode:
    print("SKIP: needs Linux, its headers and zlib")
    sys.exit(77)

CORE = r"""
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#include "play-libretro.h"
static struct { unsigned char battery[8192]; unsigned count; } m;
static retro_video_refresh_t video; static retro_audio_sample_batch_t batch; static retro_input_poll_t look;
static unsigned short picture[160 * 144]; static short sound[1600];
unsigned retro_api_version(void) { return RETRO_API_VERSION; }
void retro_set_environment(retro_environment_t f) { (void)f; }
void retro_set_video_refresh(retro_video_refresh_t f) { video = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { batch = f; }
void retro_set_input_poll(retro_input_poll_t f) { look = f; }
void retro_set_input_state(retro_input_state_t f) { (void)f; }
void retro_init(void) {} void retro_deinit(void) {}
void retro_get_system_info(struct retro_system_info *i)
{ memset(i, 0, sizeof *i); i->library_name = "Fake"; i->library_version = "1"; i->valid_extensions = "gb"; }
void retro_get_system_av_info(struct retro_system_av_info *a)
{ memset(a, 0, sizeof *a); a->geometry.base_width = a->geometry.max_width = 160; a->geometry.base_height = a->geometry.max_height = 144;
  a->timing.fps = 60; a->timing.sample_rate = 48000; }
void retro_set_controller_port_device(unsigned p, unsigned d) { (void)p; (void)d; }
void retro_reset(void) { m.count = 0; }
bool retro_load_game(const struct retro_game_info *g) { return g && g->size == 4; }
void retro_unload_game(void) {}
unsigned retro_get_region(void) { return 0; }
void retro_run(void)
{
    look();
    m.count++;
    memcpy(m.battery, "BIRD", 4);
    memcpy(m.battery + 8, &m.count, 4);
    picture[0] = (unsigned short)m.count;
    video(picture, 160, 144, 320);
    batch(sound, 800);
}
size_t retro_serialize_size(void) { return sizeof m; }
bool retro_serialize(void *p, size_t n) { if (n < sizeof m) return false; memcpy(p, &m, sizeof m); return true; }
bool retro_unserialize(const void *p, size_t n) { if (n < sizeof m) return false; memcpy(&m, p, sizeof m); return true; }
void *retro_get_memory_data(unsigned id) { return id == RETRO_MEMORY_SAVE_RAM ? m.battery : NULL; }
size_t retro_get_memory_size(unsigned id) { return id == RETRO_MEMORY_SAVE_RAM ? sizeof m.battery : 0; }
void retro_cheat_reset(void) {} void retro_cheat_set(unsigned i, bool e, const char *c) { (void)i; (void)e; (void)c; }
"""


class Player(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="bird-play-"))
        cls.root, cls.cores = cls.tmp / "root", cls.tmp / "cores"
        cls.cores.mkdir()
        (cls.tmp / "core.c").write_text(CORE)
        subprocess.run([CC, "-shared", "-fPIC", "-I", PLAYER, cls.tmp / "core.c", "-o", cls.cores / "gambatte_libretro.so"], check=True)
        (cls.tmp / "retroarch").write_text('#!/bin/sh\necho "RetroArch $*"\n')
        (cls.tmp / "retroarch").chmod(0o755)
        for name, flags in (("bird-play", []), ("test-play", ["-DPLAY_TEST"])):
            subprocess.run([PLAYER / "build.sh", cls.tmp / name, CC, "-O1", "-g", "-DPLAY_GUEST", f'-DPLAY_ROOT="{cls.root}"',
                            f'-DPLAY_OTHER="{cls.tmp}/retroarch"', *flags], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def setUp(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.tmp / "card", ignore_errors=True)
        self.config = self.root / "storage/.config"
        self.state = self.root / "storage/bird-data/Bird/state"
        self.args = [str(self.tmp / "card" / p) for p in ("GB/Game.gb", "Saves", "States")]
        for folder in (self.config / "system/configs", self.config / "retroarch/config/Fake", self.state,
                       self.root / "storage/remappings/Fake", self.tmp / "card/GB", *self.args[1:]):
            pathlib.Path(folder).mkdir(parents=True)
        pathlib.Path(self.args[0]).write_bytes(b"game")
        self.system("")
        self.retro("")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("BIRD_")}
        self.env.update(BIRD_PROVIDER_DIR=str(self.cores), BIRD_PROVIDER_CORE="gambatte", BIRD_PROVIDER_SAVES=self.args[1],
                        BIRD_PROVIDER_STATES=self.args[2], BIRD_PROVIDER_ID="0" * 64 + "_" + "0" * 64)

    def system(self, more):
        (self.config / "system/configs/system.cfg").write_text(more + "system.autohotkeys=1\nglobal.autosave=1\n")

    def retro(self, more):
        (self.config / "retroarch/retroarch.cfg").write_text('aspect_ratio_index = "22"\n' + more)

    def fit(self, platform="gb", core="gambatte", **env):
        p = subprocess.run([self.tmp / "bird-play", "--fit", platform, core, *self.args], env={**self.env, **env},
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, 0 if p.stdout == "bird-play plays this\n" else 3, p.stdout + p.stderr)
        return p.stdout.removeprefix("RetroArch plays this: ").strip()

    def test_the_header_is_whole(self):
        """Numbers and layouts are those of RetroArch's own header, where it is."""
        whole = os.environ.get("LIBRETRO_INCLUDE")
        subprocess.run([CC, "-I", PLAYER, PLAYER / "check-libretro.c", "-o", self.tmp / "ours"], check=True)
        if whole:
            subprocess.run([CC, "-DWHOLE", "-I", whole, "-I", PLAYER, PLAYER / "check-libretro.c", "-o", self.tmp / "theirs"], check=True)
            self.assertEqual(*(subprocess.check_output([self.tmp / n]) for n in ("ours", "theirs")))

    def test_what_it_takes(self):
        self.assertEqual(self.fit(), "bird-play plays this")
        self.system("global.ratio=4/3\nglobal.analogue=0\nglobal.rewind=0\nglobal.smooth=none\n")
        self.assertEqual(self.fit(), "bird-play plays this")

    def test_what_retroarch_keeps(self):
        self.assertEqual(self.fit(core="mupen64plus_next"), "this system")
        self.assertEqual(self.fit(platform="psx"), "this system")
        self.assertEqual(self.fit(BIRD_SONG="/x"), "a kept song")
        for line, why in (("global.rewind=1", "rewind"), ("gb.runahead=1", "runahead"), ("global.integerscale=1", "integerscale"),
                          ("global.smooth=1", "smooth"), ("global.showFPS=1", "showFPS"), ("system.autohotkeys=0", "own button settings")):
            with self.subTest(line):
                self.system(line + "\n")
                self.assertNotEqual(self.fit(), "bird-play plays this")
        self.system("")
        for line, why in (('screen_orientation = "1"', "screen_orientation"), ('audio_volume = "6.0"', "audio_volume"),
                          ('input_overlay_enable = "true"', "input_overlay_enable"), ('save_file_compression = "true"', "save_file_compression")):
            with self.subTest(line):
                self.retro(line + "\n")
                self.assertEqual(self.fit(), why)
        self.retro("")
        for path, why in (("Fake/Game.cfg", "a config or shader for this game"), ("Fake/gb.slangp", "a config or shader for this game"),
                          ("Fake/Fake.cfg", "a config or shader for this game"), ("global.slangp", "a shader for all games")):
            with self.subTest(path):
                file = self.config / "retroarch/config" / path
                file.write_text("")
                self.assertEqual(self.fit(), why)
                file.unlink()
        (self.config / "retroarch/config/Fake/Other.cfg").write_text("")
        self.assertEqual(self.fit(), "bird-play plays this")
        remap = self.root / "storage/remappings/Fake/Fake.rmp"
        remap.write_text("")
        self.assertEqual(self.fit(), "buttons for this game")
        remap.unlink()
        for name in ("shortcuts", "picture-look", "perf-look", "last-time", "keep-song", "clips"):
            (self.state / name).write_text("")
            self.assertEqual(self.fit(), name)
            (self.state / name).unlink()

    def play(self, script, writer=False, tool="test-play"):
        file = self.tmp / "steps"
        file.write_text(script)
        env = {**self.env, "PLAY_SCRIPT": str(file), "INVOCATION_ID": uuid.uuid4().hex}
        if writer:
            env["BIRD_SAVE_WRITER"] = "1"
        return subprocess.run([self.tmp / tool, "--bird-session", "gb", "gambatte", *self.args], env=env,
                              capture_output=True, text=True, timeout=60)

    def test_becomes_retroarch(self):
        """What it can't do goes to RetroArch with the same words, and nothing was written."""
        self.system("global.rewind=1\n")
        p = self.play("")
        self.assertEqual((p.returncode, p.stdout), (0, f"RetroArch --bird-session gb gambatte {' '.join(self.args)}\n"), p.stderr)
        self.system("")
        p = self.play("", tool="bird-play")     # no such display here
        self.assertIn("this display", p.stderr)
        self.assertEqual(p.stdout, f"RetroArch --bird-session gb gambatte {' '.join(self.args)}\n")
        self.assertFalse([f for d in self.args[1:] for f in pathlib.Path(d).iterdir()])

    def run_bird(self):
        """The player keeps copies under /run/bird, which only root may make."""
        try:
            pathlib.Path("/run/bird").mkdir(exist_ok=True)
        except PermissionError:
            self.skipTest("needs /run/bird")

    def test_goes_on(self):
        self.run_bird()
        battery = pathlib.Path(self.args[1], "Game.srm")

        def count():
            data = battery.read_bytes()
            self.assertEqual((len(data), data[:4]), (8192, b"BIRD"))
            return int.from_bytes(data[8:12], "little")
        self.assertEqual(self.play("run 50\n").returncode, 0)
        self.assertEqual(count(), 50)
        self.assertEqual(self.play("run 10\n").returncode, 0)
        self.assertEqual(count(), 60)
        self.assertEqual(self.play("run 5\nsave\nrun 20\nload\nrun 1\n").returncode, 0)
        self.assertEqual(count(), 66)
        self.system("")
        (self.config / "system/configs/system.cfg").write_text("system.autohotkeys=1\nglobal.autosave=0\n")
        self.assertEqual(self.play("run 7\n").returncode, 0)
        self.assertEqual(count(), 7)

    def battery(self):
        return int.from_bytes(pathlib.Path(self.args[1], "Game.srm").read_bytes()[8:12], "little")

    def test_an_older_slot_leaves_the_newer_battery_file(self):
        """Until the game itself saves, on the card is what it saved last (bird-pair.h, BIRD_HELD)."""
        self.run_bird()
        self.assertEqual(self.play("run 50\nsave\nrun 20\nload\nbattery\n").returncode, 0)
        self.assertEqual(self.battery(), 70)
        self.assertEqual(self.play("battery\n").returncode, 0)     # resumed at 50
        self.assertEqual(self.battery(), 70)
        self.assertEqual(self.play("run 1\nbattery\n").returncode, 0)
        self.assertEqual(self.battery(), 51)

    def test_an_older_save_put_back_counts(self):
        """The same bird-pair.h as in RetroArch. The state left with the newer save goes to a slot."""
        file = pathlib.Path(self.args[1], "Game.srm")
        self.assertEqual(self.play("run 50\n").returncode, 0)
        older = file.read_bytes()
        self.assertEqual(self.play("run 20\n").returncode, 0)      # saved only while leaving
        self.assertEqual(self.battery(), 70)
        file.write_bytes(older)
        state = pathlib.Path(self.args[2], "Game.state.auto")
        left = state.read_bytes()
        self.assertEqual(self.play("run 1\n").returncode, 0)
        self.assertLess(self.battery(), 50)         # this core counts from 0 without a state
        self.assertIn(left, [p.read_bytes() for p in state.parent.glob("Game.state[0-9]*")])

    def test_a_refused_copy_in_memory_blocks_nothing(self):
        """The card did not take a state and the game's own save is newer by now: the copy in
        memory goes to a slot, and this session's state is saved (bird_state_refused)."""
        self.run_bird()
        states = pathlib.Path(self.args[2])
        states.rename(states.with_name("gone"))
        p = self.play("run 50\n")
        self.addCleanup(shutil.rmtree, re.search(r"/run/bird/unsaved-\w{32}", p.stderr)[0])
        self.assertEqual(p.returncode, 74, p.stderr)
        states.with_name("gone").rename(states)
        config = self.config / "system/configs/system.cfg"
        config.write_text("system.autohotkeys=1\nglobal.autosave=0\n")
        self.assertEqual(self.play("run 7\n").returncode, 0)
        self.system("")
        p = self.play("run 5\n")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(f.name for f in states.iterdir() if f.suffix != ".png"), ["Game.state.auto", "Game.state1"], p.stderr)

    def test_a_refused_state_stays(self):
        """It could not go to a slot, so nothing may take its place: not after a restart, and
        ALL SETTINGS would go on without this moment."""
        self.run_bird()
        self.assertEqual(self.play("run 50\n").returncode, 0)
        states = pathlib.Path(self.args[2])
        for i in range(1, 1000):    # no slot is free
            (states / f"Game.state{i}").write_text("")
        auto = states / "Game.state.auto"
        auto.write_bytes(auto.read_bytes()[:100])
        before = auto.read_bytes()
        p = self.play("leave\nrun 5\nreset\nrun 5\n")
        self.assertEqual((p.returncode, auto.read_bytes()), (0, before), p.stderr)
        self.assertNotIn("RetroArch --bird-session", p.stdout)


if __name__ == "__main__":
    unittest.main()
