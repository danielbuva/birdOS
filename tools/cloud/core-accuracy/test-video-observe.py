#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""An original tiny libretro witness for the optional video-only observation."""
import ctypes as C
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from observe import observe

# A synthetic core, not an emulator or console program. Count requests for
# state/RAM, including when the reported size must be rejected before capture.
CORE = r'''
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

struct info {
    const char *name, *version, *extensions;
    bool fullpath, block;
};
static void (*video)(const void *, unsigned, unsigned, size_t);
static void (*sample)(int16_t, int16_t);
static unsigned frame, sizes, captures, reads, restores;
static size_t state_size = 4;
static uint8_t ram[8];

void set_state_size(size_t s) { state_size = s; }
unsigned size_calls(void) { return sizes; }
unsigned capture_calls(void) { return captures; }
unsigned ram_calls(void) { return reads; }
unsigned restore_calls(void) { return restores; }

void retro_set_environment(bool (*p)(unsigned, void *)) { (void)p; }
void retro_set_video_refresh(void (*p)(const void *, unsigned, unsigned, size_t)) { video = p; }
void retro_set_audio_sample(void (*p)(int16_t, int16_t)) { sample = p; }
void retro_set_audio_sample_batch(size_t (*p)(const void *, size_t)) { (void)p; }
void retro_set_input_poll(void (*p)(void)) { (void)p; }
void retro_set_input_state(int16_t (*p)(unsigned, unsigned, unsigned, unsigned)) { (void)p; }
void retro_set_controller_port_device(unsigned port, unsigned dev) { (void)port; (void)dev; }
void retro_get_system_info(struct info *p) {
    *p = (struct info){"witness", "1", "bin", false, false};
}
void retro_init(void) { frame = sizes = captures = reads = restores = 0; }
void retro_deinit(void) {}
bool retro_load_game(const void *p) { return p != NULL; }
void retro_unload_game(void) {}
size_t retro_get_memory_size(unsigned type) { (void)type; ++reads; return sizeof ram; }
void *retro_get_memory_data(unsigned type) { (void)type; ++reads; return ram; }
size_t retro_serialize_size(void) { ++sizes; return state_size; }
bool retro_serialize(void *p, size_t n) {
    ++captures;
    if (n != state_size || n != 4) return false;
    memset(p, frame, n);
    return true;
}
bool retro_unserialize(const void *p, size_t n) {
    ++restores;
    return n == 4 && p != NULL;
}
void retro_run(void) {
    ++frame;
    uint16_t pixels[4] = {frame, 0x7c00, 0x03e0, 0x001f};
    /* A null frame repeats the previous visible picture. */
    video(frame == 2 ? NULL : pixels, 2, 2, 4);
    sample((int16_t)frame, -(int16_t)frame);
}
'''


class VideoObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="video-observation-")
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)
        src = cls.work / "witness.c"
        src.write_text(CORE)
        cls.lib = cls.work / "witness.so"
        subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                        "-shared", "-fPIC", str(src), "-o", str(cls.lib)],
                       check=True, timeout=30)
        (cls.work / "witness.bin").write_bytes(b"original synthetic witness")
        cls.core = C.CDLL(str(cls.lib))
        cls.core.set_state_size.argtypes = [C.c_size_t]
        for fn in ("size_calls", "capture_calls", "ram_calls", "restore_calls"):
            getattr(cls.core, fn).restype = C.c_uint

    def run_observe(self, **kwargs):
        return observe(self.lib, {"rom": "witness.bin", "oracle": "workload", "frames": 3},
                       self.work, self.work / "last.png", **kwargs)

    def counts(self):
        return tuple(getattr(self.core, n)() for n in
                     ("size_calls", "capture_calls", "ram_calls", "restore_calls"))

    def test_same_pictures_and_pcm_without_state_or_ram(self):
        self.core.set_state_size(4)
        legacy = []
        old_audio = []
        old = self.run_observe(checkpoint=lambda f, s, ram, p: legacy.append((f, s, ram, p)),
                               audio_checkpoint=lambda f, pcm: old_audio.append((f, pcm)))
        self.assertEqual(self.counts(), (3, 3, 6, 0))
        self.assertEqual([row[1] for row in legacy], [bytes([i]) * 4 for i in (1, 2, 3)])
        self.assertEqual([row[2] for row in legacy], [bytes(8)] * 3)
        video = []
        audio = []
        new = self.run_observe(video_checkpoint=lambda f, p: video.append((f, p)),
                               audio_checkpoint=lambda f, pcm: audio.append((f, pcm)))
        self.assertEqual(self.counts(), (0, 0, 0, 0))
        self.assertEqual(new, old)
        self.assertEqual(video, [(row[0], row[3]) for row in legacy])
        self.assertEqual(video[0][1], video[1][1])
        self.assertNotEqual(video[0][1], video[2][1])
        self.assertEqual(audio, old_audio)
        self.assertEqual(audio, [(i, struct.pack("=hh", i, -i)) for i in (1, 2, 3)])

    def test_oversized_state_still_rejected_when_requested(self):
        self.core.set_state_size((8 << 20) + 1)
        for extra in ({}, {"video_checkpoint": lambda *_: self.fail("unexpected picture")}):
            with self.subTest(extra=bool(extra)):
                with self.assertRaisesRegex(RuntimeError, "invalid state review size"):
                    self.run_observe(checkpoint=lambda *_: self.fail("unexpected state"), **extra)
                self.assertEqual(self.counts(), (1, 0, 0, 0))
        pictures = []
        self.run_observe(video_checkpoint=lambda f, p: pictures.append(p))
        self.assertEqual(len(pictures), 3)
        self.assertEqual(self.counts(), (0, 0, 0, 0))

    def test_restore_guard_not_changed_by_video_request(self):
        self.core.set_state_size(4)
        with self.assertRaisesRegex(ValueError, "invalid state review length"):
            self.run_observe(restore=bytes((8 << 20) + 1),
                             video_checkpoint=lambda *_: self.fail("unexpected picture"))
        self.assertEqual(self.counts(), (0, 0, 0, 0))
        with self.assertRaisesRegex(ValueError, "restore capture requires"):
            self.run_observe(capture_restore=True, video_checkpoint=lambda *_: None)
        self.assertEqual(self.counts(), (0, 0, 0, 0))

    def test_both_callbacks_keep_restore_and_frame_zero(self):
        self.core.set_state_size(4)
        state = []
        video = []
        self.run_observe(restore=b"old!", capture_restore=True,
                         checkpoint=lambda f, s, ram, p: state.append((f, s, ram, p)),
                         video_checkpoint=lambda f, p: video.append((f, p)))
        self.assertEqual(self.counts(), (4, 4, 8, 1))
        self.assertEqual([x[0] for x in state], [0, 1, 2, 3])
        self.assertIsNone(state[0][3])
        self.assertEqual(video, [(x[0], x[3]) for x in state[1:]])

    def test_default_oracle_still_needs_no_state_or_ram(self):
        self.core.set_state_size((8 << 20) + 1)
        result = self.run_observe()
        self.assertEqual(result["status"], "UNRESOLVED")
        self.assertEqual(result["runs"], 3)
        self.assertEqual(self.counts(), (0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
