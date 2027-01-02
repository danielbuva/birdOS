#!/usr/bin/env python3
"""The save-and-run-again check, the authored cartridges and the frame cost table."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53"))
import frame_roms


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    out = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(out)
    return out


continuity = module(ROOT / "tools/system/check-continuity.py")
runahead = module(ROOT / "tools/system/check-runahead.py")
cost = module(ROOT / "tools/a53/frame-cost.py")

# Only what the probe uses. The build takes the pinned frontend's real header.
LIBRETRO = r"""
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <limits.h>
#define RETRO_API_VERSION 1
enum { RETRO_AV_ENABLE_VIDEO = 1, RETRO_AV_ENABLE_AUDIO = 2, RETRO_AV_ENABLE_FAST_SAVESTATES = 4,
       RETRO_DEVICE_MASK = 255, RETRO_DEVICE_JOYPAD = 1, RETRO_DEVICE_ID_JOYPAD_A = 8,
       RETRO_DEVICE_ID_JOYPAD_MASK = 256, RETRO_MEMORY_SAVE_RAM = 0, RETRO_MEMORY_SYSTEM_RAM = 2,
       RETRO_SAVESTATE_CONTEXT_NORMAL = 0, RETRO_SAVESTATE_CONTEXT_RUNAHEAD_SAME_INSTANCE = 1,
       RETRO_ENVIRONMENT_GET_CAN_DUPE = 3, RETRO_ENVIRONMENT_SHUTDOWN = 7,
       RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY = 9,
       RETRO_ENVIRONMENT_SET_PIXEL_FORMAT = 10, RETRO_ENVIRONMENT_GET_VARIABLE = 15,
       RETRO_ENVIRONMENT_SET_VARIABLES = 16, RETRO_ENVIRONMENT_SET_FRAME_TIME_CALLBACK = 21,
       RETRO_ENVIRONMENT_GET_LOG_INTERFACE = 27, RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY = 31,
       RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE = 65583, RETRO_ENVIRONMENT_GET_INPUT_BITMASKS = 65587,
       RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT = 65608 };
