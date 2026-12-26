#!/usr/bin/env python3
"""The photo viewer: sizes, turning, damaged files and what happens to the workers.
Uses this computer's image libraries. The HEIC part needs libheif and heif-enc too."""
import os
import pathlib
import shutil
import struct
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
PHOTOS = ROOT / "apps/photos"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
WORK = pathlib.Path(tempfile.mkdtemp(prefix="bird-photos-"))
KIT = [str(ROOT / "apps/kit" / f) for f in ("bird-kit.c", "qrcodegen.c")]
RED, GREEN, BLUE, WHITE = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)

# Makes the JPEGs, so no image package is needed for Python.
MAKE_JPEG = r"""
#include <stdio.h>
#include <stdlib.h>
#include <jpeglib.h>
/* w h quality progressive OUT < rgb */
int main(int argc, char **argv)
{
    (void)argc;
    int w = atoi(argv[1]), h = atoi(argv[2]);
    unsigned char *row = malloc(w * 3);
    struct jpeg_compress_struct c;
    struct jpeg_error_mgr e;
    c.err = jpeg_std_error(&e);
    jpeg_create_compress(&c);
    FILE *f = fopen(argv[5], "w");
    jpeg_stdio_dest(&c, f);
    c.image_width = w; c.image_height = h; c.input_components = 3; c.in_color_space = JCS_RGB;
    jpeg_set_defaults(&c);
    jpeg_set_quality(&c, atoi(argv[3]), TRUE);
    if (atoi(argv[4])) jpeg_simple_progression(&c);
    jpeg_start_compress(&c, TRUE);
    while (c.next_scanline < c.image_height && fread(row, 3, w, stdin) == (size_t)w) jpeg_write_scanlines(&c, &row, 1);
    jpeg_finish_compress(&c);
    return fclose(f);
}
"""


def skip(why):
    shutil.rmtree(WORK)
    print("SKIP: " + why)
    sys.exit(77)


def cc(*words, check=True):
    return subprocess.run([CC, "-g", "-O1", "-std=gnu11", "-Wall", "-Wextra", *map(str, words)], check=check,
                          capture_output=not check).returncode == 0


if sys.platform != "linux" or not CC:
    skip("the photo viewer needs Linux and a compiler")
WORK.chmod(0o755)           # the workers give up root, as on the handheld
(WORK / "bin").mkdir()
for name, code in (("stb_image.h", "typedef unsigned char stbi_uc;"), ("make.c", MAKE_JPEG)):
    (WORK / name).write_text(code)
# GIF and BMP come from one header that few computers have. Without it they count as damaged.
(WORK / "stb_image.h").write_text("""#include <stdlib.h>
static int stbi_info_from_memory(const unsigned char *d, int n, int *w, int *h, int *c)
{ (void)d; (void)n; (void)w; (void)h; (void)c; return 0; }
static unsigned char *stbi_load_from_memory(const unsigned char *d, int n, int *w, int *h, int *c, int k)
{ (void)d; (void)n; (void)w; (void)h; (void)c; (void)k; return NULL; }
static void stbi_image_free(void *p) { free(p); }
""")
if not cc("-o", WORK / "make", WORK / "make.c", "-ljpeg", check=False) or not cc(
        "-Werror", "-DPHOTOS_NO_LIMIT", "-fsanitize=address,undefined", "-I", WORK, "-o", WORK / "bin/photos",
        *(PHOTOS / f for f in ("photos.c", "decode.c", "scale.c")), *KIT, "-ljpeg", "-lpng", "-lwebp", check=False):
    skip("needs libjpeg-turbo, libpng and libwebp to build against")
HEIC = shutil.which("heif-enc") and cc("-o", WORK / "bin/photos-heic", PHOTOS / "heic.c", PHOTOS / "scale.c",
                                       "-lheif", check=False)


def tearDownModule():
    shutil.rmtree(WORK)


