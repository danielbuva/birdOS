#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the display reader and the serial report before using the board."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parents[3] / 'tools/a53/first-picture'
sys.path.insert(0, str(here))
import compare
import pictures


def sample():
    sections = []
    for name, start in compare.CASES:
        case = f"{name} {start}"
        sections.append(f"""BEGIN {case}
MEM menu Rss: 240
Pss: 210
INSTRUCTIONS 123456 waits=12 sample=13
press 2 menu=7 digest=11223344
scan 100 at=101 seq=50 buffer=8 sig=aaaaaa00 colors=ff0000,00ff00,0000ff inner=255 lit=50 wrong=0
picture 100 sampled=101 sig=aaaaaa00
MEM play Rss: 5000
Pss: 4800
END {case} 0""")
    return "\n".join([*sections, 'DONE', ''])


def rejects(before, broken, *, recovery=False):
    try:
        compare.compare(before, compare.read(broken, recovery=recovery))
    except ValueError:
        return
    raise AssertionError("accepted incomplete or changed launch")


def check_flip(folder):
    """Run the actual event hook on a synthetic driver in a private directory."""
    source = folder / 'gfx/drivers_context/drm_ctx.c'
    source.parent.mkdir(parents=True)
    source.write_text("""static void drm_flip_handler(int fd, unsigned frame,
      unsigned sec, unsigned usec, void *data)
{
   (void)fd;
   *(bool*)data = false;
}
struct buffer { unsigned fb_id; };
static void queue(struct buffer *fb)
{
   if (drmModePageFlip(g_drm_fd, g_crtc_id, fb->fb_id, 1) != 0)
      assert(0);
}
""")
    edit = [sys.executable, '-B', here / 'observe-flip.py']
    subprocess.run(edit, cwd=folder, check=True)
    assert subprocess.run(edit, cwd=folder, capture_output=True).returncode != 0
    code = source.read_text()
    assert code.count('"/run/bird/first-picture"') == 1
    source.write_text(code.replace('"/run/bird/first-picture"', '"report"'))
    for check in ("flip", "resume"):
        if check == "resume":
            (folder / "runloop.c").write_text("""static void apply(void)
{
      bird_resume_apply();
}
""")
            (folder / "gfx/video_driver.c").write_text("""void video_driver_frame(const void *data, unsigned width,
      unsigned height, size_t pitch)
{
   (void)width;
   (void)height;
   (void)pitch;
}
""")
            (folder / "gfx/drivers").mkdir()
            (folder / "gfx/drivers/gl3.c").write_text("""static void draw(uint64_t frame_count)
{
   struct gl3_filter_chain_texture texture;
   (void)texture;
}
""")
            edit = [sys.executable, "-B", here / "observe-resume.py"]
            subprocess.run(edit, cwd=folder, check=True)
            assert subprocess.run(edit, cwd=folder, capture_output=True).returncode != 0
        binary = folder / check
        flags = ["-DTEST_RESUME"] if check == "resume" else []
        subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", *flags,
                        "-I", folder, here / "check-flip.c", "-o", binary], check=True)
        for case in ("pipe", "file", "link"):
            subprocess.run([binary, case], cwd=folder, check=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        check_flip(folder)
        binary = folder / 'reader'
        subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                        '-I', here, here / 'check-pixels.c', '-o', binary], check=True)
        subprocess.run([binary], check=True)
        pictures.ps(folder / 'demo.cue')
        data = (folder / 'demo.bin').read_bytes()
        assert len(data) == 64 * 2352
        assert data[16 * 2352 + 25:16 * 2352 + 30] == b'CD001'
        assert data.count(b'PS-X EXE') == 1
        assert 'FILE "demo.bin" BINARY' in (folder / 'demo.cue').read_text()
    log = sample()
    result = compare.read(log)
    with redirect_stdout(StringIO()) as stream:
        compare.compare(result, result)
    assert len(stream.getvalue().splitlines()) == 9
    for old, new in [('DONE', ''), ('END PS cold 0', 'END PS cold 3'),
                     ('INSTRUCTIONS', 'count'), ('GB cold', 'GB again'),
                     ('11223344', 'aaaaaa00'), ('inner=255', 'inner=0'),
                     ('waits=12', 'waits=0'), ('sampled=101', 'sampled=99'),
                     ('00ff00', 'ff0000'), ('menu Rss', 'game Rss'),
                     ('123456', '0'), ('aaaaaa00', 'bbbbbb00'),
                     ('wrong=0', 'wrong=1'), ('buffer=8', 'buffer=7'), ('menu=7', 'menu=0'),
                     ('sample=13', 'sample=0'), ('colors=', 'r='),
                     ('END GB', 'FAIL\nEND GB')]:
        rejects(result, log.replace(old, new))
    failure = ("bird-start simulated graphics allocation failure\n"
               "bird-start simulated refused page flip\n"
               "bird-start recovered by initial commit\n")
    recovered = log.replace("END ", failure + "END ")
    assert compare.read(recovered, recovery=True) == result
    rejects(result, recovered)
    rejects(result, log, recovery=True)
    for event in failure.splitlines(keepends=True):
        rejects(result, recovered.replace(event, "", 1), recovery=True)
        rejects(result, recovered.replace(event, event * 2, 1), recovery=True)
    rejects(result, recovered.replace(failure, "".join(reversed(failure.splitlines(keepends=True))), 1),
            recovery=True)
    print('ok: game pixels, CD image, complete matching runs and recovery')


if __name__ == '__main__':
    main()
