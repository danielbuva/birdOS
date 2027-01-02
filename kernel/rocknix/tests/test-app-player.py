#!/usr/bin/env python3
"""The small game player (apps/player): which games it takes, with a made-up core that
counts its pictures. tools/system/check-player.py compares it with RetroArch on real cores,
apps/player/guest/run.py watches it on a whole emulated machine."""
import array
import os
import pathlib
import re
import resource
import shutil
import signal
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
#ifdef CARD     /* A saves as a PlayStation does: 64 pieces of 128 bytes of a card that no state holds, one a picture */
static unsigned char card[128 * 1024], save;
static unsigned piece = 64;
#ifdef SLOW_CARD
#define WRITE_PIECE (m.count % 15 == 1)
#else
#define WRITE_PIECE 1
#endif
static retro_input_state_t button;
#else
#define card m.battery
#endif
static retro_video_refresh_t video; static retro_audio_sample_batch_t batch; static retro_input_poll_t look;
static unsigned short picture[160 * 144]; static short sound[1600];
unsigned retro_api_version(void) { return RETRO_API_VERSION; }
#ifdef ASK
#include <assert.h>
void retro_set_environment(retro_environment_t f)
{
    /* Caps can be queried without data. An output pointer is different. */
    assert(f(RETRO_ENVIRONMENT_GET_INPUT_BITMASKS, NULL));
    assert(f(RETRO_ENVIRONMENT_SET_VARIABLE, NULL));
    assert(!f(RETRO_ENVIRONMENT_GET_LANGUAGE, NULL));
    for (unsigned i = 0; i < 100; i++) {
        if (i != RETRO_ENVIRONMENT_SHUTDOWN) f(i, NULL);
        f(i | 0x10000, NULL);
    }
}
#else
void retro_set_environment(retro_environment_t f) { (void)f; }
#endif
void retro_set_video_refresh(retro_video_refresh_t f) { video = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { batch = f; }
void retro_set_input_poll(retro_input_poll_t f) { look = f; }
#ifdef CARD
void retro_set_input_state(retro_input_state_t f) { button = f; }
#else
void retro_set_input_state(retro_input_state_t f) { (void)f; }
#endif
#ifdef FAIL_OPEN
__attribute__((constructor)) static void fail_open(void) { __builtin_trap(); }
#endif
void retro_init(void) {} void retro_deinit(void) {}
void retro_get_system_info(struct retro_system_info *i)
{
#ifdef FAIL_INFO
    __builtin_trap();
#endif
    memset(i, 0, sizeof *i); i->library_name = "Fake"; i->library_version = "1"; i->valid_extensions = "gb";
}
void retro_get_system_av_info(struct retro_system_av_info *a)
{ memset(a, 0, sizeof *a); a->geometry.base_width = a->geometry.max_width = 160; a->geometry.base_height = a->geometry.max_height = 144;
  a->timing.fps = 60; a->timing.sample_rate = 48000; }
void retro_set_controller_port_device(unsigned p, unsigned d) { (void)p; (void)d; }
void retro_reset(void) { m.count = 0; }
#ifdef FAILS
#include <signal.h>
bool retro_load_game(const struct retro_game_info *g)
{ sigset_t held; (void)g; sigemptyset(&held); sigaddset(&held, SIGTERM); sigprocmask(SIG_BLOCK, &held, NULL); FAILS; return true; }
#else
bool retro_load_game(const struct retro_game_info *g) { return g && g->size == 4; }
#endif
void retro_unload_game(void) {}
unsigned retro_get_region(void) { return 0; }
void retro_run(void)
{
#ifdef CHECK_HANDLER
    raise(SIGILL);
#endif
    look();
    m.count++;
    memcpy(m.battery, "BIRD", 4);
    memcpy(m.battery + 8, &m.count, 4);
#ifdef CARD
    if (piece == 64 && button(0, RETRO_DEVICE_JOYPAD, 0, RETRO_DEVICE_ID_JOYPAD_A)) piece = 0, save = card[8192] + 1;
    if (piece < 64 && WRITE_PIECE) memset(card + 8192 + 128 * piece++, save, 128);
#endif
    for (int i = 1; i < 160 * 144 && !picture[160 * 144 - 1]; i++) picture[i] = (unsigned short)(i * 40503u >> 3 & 0x7fff) | 1;
    picture[0] = (unsigned short)m.count;
    video(picture, 160, 144, 320);
    batch(sound, 800);
}
size_t retro_serialize_size(void) { return sizeof m; }
bool retro_serialize(void *p, size_t n) { if (n < sizeof m) return false; memcpy(p, &m, sizeof m); return true; }
bool retro_unserialize(const void *p, size_t n) { if (n < sizeof m) return false; memcpy(&m, p, sizeof m); return true; }
void *retro_get_memory_data(unsigned id) {
#ifdef SLOW_CARD
    if (id == RETRO_MEMORY_RTC) return &m.count;
#endif
    return id == RETRO_MEMORY_SAVE_RAM ? card : NULL;
}
size_t retro_get_memory_size(unsigned id) {
#ifdef SLOW_CARD
    if (id == RETRO_MEMORY_RTC) return sizeof m.count;
#endif
    return id == RETRO_MEMORY_SAVE_RAM ? sizeof card : 0;
}
void retro_cheat_reset(void) {} void retro_cheat_set(unsigned i, bool e, const char *c) { (void)i; (void)e; (void)c; }
"""

# A card that doesn't answer: the first UPSET_TIMES questions about the file UPSET end in EIO.
UPSET = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
static int upset(const char *path)
{
    static int times = -1;
    const char *name = getenv("UPSET"), *leaf = strrchr(path, '/');
    if (times < 0) times = name ? atoi(getenv("UPSET_TIMES")) : 0;
    if (!times || strcmp(leaf ? leaf + 1 : path, name)) return 0;
    times--;
    errno = EIO;
    return 1;
}
#define REAL(name) ((__typeof__(name) *)dlsym(RTLD_NEXT, #name))
int stat(const char *p, struct stat *s) { return upset(p) ? -1 : REAL(stat)(p, s); }
int lstat(const char *p, struct stat *s) { return upset(p) ? -1 : REAL(lstat)(p, s); }
int access(const char *p, int m) { return upset(p) ? -1 : ((int (*)(const char *, int))dlsym(RTLD_NEXT, "access"))(p, m); }
"""


class Player(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="bird-play-"))
        cls.root, cls.cores = cls.tmp / "root", cls.tmp / "cores"
        cls.cores.mkdir()
        (cls.tmp / "core.c").write_text(CORE)
        subprocess.run([CC, "-shared", "-fPIC", "-I", PLAYER, cls.tmp / "core.c", "-o", cls.cores / "gambatte_libretro.so"], check=True)
        (cls.tmp / "upset.c").write_text(UPSET)
        subprocess.run([CC, "-shared", "-fPIC", cls.tmp / "upset.c", "-o", cls.tmp / "upset.so", "-ldl"], check=True)
        (cls.tmp / "retroarch").write_text('#!/bin/sh\necho "RetroArch $*"\n[ -z "$PLAY_SCRIPT" ] || echo "settings $BIRD_ALL_SETTINGS"\n')
        (cls.tmp / "retroarch").chmod(0o755)
        for name, flags in (("bird-play", []), ("test-play", ["-DPLAY_TEST"])):
            subprocess.run([PLAYER / "build.sh", cls.tmp / name, CC, "-O1", "-g", "-DPLAY_GUEST", f'-DPLAY_ROOT="{cls.root}"',
                            f'-DPLAY_OTHER="{cls.tmp}/retroarch"', '-DBIRD_SAVE_RUN="run"',
                            f'-DBIRD_TITLE_ROMS="{cls.tmp}/card/roms/"', *flags], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def setUp(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.tmp / "card", ignore_errors=True)
        shutil.rmtree(self.tmp / "run", ignore_errors=True)
        (self.tmp / "run").mkdir()
        self.config = self.root / "storage/.config"
        self.state = self.root / "storage/bird-data/Bird/state"
        (self.root / "run").mkdir(parents=True)
        self.args = [str(self.tmp / "card" / p) for p in ("roms/GB/Game.gb", "Saves", "States")]
        for folder in (self.config / "system/configs", self.config / "retroarch/config/Fake", self.state,
                       self.root / "storage/remappings/Fake", self.tmp / "card/roms/GB", *self.args[1:]):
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
        for name, text in (("shortcuts", ""), ("clips", ""), ("last-time", "on\n"), ("keep-song", "on")):
            (self.state / name).write_text(text)
            self.assertEqual(self.fit(), name)
            (self.state / name).unlink()
        beside = self.root / "run/bird"     # these sound through the service, beside the game
        beside.mkdir(parents=True)
        for name, why in (("music.now", "music that plays on"), ("pip", "a video window")):
            (beside / name).write_text("paused\n")
            self.assertEqual(self.fit(), why)
            (beside / name).unlink()
        for header, name in (("bird-music.h", '"/music.now"'), ("bird-pip.h", '"/run/bird/pip"')):
            self.assertIn(name, (ROOT / "tools/system" / header).read_text())
        tv = self.root / "sys/module/bird_tv/parameters/sound"
        tv.parent.mkdir(parents=True)
        for text, why in (("1\n", "a TV"), ("0\n", "bird-play plays this")):
            tv.write_text(text)
            self.assertEqual(self.fit(), why)

    def test_a_core_that_fails_at_the_start_leaves_the_game_to_retroarch(self):
        for flag in ("-DFAIL_OPEN", "-DFAIL_INFO", "-DFAILS=*(volatile int *)16 = 1", "-DFAILS=__builtin_trap()",
                     "-DFAILS=extern void abort(void); abort()"):
            p = self.play("", **self.core(flag))
            self.assertEqual((p.returncode, p.stdout),
                             (0, f"RetroArch --bird-session gb gambatte {' '.join(self.args)}\nsettings \n"), p.stderr)
            self.assertIn("the emulator failed at the game's start", p.stderr)
            self.assertFalse([f for d in self.args[1:] for f in pathlib.Path(d).iterdir()])
            self.assertFalse(list((self.tmp / "run").glob("unsaved-*")))

    def test_core_keeps_its_handler(self):
        # A core may handle a signal for its own use after the first frame.
        p = self.play("run 3", **self.core("-DFAILS=signal(SIGILL, SIG_IGN)", "-DCHECK_HANDLER"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("pictures 3 of 3", p.stdout)

    def test_a_start_failure_with_no_log(self):
        def full_log():
            os.dup2(os.open("/dev/full", os.O_WRONLY), 2)
        p = self.play("", before=full_log, **self.core("-DFAILS=raise(SIGSEGV)"))
        self.assertIn("RetroArch --bird-session", p.stdout)
        self.assertFalse(list((self.tmp / "run").glob("unsaved-*")))

    def test_a_choice_counts_for_its_game(self):
        """What somebody chose for one game must not send every game to RetroArch."""
        for name, text, why in (
                ("perf-look", "large PS/Other.chd\nsmall GB/Another.gb\n", None), ("perf-look", "off GB/Game.gb\nlarge *\n", None),
                ("perf-look", "small GB/Game.gb\n", "the performance display"), ("perf-look", "small GB\n", "the performance display"),
                ("perf-look", "large *\n", "the performance display"), ("perf-look", "", None),
                ("picture-look", "shell off *\n", None), ("picture-look", "slate scanlines SNES\n", None),
                ("picture-look", "off grid GB\n", "a screen effect"), ("last-time", "off\n", None), ("keep-song", "", None)):
            with self.subTest(name + ": " + text):
                (self.state / name).write_text(text)
                self.assertEqual(self.fit(), why or "bird-play plays this")
                (self.state / name).unlink()

    def test_the_same_rows_as_retroarch(self):
        """A row that is added to one in-game menu belongs in the other, or here with a reason."""
        def rows(file):
            text = (ROOT / file).read_text()
            return re.findall(r'menu_row\(m, "(\w+)", "([^"]+)"', text)
        theirs = rows("tools/system/bird-menu.h")
        ours = rows("apps/player/bird-play.c")
        self.assertGreater(len(ours), 6)
        # "song" shows only with the word in keep-song, and then RetroArch plays. "pip", the
        # video window (docs/PIP.md), is drawn by RetroArch and not yet by the small player.
        only_there = {"song", "pip"}
        self.assertEqual(ours, [r for r in theirs if r[0] not in only_there])

    def shot(self, script, *names):
        files = [self.tmp / f"shot-{n}" for n in names]
        p = self.play("run 3\n" + script.format(*files))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("? ", p.stdout)
        pictures = [array.array("I", f.read_bytes()) for f in files]
        for f in files:
            f.unlink()
        return pictures

    def expected(self, percent=100, right=0, up=0):
        """The picture as GL draws it: 10:9 on 720 x 480, larger by percent, moved in quarters of what hangs over."""
        w, h = 533 * percent // 100, 480 * percent // 100
        left = (720 - 533) // 2 + int((533 - w) / 2) - right * (max(0, w - 720) // 2) // 4
        top = int((480 - h) / 2) + up * ((h - 480) // 2) // 4
        out = array.array("I", bytes(720 * 480 * 4))
        for y in range(480):
            for x in range(max(0, left), min(720, left + w)):
                i = (2 * (y - top) + 1) * 144 // (2 * h) * 160 + (2 * (x - left) + 1) * 160 // (2 * w)
                c = 3 if not i else (i * 40503 & 0xffffffff) >> 3 & 0x7fff | 1
                r, g, b = c >> 10 & 31, c >> 5 & 31, c & 31
                out[y * 720 + x] = (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (b << 3 | b >> 2)
        return out

    def test_zoom(self):
        a, b, c, d, e = self.shot("shot {0}\nzoom next\nshot {1}\nzoom next\nzoom right\nzoom up\nzoom up\nshot {2}\n"
                                  "zoom left\nzoom left\nzoom left\nzoom left\nzoom left\nzoom left\nshot {3}\nzoom next\nshot {4}\n", *"abcde")
        self.assertEqual(a, self.expected())
        self.assertEqual(b, self.expected(150))
        self.assertEqual(c, self.expected(200, 1, 2))
        self.assertEqual(d, self.expected(200, -4, 2))
        self.assertEqual(e, a)

    def test_a_bezel_lies_beside_the_picture(self):
        plain, _ = self.shot("shot {0}\nshot {1}\n", "a", "b")
        (self.state / "picture-look").write_text("shell off GB\n")
        first, second, zoomed, back = self.shot("shot {0}\nshot {1}\nzoom next\nshot {2}\nzoom next\nzoom next\nshot {3}\n", *"abcd")
        self.assertEqual(first, second)
        self.assertEqual(first, back)
        self.assertEqual(zoomed, self.expected(150))
        left, right = (720 - 533) // 2, (720 - 533) // 2 + 533
        for y in range(7, 480, 7):      # the first one holds the core's count
            row = slice(y * 720 + left, y * 720 + right)
            self.assertEqual(first[row], plain[row], y)
        self.assertEqual(set(plain[240 * 720:240 * 720 + left]), {0})
        self.assertEqual(first[240 * 720 + 5], 0x556655)        # the Game Boy's colour
        self.assertEqual(first[240 * 720 + left - 3], 0x111111)                                     # the dark edge
        self.assertEqual((first[5], first[479 * 720 + 5]), (0, 0))      # messages stay readable

    def test_something_is_plugged_in(self):
        """A TV, a pad or a headset during a game: RetroArch goes on from this moment, without its menu."""
        tv = self.root / "sys/module/bird_tv/parameters/sound"
        tv.parent.mkdir(parents=True)
        tv.write_text("0\n")
        p = self.play("run 5\nplug\nrun 5\nleave\n")
        self.assertIn("RetroArch --bird-session", p.stdout)     # by "leave"
        self.assertIn("settings 1", p.stdout)
        self.assertEqual(self.battery(), 10)
        # It comes while the game runs, so the file changes after the start: the script waits for it.
        fifo = self.tmp / "steps"
        fifo.unlink(missing_ok=True)
        os.mkfifo(fifo)
        env = {**self.env, "PLAY_SCRIPT": str(fifo), "INVOCATION_ID": uuid.uuid4().hex}
        game = subprocess.Popen([self.tmp / "test-play", "--bird-session", "gb", "gambatte", *self.args], env=env,
                                cwd=self.tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        with open(fifo, "w") as script:
            tv.write_text("1\n")
            script.write("run 5\nplug\nrun 5\nrun 100\n")
        out, err = game.communicate(timeout=60)
        fifo.unlink()
        self.assertIn("a TV", err)
        self.assertIn("RetroArch --bird-session", out)
        self.assertIn("settings \n", out)
        self.assertEqual(self.battery(), 15)

    def play(self, script, writer=False, tool="test-play", before=None, **more):
        file = self.tmp / "steps"
        file.write_text(script)
        env = {**self.env, "PLAY_SCRIPT": str(file), "INVOCATION_ID": uuid.uuid4().hex, **more}
        if writer:
            env["BIRD_SAVE_WRITER"] = "1"
        return subprocess.run([self.tmp / tool, "--bird-session", "gb", "gambatte", *self.args], env=env,
                              cwd=self.tmp, capture_output=True, text=True, timeout=60, preexec_fn=before)

    def core(self, *flags):
        cores = self.root / "cores"
        cores.mkdir(exist_ok=True)
        subprocess.run([CC, "-shared", "-fPIC", *flags, "-I", PLAYER, self.tmp / "core.c",
                        "-o", cores / "gambatte_libretro.so"], check=True)
        return {"BIRD_PROVIDER_DIR": str(cores)}

    def test_empty_environment_requests(self):
        p = self.play("run 3\n", **self.core("-DASK"))
        self.assertEqual((p.returncode, self.battery()), (0, 3), p.stderr)
        self.assertNotIn("RetroArch", p.stdout + p.stderr)

    def test_menu_comes_first(self):
        """A button that was held when Menu went down is the game's (docs/GAME_MENU.md#buttons-in-a-game)."""
        source = self.tmp / "order.c"
        source.write_text("""
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#define PLAY_CORE_H     /* the core isn't needed */
#include "play-libretro.h"
#include "play-pad.h"
static int to;
static unsigned press(int code, int value)
{
    struct input_event e[2] = { { .type = EV_KEY, .code = (unsigned short)code, .value = value }, { .type = EV_SYN } };
    assert(write(to, e, sizeof(e)) == sizeof(e));
    pad_poll();
    return pad.menu ? pad.pressed : 0;
}
int main(void)
{
    static const int codes[] = { 310, 311, 313, 315 };      /* L1 loads, R1 saves, R2 is faster, Start leaves */
    int ends[2];
    assert(!pipe2(ends, O_NONBLOCK));
    pad.fd = ends[0], to = ends[1];
    for (unsigned i = 0; i < 4; i++) {
        assert(!press(codes[i], 1) && !press(316, 1) && !press(codes[i], 2));
        assert(!press(304, 1) || pad.pressed == BIT(B));    /* another button moves meanwhile */
        pad.pressed = 0;
        assert(!press(304, 0) && !press(codes[i], 0));
        assert(press(codes[i], 1) && !(pad.pressed & BIT(B)));
        pad.pressed = 0;
        assert(!press(codes[i], 0) && !press(316, 0));
    }
    /* The left stick is a second D-pad until a game reads it as a stick (docs/TILT.md). */
    pad.stick = true;
    pad.low[0] = -100, pad.high[0] = 100, pad.axis[0] = 90;
    assert(pad_input(0, RETRO_DEVICE_JOYPAD, 0, RETRO_DEVICE_ID_JOYPAD_RIGHT));
    assert(pad_input(0, RETRO_DEVICE_ANALOG, 0, 0) > 20000);
    assert(!pad_input(0, RETRO_DEVICE_JOYPAD, 0, RETRO_DEVICE_ID_JOYPAD_RIGHT));
    puts("ok");
}
""")
        subprocess.run([CC, "-O1", "-D_GNU_SOURCE", f"-I{PLAYER}", source, "-o", self.tmp / "order"], check=True)
        self.assertEqual(subprocess.check_output([self.tmp / "order"], text=True), "ok\n")

    def test_sound_during_standby_and_the_menu(self):
        def alarm(message):
            p = self.play("alarm\n")
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn(message, p.stdout)
        alarm("alarm in menu")
        lease = self.root / "run/bird/standby.scope"
        lease.parent.mkdir(exist_ok=True)
        lease.touch()
        alarm("chip unavailable")
        lease.unlink()
        lock = self.root / "run/bird-player.sound"
        lock.unlink()
        lock.mkdir()
        alarm("chip unavailable")

    def test_sound_service(self):
        """A fallback sees the same ready socket as PID 1, including a late start."""
        table = (ROOT / "tools/system/bird-init.h").read_text()
        audio = table.split('.name = "pipewire"', 1)[1].split("},\n", 1)[0]
        ready = audio.split('.ready_path = "', 1)[1].split('"', 1)[0]
        player = (PLAYER / "bird-play.c").read_text()
        wait = player[player.index("static void sound_service("):player.index("static int other(")]
        source = self.tmp / "sound-ready.c"
        source.write_text(r"""
#include <assert.h>
#include <string.h>
#include <unistd.h>
static int ended, attempts, waits, after;
static int available(const char *name, int mode)
{
    assert(mode == F_OK);
    attempts++;
    return strcmp(name, EXPECTED) || waits < after;
}
static int pause_for(unsigned usec)
{
    assert(usec == 20000 && ++waits <= 150);
    return 0;
}
#define access available
#define usleep pause_for
""" + wait + r"""
int main(void)
{
    sound_service();
    assert(attempts == 1 && !waits);
    after = 5;
    sound_service();
    assert(waits == 5 && attempts == 7);
    waits = 0;
    after = 1000;
    sound_service();
    assert(waits == 150);
    waits = 0;
    ended = 1;
    sound_service();
    assert(!waits);
}
""")
        exe = self.tmp / "sound-ready"
        subprocess.run([CC, "-O1", "-Wall", "-Werror", f'-DEXPECTED="{ready}"', source, "-o", exe], check=True)
        subprocess.run([exe], check=True, timeout=2)

    def test_becomes_retroarch(self):
        """What it can't do goes to RetroArch with the same words, and nothing was written."""
        self.system("global.rewind=1\n")
        p = self.play("")
        self.assertEqual((p.returncode, p.stdout), (0, f"RetroArch --bird-session gb gambatte {' '.join(self.args)}\nsettings \n"), p.stderr)
        self.system("")
        p = self.play("", tool="bird-play")     # no such display here
        self.assertIn("this display", p.stderr)
        self.assertEqual(p.stdout, f"RetroArch --bird-session gb gambatte {' '.join(self.args)}\nsettings \n")
        self.assertFalse([f for d in self.args[1:] for f in pathlib.Path(d).iterdir()])

    def test_goes_on(self):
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

    def test_a_cut_battery_save_stays_beside_the_new_one(self):
        """Shorter than the cartridge's memory: the game got only this part of it."""
        saves = pathlib.Path(self.args[1])
        self.assertEqual(self.play("run 50\n").returncode, 0)
        cut = (saves / "Game.srm").read_bytes()[:512]
        (saves / "Game.srm").write_bytes(cut)
        self.assertEqual(self.play("run 5\n").returncode, 0)
        self.assertEqual((saves / "Game.srm").stat().st_size, 8192)
        self.assertEqual([f.read_bytes() for f in saves.glob("Game.srm.bird-*")], [cut])

    def test_the_battery_file_holds_whole_saves(self):
        """A game that takes a second for its save: wherever the ten seconds end in it and
        whenever the power goes, the save before it or the new one is on the card."""
        card = self.root / "card-cores"
        card.mkdir()
        subprocess.run([CC, "-shared", "-fPIC", "-DCARD", "-I", PLAYER, self.tmp / "core.c",
                        "-o", card / "gambatte_libretro.so"], check=True)
        file = pathlib.Path(self.args[1], "Game.srm")
        first = "run 1 0x100\nrun 99\n"       # A, and it is through

        def after(script):
            p = self.play(script + "cut\n", BIRD_PROVIDER_DIR=str(card))
            self.assertEqual(p.returncode, 9, p.stderr)
            data = file.read_bytes()
            self.assertEqual(len(data), 128 * 1024)
            return set(data[8192:16384])
        self.assertEqual(self.play(first, BIRD_PROVIDER_DIR=str(card)).returncode, 0)
        whole, state = file.read_bytes(), pathlib.Path(self.args[2], "Game.state.auto").read_bytes()
        for at in (1, 24, 63):
            for later, expected in ((0, {1}), (59, {1}), (190, {2})):
                with self.subTest(at=at, later=later):
                    file.write_bytes(whole)
                    pathlib.Path(self.args[2], "Game.state.auto").write_bytes(state)
                    self.assertEqual(after(f"run 1 0x100\nrun {at - 1}\ntick\nrun {later}\n"), expected)
        # Left in the middle of it: this moment, as always.
        self.assertEqual(self.play("run 1 0x100\nrun 23\ntick\nrun 6\n", BIRD_PROVIDER_DIR=str(card)).returncode, 0)
        self.assertEqual(set(file.read_bytes()[8192:16384]), {2, 3})

    def test_menu_preserves_both_sides_of_a_battery_save(self):
        file = pathlib.Path(self.args[1], "Game.srm")
        self.assertEqual(self.play("run 20\n").returncode, 0)
        before = file.read_bytes()
        for script, count in (("run 10\npause 7", 20), ("run 10\ntick\nrun 1\npause 8", 31),
                              ("run 10\npause 29", 30)):
            with self.subTest(script=script):
                file.write_bytes(before)
                self.assertEqual(self.play(script + "\ncut\n").returncode, 9)
                self.assertEqual(self.battery(), count)
                self.assertEqual(list(file.parent.glob("Game.srm.before-*")), [])
                self.assertEqual([f.read_bytes() for f in file.parent.glob("Game.srm.paused-*")],
                                 [before] if count != 20 else [])

    def test_menu_retry_after_play(self):
        saves = pathlib.Path(self.args[1])
        self.assertEqual(self.play("run 20\n").returncode, 0)
        # No place can take a copy. Leave the primary untouched until play confirms the save.
        for i in (1, 2):
            (saves / f"Game.srm.paused-{i}").mkdir()
        self.assertEqual(self.play("run 10\npause 19\nrun 1\ntick\ncut\n").returncode, 9)
        self.assertEqual(self.battery(), 20)
        self.assertEqual(self.play("run 10\npause 19\nrun 70\nbattery\ncut\n").returncode, 9)
        self.assertEqual(self.battery(), 100)

    def test_a_slow_save_with_a_running_clock(self):
        """The clock changes on every picture. Its writes cannot rush a different file."""
        card = self.root / "slow-card"
        card.mkdir()
        subprocess.run([CC, "-shared", "-fPIC", "-DCARD", "-DSLOW_CARD", "-I", PLAYER, self.tmp / "core.c",
                        "-o", card / "gambatte_libretro.so"], check=True)
        save = pathlib.Path(self.args[1], "Game.srm")
        clock = save.with_suffix(".rtc")
        for pictures, expected in ((480, 1), (800, 1), (1080, 2)):
            with self.subTest(pictures=pictures):
                save.write_bytes(b"\1" * (128 * 1024))
                clock.unlink(missing_ok=True)
                # This core can run hundreds of pictures before the writer gets its first turn.
                result = self.play(f"run 1 0x100\ntick\nrun 480\nwritten\nrun {pictures - 480}\ncut\n",
                                   BIRD_PROVIDER_DIR=str(card))
                self.assertEqual(result.returncode, 9, result.stderr)
                self.assertEqual(set(save.read_bytes()[8192:16384]), {expected})
                self.assertEqual(int.from_bytes(clock.read_bytes(), "little"), 481 if pictures < 1020 else 1021)

    def test_a_game_that_never_stops_writing_is_saved(self):
        """This core counts in its battery file. Nothing is written by leaving here: the power goes."""
        for more, count in ((0, 0), (479, 0), (480, 490), (600, 490)):
            with self.subTest(more):
                shutil.rmtree(self.args[1]), pathlib.Path(self.args[1]).mkdir()
                self.assertEqual(self.play(f"run 10\ntick\nrun {more}\ncut\n").returncode, 9)
                self.assertEqual(self.battery() if count else os.listdir(self.args[1]), count or [])
        # Ten seconds after the first look, not after the write.
        self.assertEqual(self.play("run 10\ntick\nrun 600\ntick\nrun 480\ncut\n").returncode, 9)
        self.assertEqual(self.battery(), 1090)

    def test_a_refused_battery_save_is_told(self):
        """Once, however often it is tried, and once more when the card has it."""
        word = self.root / "storage/bird-data/Bird/dev/small-player"
        word.parent.mkdir(parents=True)
        word.write_text("log")
        saves = self.args[1]
        no, yes = "The card didn't store this game's save. Trying again.", "This game's save is on the card now."
        p = self.play(f"run 5\nrename {saves} {saves}.gone\n" + "battery\nrun 60\n" * 3 +
                      f"rename {saves}.gone {saves}\nbattery\nrun 60\nbattery\ncut\n")
        self.assertNotIn("? ", p.stdout)
        self.assertEqual(re.findall(r"said: (.*)", p.stderr), [no, yes], p.stderr)
        self.assertEqual(re.findall(r"\[SRAM\] (.*)", p.stderr), [no, yes], p.stderr)
        self.assertEqual(self.battery(), 245)
        self.assertNotIn("said:", self.play("run 5\nbattery\nrun 5\nbattery\n").stderr)

    def test_a_refused_load_keeps_the_battery_retry(self):
        """The slot cannot replace what is still only in the game. The game need not save again."""
        saves = self.args[1]
        run = self.play(f"run 5\nsave\nrun 8\nrename {saves} {saves}.gone\nbattery\nload\n"
                        f"rename {saves}.gone {saves}\nbattery\ncut\n")
        self.assertEqual(run.returncode, 9, run.stderr)
        self.assertNotIn("? ", run.stdout)
        self.assertEqual(self.battery(), 13)

    def test_an_older_slot_leaves_the_newer_battery_file(self):
        """Until the game itself saves, on the card is what it saved last (bird-pair.h, BIRD_HELD)."""
        self.assertEqual(self.play("run 50\nsave\nrun 20\nload\nbattery\n").returncode, 0)
        self.assertEqual(self.battery(), 70)
        self.assertEqual(self.play("battery\n").returncode, 0)     # resumed at 50
        self.assertEqual(self.battery(), 70)
        self.assertEqual(self.play("run 1\nbattery\n").returncode, 0)
        self.assertEqual(self.battery(), 51)

    def test_undo_load_in_a_later_session(self):
        """The same files as RetroArch's (bird-kept.h), so either program can go back."""
        saves, states = map(pathlib.Path, self.args[1:])
        self.assertEqual(self.play("run 50\nsave\nrun 20\n").returncode, 0)
        self.assertEqual(self.play("load\nrun 5\n").returncode, 0)
        self.assertEqual(self.battery(), 55)
        self.assertEqual([f.read_bytes()[8] for f in saves.glob("Game.srm.before-*")], [70])
        before = (states / "Game.state.unload").read_bytes()
        self.assertEqual(self.play("run 1\nunload\nrun 2\n").returncode, 0)
        self.assertEqual(self.battery(), 72)
        self.assertNotEqual((states / "Game.state.unload").read_bytes(), before)
        self.assertEqual(self.play("unload\nrun 1\nunload\n").returncode, 0)       # there and back
        self.assertEqual(self.battery(), 72)

    def test_an_earlier_save_of_the_game(self):
        self.assertEqual(self.play("run 50\nsave\nrun 20\n").returncode, 0)
        p = self.play("load\nrun 5\nbattery\ngames\ngames 1\nbattery\n")
        self.assertEqual((p.returncode, self.battery()), (0, 70), p.stderr)
        self.assertRegex(p.stdout, r"games [12]\n")
        self.assertEqual(self.play("unload\nrun 1\n").returncode, 0)
        self.assertEqual(self.battery(), 56)

    def test_a_start_at_the_title_screen(self):
        states = pathlib.Path(self.args[2])
        point, left = states / "Game.state.auto", states / "Game.state.left"
        (self.config / "system/configs/system.cfg").write_text("system.autohotkeys=1\nglobal.autosave=1\n")
        self.assertEqual(self.play("run 50\n").returncode, 0)
        older = point.read_bytes()
        (self.state / "play-choices").write_text("system:GB\t-\t-\t-\ttitle\n")
        p = self.play("run 7\n")
        self.assertEqual((p.returncode, self.battery()), (0, 7), p.stderr)      # this core counts from 0 without a state
        self.assertEqual(left.read_bytes(), older)
        self.assertEqual([f.read_bytes()[8] for f in pathlib.Path(self.args[1]).glob("Game.srm.was-*")], [50])
        self.assertEqual(self.play("run 1\nlast\nrun 3\n").returncode, 0)      # where the last session was
        self.assertEqual(self.battery(), 10)
        (self.state / "play-choices").write_text(f"system:GB\t-\t-\t-\ttitle\n{self.args[0]}\t-\t-\t-\tresume\n")
        self.assertEqual(self.play("run 5\n").returncode, 0)
        self.assertEqual(self.battery(), 15)

    def test_a_card_that_does_not_answer_is_no_first_run(self):
        """A battery file or a state that can't be looked up once was taken for none, and the
        end of the game put an empty one in its place."""
        states = pathlib.Path(self.args[2])
        for times in (1, 2, 3):
            with self.subTest(times=times):
                self.system("")
                (self.config / "system/configs/system.cfg").write_text("system.autohotkeys=1\nglobal.autosave=0\n")
                self.assertEqual(self.play("run 50\n").returncode, 0)
                saves = pathlib.Path(self.args[1])
                self.assertEqual(self.play("battery\n", LD_PRELOAD=str(self.tmp / "upset.so"), UPSET="Game.srm",
                                           UPSET_TIMES=str(times)).returncode, 0)
                kept = [f.read_bytes()[8:12] for f in saves.glob("Game.srm*")]
                self.assertIn((50).to_bytes(4, "little"), kept)
                shutil.rmtree(saves), saves.mkdir()
                self.system("")
                self.assertEqual(self.play("run 50\n").returncode, 0)
                left = (states / "Game.state.auto").read_bytes()
                p = self.play("run 7\n", LD_PRELOAD=str(self.tmp / "upset.so"), UPSET="Game.state.auto", UPSET_TIMES=str(times))
                self.assertIn(p.returncode, (0, 74), p.stderr)      # 74: the new one waits in memory
                gone_on = b"".join(f.read_bytes() for f in saves.glob("Game.srm"))[8:12] == (57).to_bytes(4, "little")
                self.assertTrue(gone_on or left in [f.read_bytes() for f in states.iterdir()], sorted(os.listdir(states)))
                shutil.rmtree(states), states.mkdir()
                shutil.rmtree(self.tmp / "run"), (self.tmp / "run").mkdir()

    def test_each_new_state_gets_a_free_place(self):
        """Looking at an older one in LOAD STATE says nothing about where the next one goes."""
        (self.config / "system/configs/system.cfg").write_text(
            "system.autohotkeys=1\nglobal.autosave=0\nglobal.incrementalsavestates=1\nglobal.maxincrementalsaves=3\n")
        states = pathlib.Path(self.args[2])
        def places():
            return sorted(f.name for f in states.iterdir() if f.suffix not in (".png", ".unload"))
        self.assertEqual(self.play("run 1\nsave\nrun 1\nsave\nrun 1\nsave\nrun 1\n").returncode, 0)
        self.assertEqual(places(), ["Game.state", "Game.state1", "Game.state2"])
        older = (states / "Game.state1").read_bytes()
        self.assertEqual(self.play("run 1\nslot 0\nload\nsave\nrun 1\nslot 1\nsave\n").returncode, 0)
        self.assertEqual(places(), ["Game.state", "Game.state2", "Game.state3"])
        self.assertNotIn(older, [f.read_bytes() for f in states.iterdir()])     # it was the oldest by then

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
        states = pathlib.Path(self.args[2])
        states.rename(states.with_name("gone"))
        p = self.play("run 50\n")
        self.addCleanup(shutil.rmtree, self.tmp / re.search(r"run/unsaved-\w{32}", p.stderr)[0])
        self.assertEqual(p.returncode, 74, p.stderr)
        states.with_name("gone").rename(states)
        config = self.config / "system/configs/system.cfg"
        config.write_text("system.autohotkeys=1\nglobal.autosave=0\n")
        self.assertEqual(self.play("run 7\n").returncode, 0)
        self.system("")
        p = self.play("run 5\n")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(f.name for f in states.iterdir() if f.suffix != ".png"), ["Game.state.auto", "Game.state1"], p.stderr)

    def test_a_full_card_ends_no_game(self):
        """ALL SETTINGS, PERFORMANCE and what is plugged in close the game to go on in RetroArch.
        When the card takes no state, the game stays where it is and says so."""
        def full():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (200 * 1024,) * 2)    # small files still go
        for word in ("leave", "over"):
            with self.subTest(word):
                shutil.rmtree(self.args[1]), shutil.rmtree(self.args[2])
                pathlib.Path(self.args[1]).mkdir(), pathlib.Path(self.args[2]).mkdir()
                p = self.play(f"run 5\n{word}\nrun 5\n", before=full)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertNotIn("RetroArch --bird-session", p.stdout)
                self.assertEqual(self.battery(), 10)    # it went on, and its end was saved
                p = self.play(f"run 5\n{word}\nrun 5\n")
                self.assertIn("RetroArch --bird-session", p.stdout)
                self.assertEqual(self.battery(), 15)
                self.assertEqual([f for f in os.listdir(self.args[2]) if "try" in f or "bird-save" in f], [])

    def test_a_refused_state_stays(self):
        """It could not go to a slot, so nothing may take its place: not after a restart, and
        ALL SETTINGS would go on without this moment."""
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
