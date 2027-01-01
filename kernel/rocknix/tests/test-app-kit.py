#!/usr/bin/env python3
"""The app kit (apps/kit) on a file for a panel and a pipe for buttons."""
import os
import pathlib
import shutil
import struct
import subprocess
from host_wait import process_read, process_wait
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
import try_app  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: the app kit needs Linux input headers and a compiler")
    sys.exit(77)

FLAGS = ["-O1", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", str(KIT)]
KIT_FILES = [str(KIT / "bird-kit.c"), str(KIT / "qrcodegen.c")]
ACTIVE, BACK, PANEL = 0xd9d9d9, 0x111111, 0x272727


def build(folder, name, *sources):
    program = folder / name
    subprocess.run([CC, *FLAGS, "-o", program, *sources, *KIT_FILES], check=True)
    return str(program)


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = pathlib.Path(tempfile.mkdtemp())
        cls.demo = build(cls.folder, "demo", str(KIT / "demo.c"))
        cls.ask = build(cls.folder, "bird-ask", str(KIT / "bird-ask.c"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def pixel(self, app, x, y):
        return struct.unpack_from("<I", app.pixels(), (y * 720 + x) * 4)[0]

    def wait_pixel(self, app, x, y, color):
        for _ in range(100):
            if self.pixel(app, x, y) == color:
                return
            time.sleep(0.02)
        self.fail(f"{x},{y} is {self.pixel(app, x, y):06x}, not {color:06x}")

    def test_language_catalogue(self):
        setting = self.folder / "language"
        source = self.folder / "language.c"
        source.write_text(r"""
#include <assert.h>
#include <string.h>
#include "bird-kit.h"
int main(int argc, char **argv)
{
    assert(argc == 2 && !strcmp(kit_word("FILES"), argv[1]));
    kit_language("ok");
    const char *old = kit_word("FILES");
    assert(!strcmp(old, "ARCHIVOS"));
    assert(!strcmp(kit_word("END"), "FIN"));
    assert(!strcmp(kit_word("BAD"), "BAD"));
    kit_language("");
    assert(!strcmp(kit_word("FILES"), "FILES"));
    assert(!strcmp(old, "ARCHIVOS"));
    return 0;
}
""")
        program = build(self.folder, "language-test", f'-DKIT_LANGUAGE_FILE="{setting}"', str(source))
        env = {**os.environ, "KIT_WORDS": str(self.folder)}
        env.pop("KIT_LANGUAGE", None)

        def check(expected="FILES", **extra):
            subprocess.run([program, expected], env={**env, **extra}, check=True, timeout=5)

        rows = b"FILES\tARCHIVOS\nBAD\tbroken\0row\nEND\tFIN\0"
        data = b"BIRDLANG" + struct.pack("<III", 2, len(rows), 1) + b"m\0" + rows + b"\0"
        (self.folder / "ok.birdlang").write_bytes(data)
        # Only the two trailing sections belong to an app. Neither a bad
        # offset nor missing terminators may expose a partial catalogue.
        (self.folder / "gap.birdlang").write_bytes(
            b"BIRDLANG" + struct.pack("<III", 65536, len(rows), 1) + b"x" * 65536 + rows + b"\0")
        check("ARCHIVOS", KIT_LANGUAGE="gap")
        for broken in (b"BIRD", b"NOTMAGIC" + data[8:], data[:-1], data[:-1] + b"x",
                       data[:-2] + b"x\0", b"BIRDLANG" + b"\xff" * 12,
                       b"BIRDLANG" + struct.pack("<III", 2, 0, 1) + b"a\0\0",
                       b"BIRDLANG" + struct.pack("<III", 2, 1, 0) + b"a\0\0"):
            (self.folder / "bad.birdlang").write_bytes(broken)
            check(KIT_LANGUAGE="bad")
        (self.folder / "cut.birdlang").write_bytes(data[:-1])
        (self.folder / "dir.birdlang").mkdir()
        os.mkfifo(self.folder / "pipe.birdlang")
        with (self.folder / "large.birdlang").open("wb") as f:
            f.write(data)
            f.truncate(1 << 20)
        check()
        for code in ("        ", "cut", "dir", "pipe", "large", "./ok"):
            setting.write_text(code)
            check()
        for suffix in ("      ", "\r\n", "\n", ""):
            setting.write_text("ok" + suffix)
            check("ARCHIVOS")
        check(KIT_LANGUAGE="")
        setting.unlink()
        os.mkfifo(setting)
        check()
        check("ARCHIVOS", KIT_LANGUAGE="ok")

    def test_inside_window_reads_shared_rows_and_preserves_the_exposed_canvas(self):
        source = self.folder / "window.c"
        source.write_text(r'''
#include "bird-kit.h"
#include <assert.h>
#include <string.h>

static uint32_t copy[KIT_H][KIT_W];

int main(void)
{
    int x, y, w, h;
    kit_open_inside(NULL, NULL);
    assert(kit_damage(&x, &y, &w, &h) && x == 0 && y == 0 && w == KIT_W && h == KIT_H);
    assert(!kit_read_row(-1) && !kit_read_row(KIT_H));
    assert(kit_read_row(0) == kit_read_row(KIT_H - 1));
    kit_fill(-2, 4, 9, 2, KIT_ACTIVE);
    assert(kit_damage(&x, &y, &w, &h) && x == 0 && y == 4 && w == 7 && h == 2);
    for (int j = 0; j < KIT_H; j++) {
        const uint32_t *row = kit_read_row(j);
        for (int i = 0; i < KIT_W; i++)
            assert(row[i] == ((j == 4 || j == 5) && i < 7 ? KIT_ACTIVE : KIT_BACK));
    }
    assert(!kit_damage(&x, &y, &w, &h));
    kit_open_inside_page(NULL, NULL, "BROWSER");
    kit_status("STARTING...");
    assert(kit_read_row(120) == kit_read_row(200));
    for (int j = 0; j < KIT_H; j++)
        memcpy(copy[j], kit_read_row(j), sizeof(copy[j]));
    uint32_t *pixels = kit_canvas();
    assert(!memcmp(copy, pixels, sizeof(copy)));
    kit_open_inside(NULL, NULL);
    for (int i = 0; i < KIT_W * KIT_H; i++)
        assert(pixels[i] == KIT_BACK);
    pixels[3 * KIT_W + 7] = KIT_PANEL;
    assert(kit_read_row(3)[7] == KIT_PANEL);
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    assert(pixels[3 * KIT_W + 7] == KIT_BACK);
    return 0;
}
''')
        program = build(self.folder, "window", str(source))
        subprocess.run([program], env={**os.environ, "KIT_LANGUAGE": ""}, check=True, timeout=5)

    def test_list_moves_and_leaves(self):
        app = try_app.App([self.demo])
        self.wait_pixel(app, 52, 82, ACTIVE)
        app.press("down")
        self.wait_pixel(app, 52, 82 + 44, ACTIVE)
        self.wait_pixel(app, 52, 82, BACK)
        app.press("stick-down")
        self.wait_pixel(app, 52, 82 + 88, ACTIVE)
        for _ in range(3):
            app.press("up")
        self.wait_pixel(app, 52, 82 + 6 * 44, ACTIVE)   # round to the last one
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_help_shows_buttons(self):
        app = try_app.App([self.demo])
        self.wait_pixel(app, 719, 479, BACK)             # the help is near the bottom
        # Center the actual hint, including circular button caps rather than
        # counting the characters in its unrendered text.
        pixels = app.pixels()
        xs = [x for y in range(435, 469) for x in range(720)
              if struct.unpack_from("<I", pixels, (y * 720 + x) * 4)[0] != BACK]
        self.assertTrue(xs)
        left, right = min(xs), max(xs)
        self.assertLessEqual(abs(left + right - 719), 8)
        self.assertNotEqual(self.pixel(app, left + 3, 447), BACK)
        self.assertEqual(self.pixel(app, left, 435), BACK)
        app.press("b")
        app.end()

    def test_canvas_rows(self):
        source = self.folder / "rows.c"
        source.write_text(r'''#include "bird-kit.h"
#include <assert.h>
#include <stdio.h>

int main(void)
{
    assert(kit_open(0));
    assert(!kit_rows(-1, 1) && !kit_rows(0, 0) && !kit_rows(KIT_H - 1, 2));
    kit_fill(-13, 4, KIT_W + 14, 4, KIT_TEXT);
    kit_fill(0, 5, KIT_W, 2, KIT_BACK);
    kit_fill(40, 4, 160, 4, KIT_BACK);
    uint32_t *band = kit_rows(4, 4);
    for (int i = 0; i < 4 * KIT_W; i++) {
        int x = i % KIT_W, y = i / KIT_W;
        bool ink = (y == 0 || y == 3) && (x < 40 || x >= 200);
        assert(band[i] == (ink ? KIT_TEXT : KIT_BACK));
    }
    kit_fill(0, 4, KIT_W, 4, KIT_BACK);
    kit_fill(-5, -1, 12, 3, KIT_TEXT);
    kit_fill(0, 0, KIT_W, 1, KIT_BACK);
    kit_fill(0, 0, 7, 1, KIT_BACK);
    uint32_t *two = kit_rows(1, 2);
    assert(two[0] == KIT_TEXT && two[7] == KIT_BACK && two[KIT_W] == KIT_BACK);
    two[KIT_W + 6] = KIT_ACTIVE;
    kit_changed(6, 2, 1, 1);
    kit_show();
    assert(kit_wait_press(-1).code == KIT_A);
    uint32_t *all = kit_canvas();
    assert(all[0] == KIT_BACK && all[2 * KIT_W + 6] == KIT_ACTIVE);
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    assert(all[KIT_W] == KIT_BACK && all[2 * KIT_W + 6] == KIT_BACK);
    all[KIT_H * KIT_W - 1] = KIT_ACTIVE;
    kit_changed(KIT_W - 1, KIT_H - 1, 1, 1);
    assert(kit_wait_press(-1).code == KIT_B);
    kit_close();
    assert(kit_open(0));
    kit_close();
    return 0;
}
''')
        look = self.folder / "look"
        look.write_text("back 101216\n")
        app = try_app.App([build(self.folder, "rows", source)], env={"KIT_LOOK": str(look)})
        blank = struct.pack("<I", BACK)
        active = struct.pack("<I", ACTIVE)
        full = blank * (720 * 480)
        first = bytearray(full)
        first[720 * 4:727 * 4] = struct.pack("<I", 0xf1f1f1) * 7
        first[1446 * 4:1447 * 4] = active
        try:
            self.wait_pixel(app, 719, 479, BACK)
            self.assertTrue(app.pixels() == first)
            app.press("a")
            self.wait_pixel(app, 719, 479, ACTIVE)
            self.assertTrue(app.pixels() == full[:-4] + active)
            app.press("b")
            self.assertEqual(process_wait(app.process, "reopening the panel"), 0)
            self.assertTrue(app.pixels() == full)
        finally:
            app.end(0)

    def test_box_gives_the_screen_back(self):
        app = try_app.App([self.demo])
        self.wait_pixel(app, 719, 479, BACK)
        self.wait_pixel(app, 52, 82, ACTIVE)
        before = app.pixels()
        app.press("a")
        self.wait_pixel(app, 95, 240, PANEL)
        app.press("b", settle=0.1)
        after = app.pixels()
        self.assertEqual(before[:400 * 2880], after[:400 * 2880])
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_question_saves_only_drawn_rows_even_with_a_second_box(self):
        source = self.folder / "question.c"
        source.write_text(r'''#include "bird-kit.h"
#include <assert.h>
#include <stdlib.h>
#include <unistd.h>

static uint32_t *retained;
static int checks, fail;
void *__real_malloc(size_t);
void *__wrap_malloc(size_t size)
{
    if (fail)
        return NULL;
    if (checks++ == 0)
        assert(size < 4096);  /* one drawn row */
    return __real_malloc(size);
}

static void ready(void *unused)
{
    (void)unused;
    kit_watch(NULL, 0, NULL, NULL);
    retained = kit_canvas();
    kit_fill(0, 0, 1, 1, KIT_TEXT);
    kit_message("SECOND", "Inside the first question");
    assert(retained[0] == KIT_TEXT);
    kit_fill(0, 0, 1, 1, KIT_PANEL);
}

int main(void)
{
    assert(kit_open(0));
    int p[2];
    assert(!pipe(p) && write(p[1], "x", 1) == 1);
    struct pollfd watch = { .fd = p[0], .events = POLLIN };
    kit_watch(&watch, 1, ready, NULL);
    kit_fill(0, 1, 1, 1, KIT_ACTIVE);
    assert(!kit_confirm("FIRST", "Continue?", "YES", "NO"));
    assert(checks == 2 && retained);
    for (int i = 0; i < KIT_W * KIT_H; i++)
        assert(retained[i] == (i == KIT_W ? KIT_ACTIVE : KIT_BACK));
    close(p[0]);
    close(p[1]);
    assert(kit_wait_press(-1).code == KIT_A);
    fail = 1;
    assert(!kit_confirm("FAILED", "Continue?", "YES", "NO"));
    const char *items[] = {"Item"};
    assert(kit_choose("FAILED", items, 1) == -1);
    kit_close();
    return 0;
}
''')
        app = try_app.App([build(self.folder, "question", source, "-Wl,--wrap=malloc")])
        try:
            self.wait_pixel(app, 0, 0, 0xf1f1f1)
            app.press("b")
            self.wait_pixel(app, 0, 0, PANEL)
            app.press("b")
            self.wait_pixel(app, 0, 0, BACK)
            self.wait_pixel(app, 0, 1, ACTIVE)
            app.press("a")
            self.wait_pixel(app, 95, 240, PANEL)
            app.press("a")
            app.press("a")
            self.assertEqual(process_wait(app.process, "closing the questions"), 0)
        finally:
            app.end(0)

    def test_menu_acts_on_a_tap_only(self):
        source = self.folder / "menu.c"
        source.write_text('#include "bird-kit.h"\nint main(void) { if (!kit_open(0)) return 1;'
                          'for (;;) { struct kit_event e = kit_wait(-1); if (e.type == KIT_QUIT) return 0;'
                          'if (e.type == KIT_PRESS && e.code == KIT_MENU) return 3; } }\n')
        program = build(self.folder, "menu", str(source))
        keys = self.folder / "volume"
        os.mkfifo(keys)
        volume = os.open(keys, os.O_RDWR)
        app = try_app.App([program], env={"KIT_VOLUME": str(keys)})
        app.press("menu", held=0.7)                     # held: something else was meant
        app.send(1, try_app.KEYS["menu"], 1)            # with a volume key: brightness
        time.sleep(0.05)
        os.write(volume, struct.pack("<qqHHi", 0, 0, 1, 115, 1))
        app.send(1, try_app.KEYS["menu"], 0)
        app.send(1, try_app.KEYS["menu"], 1)            # with another button
        app.press("y")
        app.send(1, try_app.KEYS["menu"], 0)
        time.sleep(0.2)
        self.assertIsNone(app.process.poll())
        app.press("menu")
        self.assertEqual(app.end(), 3)
        os.close(volume)

    def test_asked_to_leave(self):
        app = try_app.App([self.demo])
        self.wait_pixel(app, 52, 82, ACTIVE)
        app.press("a")                                  # inside a finished screen
        app.process.terminate()
        self.assertEqual(app.end(), 0)

    def test_standby_stops_the_clock(self):
        source = self.folder / "tick.c"
        source.write_text('#include "bird-kit.h"\n#include <unistd.h>\nint main(void) { if (!kit_open(0)) return 1;'
                          'for (;;) { struct kit_event e = kit_wait(30); if (e.type == KIT_QUIT) return 0;'
                          'if (e.type == KIT_TIME && write(1, ".", 1) != 1) return 2; } }\n')
        app = try_app.App([build(self.folder, "tick", str(source))], stdout=subprocess.PIPE)
        self.assertEqual(process_read(app.process, lambda: app.process.stdout.read(3), "app clock three ticks"), b"...")
        (app.run / "standby.state").touch()
        time.sleep(0.2)
        os.set_blocking(app.process.stdout.fileno(), False)
        app.process.stdout.read()
        time.sleep(0.3)
        self.assertFalse(app.process.stdout.read())
        (app.run / "standby.state").unlink()
        time.sleep(0.3)
        self.assertTrue(app.process.stdout.read())
        app.process.terminate()
        app.process.stdout.close()
        self.assertEqual(app.end(), 0)

    def wait_light(self, app, level, dimmed):
        for _ in range(100):
            text = app.light.read_text().strip()
            if text == str(level) and (app.run / "menu-dim").exists() == dimmed:
                return
            time.sleep(0.02)
        self.fail(f"light {text}, not {level}")

    def test_quiet_panel_dims(self):
        app = try_app.App([self.demo], env={"KIT_DIM_AFTER": "300"})
        self.wait_light(app, 25, True)
        self.assertEqual((app.run / "menu-dim").read_text(), "900\n")
        app.press("down")                               # lights it and still moves
        self.wait_pixel(app, 52, 82 + 44, ACTIVE)
        self.wait_light(app, 25, True)
        # A volume key takes the record away and lights the panel: a new minute.
        (app.run / "menu-dim").unlink()
        app.light.write_text("500\n")
        time.sleep(0.1)
        self.assertEqual(app.light.read_text(), "500\n")
        self.wait_light(app, 25, True)
        app.press("b")
        self.assertEqual(app.process.wait(5), 0)
        self.assertEqual(app.light.read_text(), "500\n")
        self.assertFalse((app.run / "menu-dim").exists())
        app.end()

    def test_dimming_is_the_persons_choice(self):
        app = try_app.App([self.demo], env={"KIT_DIM_AFTER": "200"})
        (app.folder / "dimming").write_text("D10")
        time.sleep(0.6)
        self.assertEqual(app.light.read_text(), "900\n")
        app.press("down")
        (app.folder / "dimming").write_text("D11")
        self.wait_light(app, 25, True)
        app.process.terminate()                         # leaves a lit panel
        self.assertEqual(app.process.wait(5), 0)
        self.assertEqual(app.light.read_text(), "900\n")
        app.end()

    def test_standby_owns_the_light(self):
        app = try_app.App([self.demo], env={"KIT_DIM_AFTER": "400"})
        self.wait_pixel(app, 52, 82, ACTIVE)
        (app.run / "standby.state").touch()
        time.sleep(0.8)
        self.assertEqual(app.light.read_text(), "900\n")
        (app.run / "standby.state").unlink()
        self.wait_light(app, 25, True)
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_ticking_app_dims_and_can_light(self):
        source = self.folder / "show.c"
        source.write_text('#include "bird-kit.h"\nint main(void) { if (!kit_open(0)) return 1;'
                          'for (int i = 0;; i++) { if (kit_wait(20).type == KIT_QUIT) return 0;'
                          'if (i == 40) { kit_light(); kit_page("NEXT"); } } }\n')
        app = try_app.App([build(self.folder, "show", str(source))], env={"KIT_DIM_AFTER": "300"})
        self.wait_light(app, 25, True)
        self.wait_light(app, 900, False)
        self.wait_light(app, 25, True)
        app.process.kill()                              # the next menu finds the record
        process_wait(app.process, "killed light fixture exit")
        self.assertEqual((app.run / "menu-dim").read_text(), "900\n")
        app.end()

    def test_a_qr_code_stays_lit_longer(self):
        app = try_app.App([self.ask, "qr", "SCAN", "http://10.0.0.1/", "", ""],
                          env={"KIT_DIM_AFTER": "200"}, stdout=subprocess.DEVNULL)
        time.sleep(0.7)
        self.assertEqual(app.light.read_text(), "900\n")
        self.wait_light(app, 25, True)
        app.press("b")
        app.end()

    def test_ask_types_and_edits(self):
        app = try_app.App([self.ask, "ask", "NAME", "", "b"], stdout=subprocess.PIPE)
        self.wait_pixel(app, 55, 162, ACTIVE)
        app.press("a")                                  # 1, after the b
        app.press("l1")
        app.press("right")
        app.press("a")                                  # 2, before the 1
        app.press("x")
        app.press("y")                                  # capitals
        app.press("down")
        app.press("a")                                  # W
        app.press("start")
        self.assertEqual(process_read(app.process, app.process.stdout.readline, "keyboard answer"), b"b2 W1\n")
        app.process.stdout.close()
        self.assertEqual(app.end(), 0)

    def test_script_over_a_pipe(self):
        app = try_app.App([self.ask], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

        def say(*fields):
            app.process.stdin.write("\t".join(fields) + "\n")
            app.process.stdin.flush()

        say("list", "GAMES", "", "1", "Mario", "3 h", "Zelda", "9 h", "Tetris", "")
        self.wait_pixel(app, 52, 82 + 44, ACTIVE)
        app.press("down")
        app.press("a")
        self.assertEqual(process_read(app.process, app.process.stdout.readline, "scripted list row"), "row\t2\n")
        for done in range(200):                         # faster than it can draw
            say("progress", "COPY", "Mario", str(done), "200")
        self.wait_pixel(app, 50 + 610, 240, ACTIVE)
        app.press("b")
        self.assertEqual(process_read(app.process, app.process.stdout.readline, "scripted back line"), "back\n")
        say("nonsense", "x")
        self.assertEqual(process_read(app.process, app.process.stdout.readline, "scripted error line"), "error\n")
        say("confirm", "Sure?", "Really.", "YES", "NO")
        self.wait_pixel(app, 95, 240, PANEL)
        app.press("a")
        self.assertEqual(process_read(app.process, app.process.stdout.readline, "scripted confirm line"), "yes\n")
        app.process.stdin.close()
        app.process.stdout.close()
        self.assertEqual(app.end(), 0)

    def test_from_cpp(self):
        subprocess.run([shutil.which("clang++") or "g++", "-x", "c++", "-fsyntax-only", "-Wall", "-Werror",
                        str(KIT / "bird-kit.h")], check=True)


if __name__ == "__main__":
    unittest.main()