def quarters(w, h):
    """Red and green above, blue and white below: any wrong turn shows."""
    top = bytes(RED) * (w // 2) + bytes(GREEN) * (w - w // 2)
    low = bytes(BLUE) * (w // 2) + bytes(WHITE) * (w - w // 2)
    return top * (h // 2) + low * (h - h // 2)


def jpeg(path, w, h, pixels=None, quality=92, progressive=0):
    subprocess.run([WORK / "make", str(w), str(h), str(quality), str(progressive), path], check=True,
                   input=pixels or quarters(w, h))


def png(path, w, h, pixels, alpha=False):
    size = 4 if alpha else 3
    rows = b"".join(b"\0" + pixels[y * w * size:(y + 1) * w * size] for y in range(h))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6 if alpha else 2, 0, 0, 0)) +
                     chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))


def exif(path, orientation, small=b""):
    """Puts a camera's notes in front of a finished JPEG."""
    data = path.read_bytes()
    first = struct.pack("<HHHII", 1, 0x112, 3, 1, orientation) + struct.pack("<I", 26 if small else 0)
    second = struct.pack("<H", 2) + struct.pack("<HHII", 0x201, 4, 1, 56) + \
        struct.pack("<HHII", 0x202, 4, 1, len(small)) + struct.pack("<I", 0) if small else b""
    tiff = b"II*\0" + struct.pack("<I", 8) + first + second + small
    body = b"Exif\0\0" + tiff
    path.write_bytes(data[:2] + b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body + data[2:])