#define RETRO_HW_FRAME_BUFFER_VALID ((void *)-1)
enum retro_pixel_format { RETRO_PIXEL_FORMAT_0RGB1555, RETRO_PIXEL_FORMAT_XRGB8888, RETRO_PIXEL_FORMAT_RGB565 };
enum retro_log_level { RETRO_LOG_DEBUG, RETRO_LOG_INFO, RETRO_LOG_WARN, RETRO_LOG_ERROR };
struct retro_variable { const char *key, *value; };
struct retro_frame_time_callback { void (*callback)(int64_t); int64_t reference; };
struct retro_log_callback { void (*log)(enum retro_log_level, const char *, ...); };
struct retro_game_info { const char *path; const void *data; size_t size; const char *meta; };
struct retro_system_info { const char *library_name, *library_version, *valid_extensions; bool need_fullpath, block_extract; };
struct retro_system_av_info {
    struct { unsigned base_width, base_height, max_width, max_height; float aspect_ratio; } geometry;
    struct { double fps, sample_rate; } timing;
};
typedef bool (*retro_environment_t)(unsigned, void *);
typedef void (*retro_video_refresh_t)(const void *, unsigned, unsigned, size_t);
typedef void (*retro_audio_sample_t)(int16_t, int16_t);
typedef size_t (*retro_audio_sample_batch_t)(const int16_t *, size_t);
typedef void (*retro_input_poll_t)(void);
typedef int16_t (*retro_input_state_t)(unsigned, unsigned, unsigned, unsigned);
unsigned retro_api_version(void);
void retro_set_environment(retro_environment_t);
void retro_set_video_refresh(retro_video_refresh_t);
void retro_set_audio_sample(retro_audio_sample_t);
void retro_set_audio_sample_batch(retro_audio_sample_batch_t);
void retro_set_input_poll(retro_input_poll_t);
void retro_set_input_state(retro_input_state_t);
void retro_set_controller_port_device(unsigned, unsigned);
void retro_get_system_info(struct retro_system_info *);
void retro_get_system_av_info(struct retro_system_av_info *);
void retro_init(void);
void retro_deinit(void);
void retro_reset(void);
void retro_run(void);
bool retro_load_game(const struct retro_game_info *);
void retro_unload_game(void);
size_t retro_serialize_size(void);
bool retro_serialize(void *, size_t);
bool retro_unserialize(const void *, size_t);
void *retro_get_memory_data(unsigned);
size_t retro_get_memory_size(unsigned);
"""

# A machine whose every frame depends on all buttons so far. BROKEN leaves one part
# of it out of the state: 1 sound, 2 battery, 3 a frame counter that shows later.
CORE = r"""
#include <libretro.h>
#include <string.h>
static struct { uint32_t ram[16], count; uint16_t frame; } m;
static uint32_t sound, battery, hidden;
static retro_video_refresh_t video; static retro_audio_sample_batch_t audio;
static retro_input_poll_t poll; static retro_input_state_t state;
void retro_set_environment(retro_environment_t e) { (void)e; }
void retro_set_video_refresh(retro_video_refresh_t f) { video = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { audio = f; }
void retro_set_input_poll(retro_input_poll_t f) { poll = f; }
void retro_set_input_state(retro_input_state_t f) { state = f; }
unsigned retro_api_version(void) { return RETRO_API_VERSION; }
void retro_get_system_info(struct retro_system_info *i) {
    i->library_name = "fake"; i->library_version = "1"; i->valid_extensions = "bin";
}
void retro_get_system_av_info(struct retro_system_av_info *i) { i->timing.fps = 60; }
void retro_init(void) {}
void retro_deinit(void) {}
void retro_unload_game(void) {}
bool retro_load_game(const struct retro_game_info *g) { return g->size > 0; }
void retro_run(void) {
    uint32_t keys = 0, line[64];
    int16_t pairs[32];
    poll();
    for (int i = 0; i < 12; ++i) keys |= (uint32_t)!!state(0, RETRO_DEVICE_JOYPAD, 0, i) << i;
    ++m.count; ++hidden; ++battery;
    m.ram[0] = m.ram[0] * 31 + keys + 1;
#if BROKEN == 3
    if (m.count > 200) m.ram[0] += hidden;
#endif
    for (int i = 0; i < 64; ++i) line[i] = m.ram[0] * (i + 1);
    for (int i = 0; i < 32; ++i) pairs[i] = sound = sound * 5 + m.ram[0] + i;
    video(line, 64, 1, sizeof(line));
    audio(pairs, 16);
}
size_t retro_serialize_size(void) {
#if VARIABLE_SIZE
    // Capacity settles only after the first normal frame.
    return sizeof(m) + 8 + (m.count ? 0 : 4);
#else
    return sizeof(m) + 8;
#endif
}
bool retro_serialize(void *to, size_t n) {
#if VARIABLE_SIZE
    if (n != retro_serialize_size()) return false;
#endif
    memcpy(to, &m, sizeof(m));
    memset((char *)to + sizeof(m), 0, 8);
#if BROKEN != 1
    memcpy((char *)to + sizeof(m), &sound, 4);
#endif
#if BROKEN != 2
    memcpy((char *)to + sizeof(m) + 4, &battery, 4);
#endif
    return n >= sizeof(m) + 8;
}
bool retro_unserialize(const void *from, size_t n) {
    memcpy(&m, from, sizeof(m));
#if BROKEN != 1
    memcpy(&sound, (const char *)from + sizeof(m), 4);
#endif
#if BROKEN != 2
    memcpy(&battery, (const char *)from + sizeof(m) + 4, 4);
#endif
    return n >= sizeof(m) + 8;
}
void *retro_get_memory_data(unsigned id) { return id == RETRO_MEMORY_SAVE_RAM ? (void *)&battery : id == RETRO_MEMORY_SYSTEM_RAM ? (void *)m.ram : 0; }
size_t retro_get_memory_size(unsigned id) { return id == RETRO_MEMORY_SAVE_RAM ? 4 : id == RETRO_MEMORY_SYSTEM_RAM ? sizeof(m.ram) : 0; }
"""


class Runahead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder)
        (cls.folder / "libretro.h").write_text(LIBRETRO)
        (cls.folder / "core.c").write_text(CORE)
        (cls.folder / "game.bin").write_bytes(b"authored")
        build = ["cc", "-std=c11", "-O1", "-Wall", "-Werror", "-Wno-unused-function", "-I", cls.folder]
        subprocess.run([*build, "-I", ROOT / "tools/a53", ROOT / "tools/system/check-runahead.c",
                        "-o", cls.folder / "probe", "-ldl"], check=True)
        subprocess.run([*build, ROOT / "tools/a53/core-observe.c",
                        "-o", cls.folder / "observer", "-ldl"], check=True)
        marker_flags = ["-fno-pie", "-no-pie"] if sys.platform == "linux" else []
        subprocess.run([*build, "-DBIRD_CORE_FRAME_DISPATCH", *marker_flags,
                        ROOT / "tools/a53/core-observe.c",
                        "-o", cls.folder / "observer-dispatch", "-ldl"], check=True)
        for broken in range(4):
            subprocess.run([*build, "-shared", "-fPIC", f"-DBROKEN={broken}", cls.folder / "core.c",
                            "-o", cls.folder / f"fake{broken}.so"], check=True)
        subprocess.run([*build, "-shared", "-fPIC", "-DVARIABLE_SIZE=1", cls.folder / "core.c",
                        "-o", cls.folder / "variable.so"], check=True)

    def check(self, broken, *more):
        out = io.StringIO()
        with redirect_stdout(out):
            status = runahead.main([str(self.folder / f"fake{broken}.so"), "--rom", str(self.folder / "game.bin"),
                                    "--keys", "0xfff", "--frames", "300", "--warm", "5", "--state-every", "10",
                                    "--json", *more, "--", str(self.folder / "probe")])
        return status, {(r := json.loads(line))["mode"]: r for line in out.getvalue().splitlines()}

    def different(self, broken):
        status, rows = self.check(broken)
        self.assertEqual(set(rows), set(runahead.MODES))
        return status, {m: {k for k in runahead.KINDS if r[k]["different"]} for m, r in rows.items()}

    def test_gba_restore_is_checked_without_permitting_run_ahead(self):
        system = ROOT / "tools/system"
        recipe = (system / "cores.sh").read_text()
        self.assertEqual(runahead.differences("mgba", "ahead"), ("battery",))
        for mode in ("plain", "restore", "preempt"):
            self.assertEqual(runahead.differences("mgba", mode), ())
        self.assertIn('recipe_patch "$recipe/mgba-rest.patch" -p1 --fuzz=0', recipe)
        self.assertIn('if [[ $core = mgba ]] || grep', recipe)
        self.assertIn('check-runahead.py --frames 1000 "$dest/${core}_libretro.so"', recipe)
        self.assertNotIn('"mgba"', (system / "bird-exact.patch").read_text())

    def test_allocator_observer_preserves_ordinary_replay(self):
        libc, version = platform.libc_ver()
        if sys.platform != "linux" or libc != "glibc" or tuple(map(int, version.split(".")[:2])) < (2, 33):
            self.skipTest("allocator observer needs glibc 2.33 or later")
        observer = self.folder / "observer-allocator"
        subprocess.run(["cc", "-std=c11", "-O1", "-Wall", "-Werror", "-Wno-unused-function",
                        "-I", self.folder, "-DBIRD_CORE_SESSION_MEMORY", "-DBIRD_CORE_ALLOCATOR_MEMORY",
                        ROOT / "tools/a53/core-observe.c", "-o", observer, "-ldl"], check=True)
        def run(exe):
            with tempfile.TemporaryDirectory() as folder:
                return subprocess.run([exe, self.folder / "fake0.so", self.folder / "game.bin",
                                       "play", "0", "720", "pulse"], cwd=folder,
                                      capture_output=True, text=True, check=True)
        ordinary, observed = run(self.folder / "observer"), run(observer)
        self.assertEqual(ordinary.stdout, observed.stdout)
        self.assertIn("bird-closed", observed.stdout)
        self.assertEqual(sum(row.startswith("bird-frame ") for row in observed.stdout.splitlines()), 720)
        rows = [row.split() for row in observed.stderr.splitlines() if row.startswith("bird-allocator ")]
        self.assertEqual([(row[1], row[2]) for row in rows],
                         [("metadata", "calls=0"), ("init", "calls=0"), ("loaded", "calls=0"),
                          ("first-software-frame", "calls=1"), ("ten-emulated-seconds-nominal", "calls=600")])
        for row in rows:
            self.assertEqual([field.split("=")[0] for field in row[3:]],
                             ["arena_bytes", "live_bytes", "mmap_bytes", "mmap_count", "free_bytes"])
            self.assertTrue(all(field.split("=")[1].isdigit() for field in row[3:]))
        self.assertNotIn("Pss_KiB=", observed.stderr)

    def test_observer_pulse_mask(self):
        def observe(selection):
            with tempfile.TemporaryDirectory() as folder:
                result = subprocess.run([self.folder / "observer", self.folder / "fake0.so",
                                         self.folder / "game.bin", "play", "0", "64", selection],
                                        cwd=folder, capture_output=True, text=True, check=True)
            self.assertIn("bird-closed", result.stdout)
            rows = [line.split() for line in result.stdout.splitlines() if line.startswith("bird-frame ")]
            self.assertEqual([int(row[1]) for row in rows], list(range(64)))
            self.assertEqual([int(row[2]) for row in rows], [12] * 64)
            return rows

        idle, held_b, pulse_a, named_a, pulse_b, pulse_ab = map(
            observe, ("0", "1", "pulse", "pulse:0x100", "pulse:1", "pulse:0x101"))
        self.assertEqual(pulse_a, named_a)
        self.assertEqual([int(row[3]) for row in idle], [0] * 64)
        self.assertEqual([int(row[3]) for row in held_b], [1] * 64)
        expected = [int(i % 60 < 8) for i in range(64)]
        for rows in (pulse_a, pulse_b):
            self.assertEqual([int(row[3]) for row in rows], expected)
        self.assertEqual([int(row[3]) for row in pulse_ab], [2 * n for n in expected])
        # The fake core uses the actual selected key bits in its picture and
        # sound, not merely how many buttons are down.
        self.assertNotEqual(pulse_b[0][5], pulse_a[0][5])
        self.assertNotEqual(pulse_b[0][5], idle[0][5])
        self.assertEqual(pulse_b[:8], held_b[:8])
        self.assertNotEqual(pulse_b[8][5], held_b[8][5])

    def test_observer_one_marked_frame(self):
        with tempfile.TemporaryDirectory() as folder:
            def run(exe, mode, count):
                return subprocess.run([self.folder / exe, self.folder / "fake0.so",
                                       self.folder / "game.bin", mode, "120",
                                       str(count), "pulse"],
                                      cwd=folder, capture_output=True, text=True)
            ordinary = run("observer", "play", 1)
            marked = run("observer-dispatch", "play", 1)
            self.assertEqual(ordinary.returncode, 0, ordinary.stderr)
            self.assertEqual(marked.returncode, 0, marked.stderr)
            self.assertEqual(marked.stdout, ordinary.stdout)
            self.assertEqual(marked.stderr, ordinary.stderr)
            self.assertEqual(marked.stdout.count("bird-frame 120 "), 1)
            self.assertEqual(marked.stdout.count("bird-closed"), 1)
            longer = run("observer", "play", 2)
            self.assertEqual(longer.returncode, 0, longer.stderr)
            self.assertEqual(longer.stdout.count("bird-frame "), 2)
            self.assertEqual(next(x for x in longer.stdout.splitlines()
                                  if x.startswith("bird-frame 120 ")),
                             next(x for x in marked.stdout.splitlines()
                                  if x.startswith("bird-frame 120 ")))
            for mode, count in (("reset", 1), ("reload", 1), ("play", 0), ("play", 2)):
                refused = run("observer-dispatch", mode, count)
                self.assertNotEqual(refused.returncode, 0)
                self.assertNotIn("bird-bound", refused.stdout)
            # Static symbol addresses only; no dynamic instruction claim here.
            symbols = subprocess.run(["nm", "-n", self.folder / "observer-dispatch"],
                                     capture_output=True, text=True, check=True).stdout
            marks = [line.split()[0] for line in symbols.splitlines() if
                     line.split() and line.split()[-1].lstrip("_") in
                     ("measure_begin", "measure_end")]
            self.assertEqual(len(set(marks)), 2)

    def test_observer_requeries_only_when_requested(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            saved = folder / "new.state"
            env = dict(os.environ)
            for key in ("BIRD_CORE_PAD", "BIRD_CORE_PRIME", "BIRD_CORE_REQUERY_STATE"):
                env.pop(key, None)

            def run(mode, opt=False):
                args = [self.folder / "observer", self.folder / "variable.so",
                        self.folder / "game.bin", mode, "120", "240", "pulse:512"]
                if mode in ("write", "read"):
                    args.append(saved)
                return subprocess.run(args, cwd=folder, capture_output=True, text=True,
                                      env=dict(env, BIRD_CORE_REQUERY_STATE="1") if opt else env)

            ordinary = run("write")
            self.assertNotEqual(ordinary.returncode, 0)
            self.assertIn("failed: state && serialize(state, size)", ordinary.stderr)
            self.assertFalse(saved.exists())
            self.assertNotIn("bird-capture-capacity", ordinary.stdout)
            settled = run("write", opt=True)
            self.assertEqual(settled.returncode, 0, settled.stderr)
            loaded = lambda result: next(line for line in result.stdout.splitlines()
                                         if line.startswith("bird-loaded "))
            self.assertEqual(loaded(ordinary), loaded(settled))
            initial = int(loaded(settled).split()[-1])
            capture = next(line for line in settled.stdout.splitlines()
                           if line.startswith("bird-capture-capacity "))
            self.assertEqual(int(capture.split()[-1]), initial - 4)
            content = saved.read_bytes()
            self.assertEqual(len(content), initial - 4)
            read, play = run("read"), run("play")
            for result in (settled, read, play):
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("bird-closed", result.stdout)
            self.assertNotIn("bird-capture-capacity", read.stdout)
            rows = lambda result: [line for line in result.stdout.splitlines()
                                   if line.startswith("bird-frame ")]
            self.assertEqual(len(rows(play)), 240)
            self.assertEqual(rows(settled), rows(play))
            self.assertEqual(rows(read), rows(play))
            self.assertEqual(saved.read_bytes(), content)

    def test_a_complete_state_is_exact(self):
        status, rows = self.check(0)
        self.assertEqual(status, 0)
        for row in rows.values():
            self.assertGreater(row["changes"], 20)
            for kind in runahead.KINDS:
                self.assertEqual(row[kind]["different"], 0, (row["mode"], kind))
                self.assertGreater(row[kind]["compared"], 20)
        self.assertEqual(self.check(0, "--mode", "plain")[0], 0)

    def test_what_a_state_leaves_out_is_found(self):
        status, seen = self.different(1)
        self.assertEqual(status, 1)
        for kinds in seen.values():
            self.assertIn("audio", kinds)
            self.assertFalse(kinds & {"video", "ram", "battery"})
        status, seen = self.different(2)
        self.assertEqual(status, 1)
        self.assertEqual(seen, {mode: {"battery"} for mode in runahead.MODES})
        status, seen = self.different(3)
        self.assertEqual(status, 1)
        for kinds in seen.values():
            self.assertLessEqual({"video", "ram", "state"}, kinds)
        _, rows = self.check(3, "--mode", "restore")
        # Five plain frames came first, so the counter shows from frame 197.
        self.assertGreater(rows["restore"]["ram"]["frame"], 150)
        self.assertEqual(rows["restore"]["ram"]["offset"], 0)

    def test_core_table(self):
        self.assertEqual({row[0] for row in runahead.CORES.values()}, set(frame_roms.FILES))
        self.assertEqual(runahead.name_of(Path("beetle_pce_fast_libretro.so")), "mednafen_pce_fast")
        same = dict(different=0, compared=9, bytes=4)
        row = dict(frames=100, pictures=100, sounds=100, changes=9, **{k: same for k in runahead.KINDS})
        self.assertEqual(runahead.problems(row, ()), [])
        self.assertEqual(runahead.problems(dict(row, pictures=1), ()), ["the game hardly moved"])
        wrong = dict(row, audio=dict(same, different=2, frame=3, offset=8, plain=1, got=2))
        self.assertEqual(runahead.problems(wrong, ("audio",)), [])
        self.assertEqual(runahead.problems(wrong, ()), ["audio differs, frame 3 byte 8: 1, not 2"])


class ContinuityCompatibility(unittest.TestCase):
    def test_uses_only_two_unchanged_emitted_states(self):
        for refuse in (False, True):
            with self.subTest(refuse=refuse):
                self.check_emitted_states(refuse)

    def check_emitted_states(self, refuse):
        # The oracle tracks call ordering and provenance, not actual core ABI
        # compatibility. The real paired build must run the observer later.
        pinned, patched = Path("/fixtures/pinned.so"), Path("/fixtures/patched.so")
        calls, dirs, contents = [], set(), {}
        rows = [[str(i).encode()] * 13 for i in range(1, 241)]

        def observe(command, core, rom, folder, mode, warm, state, *, allow_compat_refusal):
            older_receiver = mode == "read" and core == pinned and state.name == "patched.state"
            self.assertEqual(allow_compat_refusal, older_receiver)
            key = (rom.name, warm, core)
            self.assertTrue(rom.is_file())
            self.assertFalse(list(folder.iterdir()))
            calls.append((key, mode))
            self.assertNotIn(folder, dirs)
            dirs.add(folder)
            if mode == "write":
                contents[state] = repr(key).encode()
                self.assertFalse(state.exists())
                state.write_bytes(contents[state])
            elif mode == "read":
                self.assertEqual(state.read_bytes(), contents[state])
            return None if refuse and older_receiver else rows

        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(continuity, "observe", side_effect=observe), \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(continuity.compatibility("gambatte", Path(folder), pinned, patched,
                                                       ["observer"]), 4 if refuse else 0)
        self.assertEqual(len(calls), 32)  # 2 games x 2 warm-ups x 8 calls
        self.assertEqual(len(contents), 8)  # exactly one write per core/game/warm
        self.assertEqual(out.getvalue().count("pinned->patched: generated state"), 4)
        self.assertEqual(out.getvalue().count("patched->pinned: generated state"), 4)
        self.assertEqual(out.getvalue().count("picture/audio vs play 240/240"), 20 if refuse else 24)
        self.assertEqual(out.getvalue().count("no continuation observed"), 4 if refuse else 0)

    def test_only_explicit_normal_refusal_is_an_outcome(self):
        # Mock observer output only, not input states or a running core.
        prefix = b"bird-bound\nbird-init\nbird-loaded 2 60.0 44100.0 1234\n"
        marker = b"failed: unserialize(state, n)\n"
        args = (["observer"], Path("pinned.so"), Path("authored.rom"), Path("."),
                "read", 120, Path("emitted.state"))
        frames = b"".join((b"bird-frame " + b" ".join([str(i).encode()] * 13) + b"\n")
                          for i in range(240))
        accepted = subprocess.CompletedProcess([], 0, prefix + frames + b"bird-closed\n", b"")
        with mock.patch.object(continuity.subprocess, "run", return_value=accepted):
            self.assertEqual(continuity.observe(*args),
                             continuity.observe(*args, allow_compat_refusal=True))
            self.assertEqual(len(continuity.observe(*args)), 240)
        cases = ((1, prefix, marker, True),
                 (1, prefix, b"failure opening file\n", False),
                 (1, b"bird-bound\n", marker, False),
                 (1, prefix + b"bird-frame 1\n", marker, False),
                 (1, prefix + b"bird-closed\n", marker, False),
                 (-11, prefix, marker, False))
        for code, stdout, stderr, clean in cases:
            with self.subTest(code=code, stdout=stdout, stderr=stderr), \
                 mock.patch.object(continuity.subprocess, "run", return_value=
                                   subprocess.CompletedProcess([], code, stdout, stderr)):
                with self.assertRaises(AssertionError):
                    continuity.observe(*args)  # same-version and old->new remain strict
                if clean:
                    self.assertIsNone(continuity.observe(*args, allow_compat_refusal=True))
                else:
                    with self.assertRaises(AssertionError):
                        continuity.observe(*args, allow_compat_refusal=True)


class Cartridges(unittest.TestCase):
    def test_original_lynx_fixture(self):
        package = os.environ.get("BIRD_CC65_PACKAGE")
        if not package:
            self.skipTest("supply the pinned Debian cc65 package")
        if sys.platform != "linux" or platform.machine() not in ("x86_64", "amd64"):
            self.skipTest("pinned cc65 is a Linux amd64 toolchain")
        if not shutil.which("dpkg-deb"):
            self.skipTest("needs dpkg-deb")
        builder = ROOT / "tools/a53/frame-roms/build-lynx.py"
        with tempfile.TemporaryDirectory() as folder:
            for flags in ([], ["--silent"]):
                first, second = (Path(folder) / name for name in ("one.lnx", "two.lnx"))
                for path in (first, second):
                    subprocess.run([sys.executable, "-B", builder, *flags, package, path],
                                   check=True)
                self.assertEqual(first.read_bytes(), second.read_bytes())
                first.unlink()
                second.unlink()

    def test_original_ngp_fixture(self):
        archive = os.environ.get("BIRD_NGPCRAFT_SOURCE")
        if not archive:
            self.skipTest("supply the pinned NgpCraft source archive to build the NGP fixture")
        builder = ROOT / "tools/a53/frame-roms/build-ngp.py"
        with tempfile.TemporaryDirectory() as folder:
            for flags, digest in (
                    ([], "e51585c7d723f634aad3eabd55d6b25a31e392f8437f38ae3ecd3cfc398a877d"),
                    (["--silent"], "30624a81822f0c7eebd1b3eaed5795e3d7420322531baf01165893b61e1c407d")):
                with self.subTest(flags=flags):
                    first, second = Path(folder) / "one.ngc", Path(folder) / "two.ngc"
                    for path in (first, second):
                        subprocess.run([sys.executable, "-B", builder, *flags, archive, path], check=True)
                    self.assertEqual(first.read_bytes(), second.read_bytes())
                    self.assertEqual(first.stat().st_size, 128 * 1024)
                    self.assertEqual(hashlib.sha256(first.read_bytes()).hexdigest(), digest)
                    first.unlink()
                    second.unlink()

    def test_original_dos_fixture(self):
        if sys.platform != "linux" or platform.machine() not in ("x86_64", "i386", "i686", "amd64"):
            self.skipTest("needs GNU x86 binutils on Linux")
        for program in ("as", "ld"):
            if not shutil.which(program):
                self.skipTest("needs GNU x86 binutils")
            version = subprocess.run([program, "--version"], capture_output=True, text=True)
            if version.returncode or not version.stdout.startswith("GNU "):
                self.skipTest("needs GNU x86 binutils")
        builder = ROOT / "tools/a53/frame-roms/build-dos.py"
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "one.zip", Path(folder) / "two.zip"
            for path in (first, second):
                subprocess.run([sys.executable, "-B", builder, path], check=True)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as archive:
                self.assertEqual(archive.namelist(), ["FRAME.COM"])
                self.assertEqual(archive.getinfo("FRAME.COM").date_time, (1980, 1, 1, 0, 0, 0))
                code = archive.read("FRAME.COM")
            self.assertEqual(len(code), 216)
            self.assertEqual(hashlib.sha256(code).hexdigest(),
                             "d5ec2cb8973e540fce0cf697476525517c231dee041f651a92863aace4ba8201")

    def test_headers_and_sums(self):
        with tempfile.TemporaryDirectory() as folder:
            data = {k: p.read_bytes() for k, p in frame_roms.write(folder).items()}
            self.assertEqual({p.name for p in Path(folder).iterdir()}, set(frame_roms.FILES.values()))
        gb = data["gb"]
        self.assertEqual(gb[0x14d], -sum(gb[0x134:0x14d]) - 25 & 255)
        self.assertEqual(data["nes"][:6], b"NES\x1a\x01\x00")
        self.assertEqual(len(data["nes"]), 16 + 16384)
        total = int.from_bytes(data["snes"][0x7fde:0x7fe0], "little")
        self.assertEqual(total, sum(data["snes"]) & 0xffff)
        self.assertEqual(data["md"][0x100:0x104], b"SEGA")
        self.assertEqual({len(data[k]) for k in ("sms", "gba")}, {65536})
        self.assertEqual(len({hashlib.sha256(d).digest() for d in data.values()}), 7)


class Cost(unittest.TestCase):
    def test_table(self):
        counts = """frames 2
group 0 other
group 1 core
group 2 sound
group 3 lab
frame 0 1000 50 9
frame 0 1200 70 9
cost 1 2200 80 40 2 core.so retro_run
cost 2 100 800 400 2 retroarch resampler sinc
cost 2 20 640 640 4 libc.so.6 memcpy
cost 3 18 0 0 2 frame-unit.so ioctl
syscall 2 29 4
"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "counts"
            path.write_text(counts)
            out = io.StringIO()
            with redirect_stdout(out):
                rows = cost.table(path, 5)
        self.assertEqual(set(rows), {"core", "sound"})
        self.assertEqual(rows["sound"], dict(instructions=60, loaded=720, stored=520, copied=320,
                                             calls=2, least=50, most=70))
        self.assertIn("frontend               60   ", out.getvalue())
        self.assertIn("resampler sinc", out.getvalue())
        self.assertNotIn("frame-unit", out.getvalue())

    def test_plugin_builds(self):
        flags = subprocess.run(["pkg-config", "--cflags", "glib-2.0"], capture_output=True, text=True) \
            if shutil.which("pkg-config") else None
        header = next((p for p in ("/usr/include", "/usr/local/include", "/opt/homebrew/include")
                       if (Path(p) / "qemu-plugin.h").exists()), None)
        if not header or not flags or flags.returncode:
            self.skipTest("needs qemu-plugin.h and glib")
        if not Path("/usr/include/elf.h").exists():
            self.skipTest("needs Linux headers")
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-fsyntax-only", "-I", header,
                        *flags.stdout.split(), ROOT / "tools/a53/frame-cost.c"], check=True)


if __name__ == "__main__":
    unittest.main()
