#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that each tour picture still shows its named video frame."""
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
import sys
for number in range(8):
    tile = bytes(c % 256 for x in range(720 * 16)
                 for c in (x + number * 30, 240 - x // 5, number * 16 + x // 13, 0))
    sys.stdout.buffer.write(tile * 30)
print("frame 7 last\\nframe 0 first\\nframe 3 middle\\nframe 3 copy\\nframe 7 copy", file=sys.stderr)
print("filmed 8 frames", file=sys.stderr)
sys.exit(int(sys.argv[2]))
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

    # Host checks compare decoded frames. A small change anywhere in the
    # YUV picture must survive compression, even between two named frames.
    os.environ["BIRD_TEST_FIXTURES"] = tmp
    assert demo.record(film, root, "0", video) == said
    raw = subprocess.run([film, root, "0"], capture_output=True, check=True).stdout
    decode = ["ffmpeg", "-loglevel", "error", "-threads", "1"]
    output = ["-pix_fmt", "yuv420p", "-threads", "1", "-f", "rawvideo", "-"]
    expected = subprocess.check_output([*decode, "-f", "rawvideo", "-pix_fmt", "bgr0",
                                        "-s", "720x480", "-r", "30", "-i", "-", *output], input=raw)
    assert len(expected) == 8 * 720 * 480 * 3 // 2
    assert subprocess.check_output([*decode, "-i", video, *output]) == expected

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
        try:
            demo.record(film, root, "0", video)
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

print("ok - named frames, repeated labels, missing pictures and menu failures")
