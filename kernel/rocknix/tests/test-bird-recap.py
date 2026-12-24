#!/usr/bin/env python3
"""Last time (docs/LAST_TIME.md) and Keep this song (docs/KEEP_SONG.md).

recap-host.c and song-host.c run the two headers with stand-ins for RetroArch.
The patch is checked for where it hooks in. The real frontend is
tools/system/check-handover.py and check-song.py.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"

patch = (SYSTEM/"bird-song.patch").read_text()
added = "\n".join(l[1:] for l in patch.splitlines() if l.startswith("+"))
# With both switches off a frame pays for one countdown and one test.
hook = added[added.index("if (--bird_recap_due <= 0"):added.index("return;")]
assert "data != RETRO_HW_FRAME_BUFFER_VALID" in hook and "bird_song_on() && !bird_song_picture" in hook
# The film waits for the state, and nothing of it is read before.
at = patch.index("+         bird_recap_read(")
assert "bird_pair_check(" in patch[:at].splitlines()[-1]
resume = (SYSTEM/"bird-resume.h").read_text()
assert resume.index("bird_recap_ready(") > resume.index("Resume applied")
apps = (SYSTEM/"apps.sh").read_text()
assert "$recipe/bird-song.patch" in apps and "$recipe/bird-recap.h" in apps and "$recipe/bird-song.h" in apps

if sys.platform != "linux":
    print("SKIP: the ring needs Linux")
    sys.exit(77)
compiler = shutil.which("clang") or shutil.which("gcc")
if not compiler:
    print("SKIP: no C compiler")
    sys.exit(77)
for name in ("recap-host", "song-host"):
    with tempfile.TemporaryDirectory(prefix="bird-recap.") as tmp:
        program = Path(tmp)/name
        base = [compiler, "-std=gnu11", "-D_GNU_SOURCE", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                "-Wno-unused-parameter", f"-I{SYSTEM}", str(ROOT/f"kernel/rocknix/tests/{name}.c"), "-o", str(program)]
        libs = ["-lz", "-pthread"] if name == "song-host" else []
        if libs and subprocess.run([compiler, "-E", "-include", "zlib.h", "-xc", "/dev/null"],
                                   capture_output=True).returncode:
            print("skip - the song test needs zlib's headers")
            continue
        clean = [*base, "-fsanitize=address,undefined", "-fno-sanitize-recover=all", *libs]
        if subprocess.run(clean, capture_output=True).returncode:   # no sanitizers here
            subprocess.run([*base, *libs], check=True)
        for folder in ("run", "card"):
            (Path(tmp)/folder).mkdir()
        done = subprocess.run([program], cwd=tmp, text=True, capture_output=True, timeout=60,
                              env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0"))
        assert done.returncode == 0, (name, done.stdout[-600:], done.stderr[-2000:])
print("bird-recap: films, songs and the patch passed")
