#!/usr/bin/env python3
"""The last 30 seconds of a game as an MP4 (docs/CLIPS.md), without a handheld.

The driver's real register writes go to a pretend encoder that stores its blocks
as they are, the recorder's own code puts them into a ring, and the saver makes
the file. ffmpeg then has to find every picture, exactly, at its time, and the
sound beside it. The colours and the real encoder need a unit."""
import array, os, pathlib, shutil, subprocess, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parents[3]
TESTS = ROOT / "kernel/rocknix/tests"
CC = os.environ.get("CC", "cc")
WARN = ["-O2", "-std=gnu11", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/tools/system"]
W, H, MBS, SECOND = 64, 48, 12, 10**9


def skip(why):
    print("SKIP:", why)
    sys.exit(77)


if sys.platform != "linux":
    skip("the recorder and the saver are Linux programs")
if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
    skip("ffmpeg is not installed")
libs = subprocess.run(["pkg-config", "--cflags", "--libs", "libavformat", "libavcodec", "libavutil"],
                      capture_output=True, text=True)
if libs.returncode:
    skip("the FFmpeg development files are not installed")


def painted(n):
    """Picture n as clip-host.c codes it, planar 4:2:0."""
    y, u, v = bytearray(W * H), bytearray(W * H // 4), bytearray(W * H // 4)
    for mb in range(MBS):
        base = (n - (n - mb) % MBS) * 7 + mb
        x0, y0 = mb % 4 * 16, mb // 4 * 16
        for row in range(16):
            at = (y0 + row) * W + x0
            y[at:at + 16] = bytes([(base + row * 5) & 255]) * 16
        for i in range(64):
            at = (y0 // 2 + i // 8) * W // 2 + x0 // 2 + i % 8
            u[at] = (base + 256 + i) & 255
            v[at] = (base + 320 + i) & 255
    return bytes(y + u + v)


def run(*args, **more):
    return subprocess.run([str(a) for a in args], check=True, capture_output=True, **more).stdout


with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    ring, watch = tmp / "clip/ring", tmp / "WATCH"
    ring.parent.mkdir()
    paths = [f'-DCLIP_DIR="{tmp}/clip"', f'-DCLIP_WATCH="{watch}"', f'-DCLIP_OSD="{tmp}/osd"']
    run(CC, *WARN, "-Wno-unused-function", "-o", tmp / "host", TESTS / "clip-host.c")
    run(CC, *WARN, "-DCLIP_STAY", *paths, "-o", tmp / "save", ROOT / "tools/system/bird-clip-save.c",
        *libs.stdout.split())

    def save():
        return subprocess.run([tmp / "save"], env={**os.environ, "TZ": "UTC"}).returncode

    def clip(story):
        shutil.rmtree(watch, ignore_errors=True)
        lines = run(tmp / "host", ring, story).decode().split("\n")[:-1]
        shown = [tuple(map(int, line.split())) for line in lines]
        assert save() == 0, story
        files = list((watch / "Clips").iterdir())
        assert len(files) == 1, files
        (ring.parent / "saved").unlink()
        assert files[0].name.startswith("A Game_ _Two_ (Europe) 20") and files[0].suffix == ".mp4", files
        return shown, files[0]

    def pictures(file):
        times = run("ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "packet=pts_time",
                    "-of", "csv=p=0", file).decode().replace(",", "").split()
        got = subprocess.run(["ffmpeg", "-v", "error", "-i", file, "-map", "0:v", "-fps_mode", "passthrough",
                              "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"], capture_output=True, check=True)
        assert not got.stderr, got.stderr
        size = W * H * 3 // 2
        raw = [got.stdout[i:i + size] for i in range(0, len(got.stdout), size)]
        assert len(raw) == len(times), (len(raw), len(times))
        return [float(t) for t in times], raw

    def bursts(file):
        """When each burst of sound begins, in seconds of the file."""
        raw = array.array("h", run("ffmpeg", "-v", "error", "-i", file, "-map", "0:a", "-ac", "1", "-f",
                                   "s16le", "-"))
        found, quiet = [], 10**6
        for i, sample in enumerate(raw):
            if abs(sample) > 8000:
                if quiet > 4800:
                    found.append(i / 48000)
                quiet = 0
            else:
                quiet += 1
        return found, len(raw) / 48000

    def same(story, at_least, at_most):
        shown, file = clip(story)
        times, raw = pictures(file)
        kept = shown[-len(raw):]
        assert kept[0][2] == 1, "a clip starts with a whole picture"
        for (at, n, _), t, picture in zip(kept, times, raw):
            assert picture == painted(n), (story, n)
            assert abs((at - kept[0][0]) / SECOND - t) < 0.0011, (story, n, t)
        length = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file))
        assert at_least <= length <= at_most, (story, length)
        return kept, file

    # A picture each refresh for 100 s: the ring has gone round.
    kept, file = same("full", 30, 31.1)
    found, length = bursts(file)
    assert 30 <= length <= 31.2 and len(found) >= 29, (length, len(found))
    for t in found:
        off = (kept[0][0] / SECOND + t) % 1
        assert min(off, 1 - off) < 0.003, f"sound is {off:.4f} s off"
    codecs = run("ffprobe", "-v", "error", "-show_entries", "stream=codec_name,profile,level,pix_fmt",
                 "-of", "csv=p=0", file).decode()
    assert "h264,Constrained Baseline,yuv420p,32" in codecs and "aac,LC" in codecs, codecs
    head = file.read_bytes()
    assert b"ftyp" in head[:16] and b"moov" in head
    print("ok - 30 seconds, each picture exact and in time, sound beside it")

    kept, _ = same("slow", 30, 32)
    assert all(key for *_, key in kept)
    print("ok - a game with less than a picture a second")

    same("short", 4.9, 5.1)
    print("ok - a game that only just started")

    kept, file = same("silent", 30, 31.1)
    assert bursts(file)[0] == []
    print("ok - no sound at all")

    shown, file = clip("still")
    times, raw = pictures(file)
    length = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file))
    assert raw[-1] == painted(shown[-1][1]) and 30 <= length <= 31.1 and times[-1] < 0.1, (length, times)
    print("ok - a picture that stood still for a minute")

    shutil.rmtree(watch)
    run(tmp / "host", ring, "empty")
    assert save() == 1 and not watch.exists()
    ring.unlink()
    assert save() == 1 and not watch.exists()
    print("ok - nothing to save makes no file")

    import fcntl
    run(tmp / "host", ring, "short")
    with open(ring.parent / "save.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert save() == 2
    print("ok - a second press while one is being written, in this game or the next")

    # After the game nobody else would list it in Watch.
    lister = tmp / "python3"
    lister.write_text(f"#!/bin/sh\necho \"$1\" >{tmp}/listed\n")
    lister.chmod(0o755)
    text = (ROOT / "tools/system/bird-clip-save.c").read_text().replace('"/usr/bin/python3"', f'"{lister}"')
    (tmp / "after.c").write_text(text)
    group = tmp / "group"
    group.mkdir()
    (group / "cgroup.procs").touch()
    run(CC, *WARN, *paths, f'-DCLIP_GROUP="{group}"', '-DLIBRARY_INDEX="index"', "-o", tmp / "after", tmp / "after.c",
        *libs.stdout.split())
    for playing in (True, False):
        (tmp / "osd").write_text("none\n") if playing else (tmp / "osd").unlink()
        run(tmp / "host", ring, "short")
        assert subprocess.run([tmp / "after"], timeout=10).returncode == 0
        end = time.time() + 20
        while time.time() < end and not (ring.parent / "saved" if playing else tmp / "listed").exists():
            time.sleep(0.05)
        time.sleep(0.2)
        assert (ring.parent / "saved").exists() == playing and (tmp / "listed").exists() != playing
        (ring.parent / "saved").unlink(missing_ok=True)
        assert (group / "cgroup.procs").read_text() == "0", "it stays in the game's group"
    print("ok - it leaves the game's group, and Watch gets it with the game open or over")

    average, worst, calm = map(int, run(tmp / "host", "rate").split())
    assert average < 400000 * 1.1 and worst < 44 and calm == 22, (average, worst, calm)
    print("ok - a wild game stays within the ring's rate, a calm one gets sharp")

    # The owner's side, cut out of bird-run.h: a recorder nobody can kill must not hold the menu.
    owner = (ROOT / "tools/system/bird-run.h").read_text()
    owner = owner[owner.index("#ifndef CLIP\n"):owner.index("/* The port, its compositor and its record belong")]
    (tmp / "owner.c").write_text(f"""
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
#define BIRD_RUN "{tmp}"
#define STATE_DIR "{tmp}"
#define CLIP "/bin/sleep"
enum {{ RETROARCH, PSP, DS, PORT, PLAYER_APP }};
struct game {{ int app; const char *path; }};
static int stuck, waits, kills;
static pid_t spawn(char *const args[]) {{ pid_t p = fork(); if (!p) {{ execv(args[0], args); _exit(127); }} return p; }}
static pid_t pretend_wait(pid_t p, int *s, int how) {{ waits++; return stuck ? how & WNOHANG ? 0 : (abort(), 0) : waitpid(p, s, how); }}
static int pretend_kill(pid_t p, int s) {{ kills++; return kill(p, s); }}
#define waitpid pretend_wait
#define kill pretend_kill
{owner}
int main(void)
{{
    struct game game = {{ RETROARCH, "9" }}, film = {{ PLAYER_APP, "9" }};
    if (clip_start(&game) != -1) return 1;
    close(open(STATE_DIR "/clips", O_CREAT | O_WRONLY, 0600));
    if (clip_start(&film) != -1) return 2;
    pid_t p = clip_start(&game);
    if (p <= 0) return 3;
    kill(p, SIGTERM);
    clip_stop(p);
    if (kills != 1 || !access(CLIP_STUCK, F_OK)) return 4;
    p = clip_start(&game);
    clip_stop(p);             /* deaf to TERM, but KILL works */
    if (kills != 2 || !access(CLIP_STUCK, F_OK)) return 5;
    p = clip_start(&game);
    stuck = 1;
    clip_stop(p);
    if (kills != 3 || access(CLIP_STUCK, F_OK) || !access(BIRD_RUN "/clip/ring", F_OK)) return 6;
    return clip_start(&game) != -1 ? 7 : 0;
}}
""")
    run(CC, *WARN, "-o", tmp / "owner", tmp / "owner.c")
    ring.touch()
    assert subprocess.run([tmp / "owner"], timeout=10, capture_output=True).returncode == 0
    print("ok - a recorder that can't be killed holds nobody and stays off")

    # The trial that a unit runs once, against an encoder that knows RGB as 13.
    run(CC, *WARN, "-o", tmp / "trial", TESTS / "clip-trial-host.c", *libs.stdout.split())
    table = run(tmp / "trial").decode()
    assert table.splitlines()[-1].startswith("best: 0x68000000 160  0.") and "BT.601" in table.splitlines()[-1], table
    print("ok - the trial finds the encoder's word for RGB")
