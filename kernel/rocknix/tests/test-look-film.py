#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Each tour picture shows its named frame, from a video and without one, and the
list of frames (film.c) tells two films apart by a single pixel."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/look"))
import demo

if not shutil.which("ffmpeg"):
    print("SKIP: reading a tour needs ffmpeg")
    sys.exit(77)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    film = root / "frames"
    film.write_text("""#!/usr/bin/env python3
import os, sys
listed = os.environ.get("FILM_FRAMES")
marked = os.environ.get("FILM_MARKED")
show = [7, 0, 3, 3, 7] if marked else range(8)
for number in show[:len(show) - (sys.argv[2] == "short")]:
    tile = bytes(c % 256 for x in range(720 * 16)
                 for c in (x + number * 30, 240 - x // 5, number * 16 + x // 13, 0))
    sys.stdout.buffer.write(tile * 30)
sys.stdout.flush()
if listed:
    with open(listed, "w") as lines:
        lines.writelines(f"{number:064x}\\n" for number in range(7 if sys.argv[2] == "lost" else 8))
print("frame 7 last\\nframe 0 first\\nframe 3 middle\\nframe 3 copy\\nframe 7 copy", file=sys.stderr)
print("filmed 8 frames", file=sys.stderr)
sys.exit(int(sys.argv[2]) if sys.argv[2].isdigit() else 0)
""")
    film.chmod(0o755)
    video = root / "tour.mp4"
    said = demo.record(film, root, "0", video)
    demo.pictures(video, said + "frame 3 another\n")

    def picture(name):
        return (root / (name + ".png")).read_bytes()

    # Seek independently, as the original tour did, to the first, middle and last.
    for number, name in ((0, "first"), (3, "middle"), (7, "last")):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(number / 30), "-i", video,
                        "-frames:v", "1", root / "reference.png"], check=True)
        assert picture(name) == picture("reference"), (number, name)
    assert len({picture("first"), picture("middle"), picture("last")}) == 3
    assert picture("another") == picture("middle") and picture("copy") == picture("last")

    # A test makes no video. Its pictures are the marked frames in the film's
    # colours, in the script's order: a name used again shows the later one.
    raw = subprocess.run([film, root, "0"], capture_output=True, check=True).stdout
    decode = ["ffmpeg", "-loglevel", "error", "-threads", "1", "-f", "rawvideo", "-s", "720x480"]
    output = ["-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    want = subprocess.check_output([*decode, "-pix_fmt", "bgr0", "-i", "-", "-vf", "format=yuv420p", *output], input=raw)
    size = 720 * 480 * 3
    assert len(want) == 8 * size
    quick = root / "quick"
    quick.mkdir()
    demo.look_on(film, root, "0", quick / "tour.mp4")
    assert not (quick / "tour.mp4").exists() and len((quick / "tour.frames").read_text().splitlines()) == 8
    for name, number in (("first", 0), ("middle", 3), ("last", 7), ("copy", 7)):
        shown = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", quick / f"{name}.png", *output])
        assert shown == want[number * size:][:size], name

    for wrong, said_so in (("short", "every marked frame"), ("lost", "frame count")):
        try:
            demo.look_on(film, root, wrong, quick / "tour.mp4")
        except ValueError as error:
            assert said_so in str(error), error
        else:
            raise AssertionError(f"{wrong}: a frame that is missing was accepted")
    try:
        demo.look_on(film, root, "17", quick / "tour.mp4")
    except subprocess.CalledProcessError as error:
        assert error.returncode == 17
    else:
        raise AssertionError("a failed menu produced passing pictures")

    # The sum is film.c's own, over its whole screen.
    if shutil.which("clang") and sys.platform == "linux":
        (root / "sum.c").write_text("""
#define main film_main
#include "film.c"
#undef main
#include <assert.h>
static void frame(void) { film_note_frame(), film_frames++; }
int main(void)
{
    u32 *pixels = (u32 *)(void *)film_screen, before[8], after[8], count = RG34XX_FB_BYTES / 4;
    for (u32 i = 0; i < count; i++) pixels[i] = i / 7 * 0x010203U;
    film_sum(before);
    for (u32 i = 0; i < count; i += i < 720 || i > count - 720 ? 1 : 4001)
        for (u32 bit = i % 5; bit < 24; bit += 5) {
            pixels[i] ^= 1U << bit;
            film_sum(after);
            if (!memcmp(before, after, sizeof(before))) return 3; /* one pixel, one shade */
            pixels[i] ^= 1U << bit;
        }
    pixels[99] ^= 0x40000000U; /* the panel has no use for this byte */
    film_sum(after);
    if (memcmp(before, after, sizeof(before))) return 4;
    u32 kept = pixels[720];
    pixels[720] = pixels[728], pixels[728] = kept; /* the same pixels in another order */
    film_sum(after);
    if (!memcmp(before, after, sizeof(before))) return 5;

    /* A line a frame, also for one that is the same as the last. */
    film_list = fopen(FRAMES, "w");
    frame(), frame();
    pixels[345599] ^= 1;
    frame(), frame();
    pixels[345599] ^= 1;
    frame();
    return film_frames != 5 || fclose(film_list);
}
""")
        subprocess.run(["clang", "-std=gnu11", "-O0", "-w", "-DFILM_PLAIN", f"-I{demo.HERE}",
                        f'-DFRAMES="{root}/five"', "-o", root / "sum", root / "sum.c"], check=True)
        subprocess.run([root / "sum"], check=True, timeout=120)
        lines = (root / "five").read_text().splitlines()
        assert [lines.index(line) for line in lines] == [0, 0, 2, 2, 0], lines
        assert all(len(line) == 64 for line in lines)
    else:
        print("skip - the list's sum needs clang and Linux")

    try:
        demo.pictures(video, "frame 0 real\nframe 8 missing\n")
    except ValueError as error:
        assert "every marked frame" in str(error)
    else:
        raise AssertionError("a missing frame was accepted")
    try:
        demo.record(film, root, "17", video)
    except subprocess.CalledProcessError as error:
        assert error.returncode == 17
    else:
        raise AssertionError("a failed menu produced a passing film")

    # A caller may read the markers to find out where the menu stopped.
    # An encoder failure must never publish those markers as a success.
    encoder = root / "ffmpeg"
    encoder.write_text("#!/bin/sh\ncat >/dev/null\nexit 19\n")
    encoder.chmod(0o755)
    os.environ["PATH"] = tmp + os.pathsep + os.environ["PATH"]
    with redirect_stdout(io.StringIO()) as log:
        for way in (demo.record, demo.look_on):
            try:
                way(film, root, "0", video)
            except subprocess.CalledProcessError as error:
                assert error.returncode == 19
            else:
                raise AssertionError("an encoder failure went unnoticed")
    assert not log.getvalue(), "an encoder failure published frame markers"

    encoder.write_text("#!/bin/sh\ncat >/dev/null\necho frame=7\n")
    try:
        demo.record(film, root, "0", video)
    except ValueError as error:
        assert "frame count" in str(error)
    else:
        raise AssertionError("the encoder lost a frame")

print("ok - named frames, a list of all frames, repeated labels, missing pictures and menu failures")