class Photos(unittest.TestCase):
    def setUp(self):
        self.media = pathlib.Path(tempfile.mkdtemp(prefix="bird-photos-media-"))
        self.media.chmod(0o755)
        self.folder = self.media / "Photos"
        self.folder.mkdir()
        self.app = None

    def tearDown(self):
        if self.app and self.app.process.poll() is None:
            self.app.process.kill()
            process_wait(self.app.process, "killed photo fixture exit")
        shutil.rmtree(self.media)

    def open(self, *words, app=WORK, **options):
        self.app = App([str(WORK / "bin/photos"), *words],
                       env={"BIRD_MEDIA": str(self.media), "BIRD_ROMS": str(self.media),
                            "BIRD_APP": str(app), "HOME": str(self.media),
                            "BIRD_START_PICTURE": str(self.media / "start.rgb")}, **options)

    def pixel(self, x, y):
        at = (y * 720 + x) * 4
        blue, green, red = self.app.pixels()[at:at + 3]
        return red, green, blue

    def until(self, x, y, color, seconds=8):
        end = time.time() + seconds
        while time.time() < end:
            if all(abs(a - b) < 40 for a, b in zip(self.pixel(x, y), color)):
                return
            time.sleep(0.02)
        self.fail(f"{x},{y} is {self.pixel(x, y)}, not {color}")

    def leave(self, presses=2):
        for _ in range(presses):
            self.app.press("b")
        self.assertEqual(self.app.end(), 0)

    def workers(self):
        return subprocess.run(["pgrep", "-P", str(self.app.process.pid)], capture_output=True, text=True).stdout.split()

    def picture_maps(self, expected):
        maps = pathlib.Path(f"/proc/{self.app.process.pid}/maps")
        end = time.monotonic() + 3
        while (seen := maps.read_text().count("/memfd:photos ")) != expected:
            if time.monotonic() > end:
                self.fail(f"{seen} picture mappings, expected {expected}")
            time.sleep(0.02)

    def look(self, upper_left, upper_right, lower_left, lower_right, x=(180, 540), y=(100, 380)):
        for at, color in (((x[0], y[0]), upper_left), ((x[1], y[0]), upper_right),
                          ((x[0], y[1]), lower_left), ((x[1], y[1]), lower_right)):
            self.until(*at, color)

    def test_all_eight_orientations(self):
        r, g, b, w = RED, GREEN, BLUE, WHITE
        shown = {1: (r, g, b, w), 2: (g, r, w, b), 3: (w, b, g, r), 4: (b, w, r, g),
                 5: (r, b, g, w), 6: (b, r, w, g), 7: (w, g, b, r), 8: (g, w, r, b)}
        for orientation in shown:
            jpeg(self.folder / f"{orientation}.jpg", 1200, 1200)
            exif(self.folder / f"{orientation}.jpg", orientation)
        self.open()
        self.app.press("a")
        for orientation, colors in shown.items():
            with self.subTest(orientation=orientation):
                self.look(*colors, x=(200, 520))
            self.app.press("right")
        self.leave()

    def test_a_big_one_zooms_and_turns(self):
        jpeg(self.folder / "big.jpg", 4000, 3000)
        self.open()
        self.app.press("a")
        self.look(RED, GREEN, BLUE, WHITE)
        self.until(20, 100, (0, 0, 0))          # 640 pixels of the 720
        self.app.press("a")
        self.until(20, 100, RED)
        self.assertEqual(self.app.process.poll(), None)
        for _ in range(12):
            self.app.press("right", settle=0.01)
        self.until(150, 100, GREEN)          # the right edge has arrived
        self.app.press("a")
        self.app.press("b")                     # the whole picture again
        self.look(RED, GREEN, BLUE, WHITE)
        self.app.press("y")                     # a turn to the right: 360 wide
        self.look(BLUE, RED, WHITE, GREEN, x=(200, 520))
        self.leave()

    def test_the_small_one_inside_comes_first(self):
        # The one inside is another picture, so it can be told apart. The big one is slow.
        inside = self.media / "inside.jpg"
        jpeg(inside, 160, 120, bytes(WHITE) * 160 * 120)
        jpeg(self.folder / "a.jpg", 6000, 4500, progressive=1)
        exif(self.folder / "a.jpg", 1, inside.read_bytes())
        self.open()
        self.until(60, 100, WHITE)              # the grid needs only that one
        self.app.press("a", settle=0)
        self.until(180, 100, RED)
        self.leave()

    def test_ahead(self):
        for i in range(4):
            jpeg(self.folder / f"{i}.jpg", 2000, 1500, bytes((RED, GREEN, BLUE, WHITE)[i]) * 2000 * 1500)
        self.open()
        self.app.press("a")
        self.until(360, 200, RED)
        deadline = time.time() + 5
        while self.workers() and time.time() < deadline:
            time.sleep(0.02)
        self.app.press("right", settle=0.03)
        self.until(360, 200, GREEN, 0.05)
        self.leave()

    def test_decoder_deadline(self):
        # Check the alarm after exec and deliver it without waiting a minute.
        (self.media / "bin").mkdir()
        source = self.media / "deadline.c"
        source.write_text(r"""
#include <signal.h>
#include <unistd.h>
int main(void)
{
    if (alarm(0) && write(1, "armed", 5) == 5)
        raise(SIGALRM);
    pause();
}
""")
        cc("-o", self.media / "bin/photos-heic", source)
        (self.folder / "a.heic").write_bytes(b"\0\0\0\x18ftypheic")
        (self.folder / "b.jpg").touch()
        png(self.folder / "c.png", 300, 200, bytes(BLUE) * 300 * 200)
        with tempfile.TemporaryFile() as marker:
            self.open(str(self.folder / "a.heic"), app=self.media, stdout=marker)
            end = time.monotonic() + 5
            band = slice(195 * 2880, 230 * 2880)
            while not marker.tell() or self.workers() or not any(self.app.pixels()[band]):
                self.assertLess(time.monotonic(), end)
                time.sleep(0.02)
            failed = self.app.pixels()[band]
            self.app.press("right")
            self.assertEqual(self.app.pixels()[band], failed)  # same message as a damaged file
            self.app.press("right")
            self.until(360, 200, BLUE)
            self.leave(1)

    def test_damaged_files_end_nothing(self):
        jpeg(self.folder / "1.jpg", 1600, 1200)
        whole = (self.folder / "1.jpg").read_bytes()
        png(self.folder / "2.png", 300, 200, quarters(300, 200))
        (self.folder / "3.png").write_bytes((self.folder / "2.png").read_bytes()[:60])
        (self.folder / "4.jpg").write_bytes(b"\xff\xd8\xff\xe1\xff\xffExif\0\0II*\0\xff\xff\xff\xff" + b"\0" * 40)
        (self.folder / "5.jpg").write_bytes(b"this is text")
        (self.folder / "6.jpg").touch()
        (self.folder / "7.webp").write_bytes(b"RIFF\xff\xff\xff\xffWEBPVP8 \xff\xff\xff\xff" + b"\x9d" * 30)
        (self.folder / "8.heic").write_bytes(b"\0\0\0\x18ftypheic" + b"\xff" * 60)
        (self.folder / "9.jpg").write_bytes(whole[:len(whole) // 2])
        (self.folder / "._1.jpg").write_bytes(b"what macOS leaves")
        # Says it is enormous.
        huge = bytearray((self.folder / "2.png").read_bytes())
        huge[16:24] = struct.pack(">II", 29000, 29000)
        huge[29:33] = struct.pack(">I", zlib.crc32(bytes(huge[12:29])))
        (self.folder / "10.png").write_bytes(huge)
        self.open()
        time.sleep(0.6)
        self.app.press("a", settle=0.3)
        for _ in range(9):
            self.app.press("right", settle=0.15)
        self.assertIsNone(self.app.process.poll())
        for _ in range(9):
            self.app.press("left", settle=0.05)
        self.look(RED, GREEN, BLUE, WHITE)
        self.leave()

    def test_a_small_screenshot_in_whole_steps(self):
        # Every other pixel differs. Three times as large, no pixel may be mixed.
        w, h = 240, 160
        png(self.folder / "game.png", w, h, b"".join(bytes(WHITE if (x + y) % 2 else BLUE)
                                                     for y in range(h) for x in range(w)))
        self.open()
        self.app.press("a")
        self.until(1, 1, BLUE)
        self.assertEqual([self.pixel(x, 1) for x in (0, 2, 3, 5, 6)], [BLUE, BLUE, WHITE, WHITE, BLUE])
        self.leave()

    def test_the_screen_becomes_the_start_picture(self):
        png(self.folder / "blue.png", 720, 480, bytes(BLUE) * (720 * 480))
        self.open()
        self.app.press("a")
        self.until(1, 1, BLUE)
        kept = self.media / "start.rgb"
        end = time.time() + 8
        while not kept.exists() and time.time() < end:  # until the sharp one is there
            self.app.press("select", settle=0.3)
            self.app.press("a", settle=0.3)             # YES, then the message's OK
            self.app.press("a", settle=0.3)
        self.assertEqual(kept.stat().st_size, 720 * 480 * 3)
        data = kept.read_bytes()
        # The whole picture, without the line at the bottom.
        for at in (0, (475 * 720 + 5) * 3, len(data) - 3):
            self.assertTrue(all(abs(a - b) < 8 for a, b in zip(data[at:at + 3], bytes(BLUE))), data[at:at + 3])
        self.app.press("b")
        self.app.press("b")
        self.app.press("b")
        self.app.end()

    def test_see_through_and_averaged(self):
        # Black and white in turn is grey when made smaller, not one of the two.
        w, h = 1440, 960
        png(self.folder / "1.png", w, h, (b"\0\0\0" + b"\xff\xff\xff") * (w * h // 2))
        png(self.folder / "2.png", 720, 480, (bytes(RED) + b"\0") * (720 * 480), alpha=True)
        self.open()
        self.app.press("a")
        self.until(300, 200, (127, 127, 127))
        self.app.press("right")
        self.until(300, 200, (16, 16, 16))
        self.leave()

    def test_hurrying_leaves_no_workers(self):
        for i in range(60):
            os.link(self.folder / "0.jpg", self.folder / f"{i}.jpg") if i else jpeg(self.folder / "0.jpg", 3000, 2000)
        self.open()
        for _ in range(3):
            for button in ("r1", "r1", "a", "right", "right", "a", "right", "l1", "b", "b", "b", "l1"):
                if self.app.process.poll() is None:
                    self.app.press(button, settle=0.02)
                    self.assertLessEqual(len(self.workers()), 4)
        if self.app.process.poll() is None:
            self.app.press("b")
        self.assertEqual(self.app.end(), 0)

    def test_folders_and_one_file(self):
        for name, color in (("Zoo", RED), ("Beach", BLUE)):
            (self.folder / name).mkdir()
            jpeg(self.folder / name / "1.jpg", 800, 600, bytes(color) * 800 * 600)
            jpeg(self.folder / name / "2.jpg", 800, 600, bytes(GREEN) * 800 * 600)
        self.open()
        time.sleep(0.3)
        self.picture_maps(0)                     # only the album names
        self.app.press("down")                  # Beach, then Zoo
        self.app.press("a")
        self.until(120, 120, RED)
        self.picture_maps(8)                     # thumbnails, five pictures and two zoom levels
        self.app.press("b")
        self.picture_maps(0)
        self.app.press("up")
        self.app.press("a")
        self.until(120, 120, BLUE)
        self.leave()
        self.open(str(self.folder / "Beach/2.jpg"))
        self.until(360, 200, GREEN)
        self.app.press("left")
        self.until(360, 200, BLUE)
        self.leave(1)

    def test_nothing_there(self):
        self.open()
        time.sleep(0.3)
        self.leave(1)

    def error_screen(self):
        end = time.monotonic() + 3
        while not any(self.app.pixels()[-4:]):
            self.assertIsNone(self.app.process.poll())
            self.assertLess(time.monotonic(), end)
            time.sleep(0.02)
        screen = self.app.pixels()
        self.assertGreater(len(set(screen)), 4)   # an error has more colors than a plain background
        return screen

    def test_missing_picture_does_not_open_a_neighbor(self):
        def error(path):
            self.open(str(path))
            screen = self.error_screen()
            self.leave(1)
            return screen

        missing = error(self.folder / "gone" / "one.png")
        self.assertEqual(error(self.folder / "one.png"), missing)
        png(self.folder / "other.png", 200, 200, bytes(RED) * 40000)
        self.assertEqual(error(self.folder / "one.png"), missing)

    def test_unreadable_album_does_not_hide_the_others(self):
        # The screenshots path is not a directory. Show one error, then the good album.
        (self.media / "screenshots").touch()
        png(self.folder / "one.png", 200, 200, bytes(BLUE) * 40000)
        self.open()
        self.error_screen()
        self.app.press("a")
        self.until(120, 120, BLUE)
        self.leave(1)

    @unittest.skipUnless(HEIC, "libheif and heif-enc are not here")
    def test_a_phone_picture(self):
        jpeg(self.media / "in.jpg", 2000, 1500)
        done = subprocess.run(["heif-enc", "-t", "320", "-o", self.folder / "IMG_1.HEIC", self.media / "in.jpg"],
                              capture_output=True)
        if done.returncode:
            self.skipTest("heif-enc has no encoder")
        self.open()
        self.until(60, 85, RED)
        self.app.press("a")
        self.look(RED, GREEN, BLUE, WHITE)
        self.app.press("a")
        self.until(20, 100, RED)
        self.app.press("b")
        self.app.press("y")
        self.look(BLUE, RED, WHITE, GREEN, x=(200, 520))
        (self.folder / "IMG_1.HEIC").write_bytes((self.folder / "IMG_1.HEIC").read_bytes()[:3000])
        self.leave()


if __name__ == "__main__":
    unittest.main()
