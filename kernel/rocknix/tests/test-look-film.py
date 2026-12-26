#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that each tour picture still shows its named video frame."""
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
    sys.stdout.buffer.write(bytes((number * 30, 240 - number * 27, number * 16, 0)) * (720 * 480))
print("frame 7 last\\nframe 0 first\\nframe 3 middle\\nframe 3 copy\\nframe 7 copy", file=sys.stderr)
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

print("ok - named frames, repeated labels, missing pictures and menu failures")
