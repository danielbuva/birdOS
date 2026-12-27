#!/usr/bin/env python3
"""tools/a53/ahead: a picture drawn just ahead of the panel's light.

The rule (ahead-screen.h) is tried in made-up time, where nothing depends on
this machine, and must hold for both ways of going on screen: with a flip no
single stall shorter than the reach may show two pictures, with a copy only one
that begins inside the copy may, and that one is counted. Nine broken copies of
the rule must each be found out. Then the two lab programs play a pretend
console: the probe must tell a core that hands over a row it later changes, and
the race against a panel made from the clock must count every refresh that
showed two pictures.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
LAB = ROOT / "tools/a53/ahead"
cc = os.environ.get("CC") or shutil.which("cc")
if not sys.platform.startswith("linux") or not cc:
    print("SKIP: needs Linux and a C compiler")
    raise SystemExit(77)
STRICT = ["-O2", "-Wall", "-Wextra", "-Werror"]
WORKERS = min(2, len(os.sched_getaffinity(0)))

# Each takes the rule apart in one place. The checker has to notice every one.
BROKEN = [
    ("goes on screen without enough rows",
     "f->drawn >= ahead_must(p, now > last ? now : last) &&", "1 &&"),
    ("asks for half the rows the reach needs",
     "    return ahead_reached(p, at + p->reach + p->guard);",
     "    return ahead_reached(p, at + p->reach / 2 + p->guard);"),
    ("never counts a late row",
     "        if (ahead < p->near) {", "        if (0) {"),
    ("goes on screen after the light has started",
     "    if (now <= ahead_until(p) && f->drawn >= ahead_must", "    if (f->drawn >= ahead_must"),
    ("decides before the refresh before has read its last row",
     "    if (now < ahead_free(p))\n        return AHEAD_KEEP;\n    if (now <= ahead_until(p)",
     "    if (now <= ahead_until(p)"),
    ("asks for a flip that the panel can no longer take in time",
     "    return p->flip ? p->top - p->edge : p->top - p->guard;", "    return p->top - p->guard;"),
    ("writes a finished picture before the refresh before has read its last row",
     "    if (now < ahead_free(p))\n        return AHEAD_WAIT;", ""),
    ("forgets a run that left rows on screen and showed no picture",
     "    if (!picture)\n        f->spoiled = true;\n    return !picture;", "    return false;"),
    ("leaves rows on screen that the core took back",
     "            f->from = 0;\n            f->drawn = p->rows;\n            return AHEAD_WRITE;",
     "            return AHEAD_KEEP;"),
]

# A console of 160 by 144 that hands its rows over while it draws them. Every
# row takes fake_row_us of work. fake_lie: row 100 is handed over as something
# the finished picture does not show. fake_back: every seventh frame the rows
# are taken back, as a real core does when the picture changes shape.
CONSOLE = r"""
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "play-libretro.h"
enum { WIDE = 160, HIGH = 144 };
static retro_video_refresh_t show;
static retro_environment_t ask;
static retro_input_state_t pad;
static retro_input_poll_t poll_pad;
static void (*line)(unsigned first, unsigned count, const void *pixels, unsigned width, size_t pitch);
static unsigned strip = 1, frame, row_us, lie, back;
static uint16_t picture[HIGH][WIDE];

static unsigned option(const char *key)
{
    struct retro_variable v = { .key = key };
    return ask(RETRO_ENVIRONMENT_GET_VARIABLE, &v) && v.value ? (unsigned)atoi(v.value) : 0;
}
static void work(unsigned us)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    long long until = t.tv_sec * 1000000000ll + t.tv_nsec + us * 1000ll;
    do
        clock_gettime(CLOCK_MONOTONIC, &t);
    while (t.tv_sec * 1000000000ll + t.tv_nsec < until);
}
static void draw(unsigned row, unsigned turn)
{
    for (unsigned x = 0; x < WIDE; x++)
        picture[row][x] = (uint16_t)((frame * 131 + row * 7 + x + turn * 977) * 2654435761u >> 16);
}
void retro_set_environment(retro_environment_t f) { ask = f; }
void retro_set_video_refresh(retro_video_refresh_t f) { show = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { (void)f; }
void retro_set_input_poll(retro_input_poll_t f) { poll_pad = f; }
void retro_set_input_state(retro_input_state_t f) { pad = f; }
void retro_set_controller_port_device(unsigned port, unsigned device) { (void)port, (void)device; }
void retro_set_bird_line(void (*f)(unsigned, unsigned, const void *, unsigned, size_t)) { line = f; }
void retro_set_bird_strip(unsigned lines) { strip = lines ? lines : 1; }
void retro_init(void)
{
    enum retro_pixel_format format = RETRO_PIXEL_FORMAT_RGB565;
    ask(RETRO_ENVIRONMENT_SET_PIXEL_FORMAT, &format);
    row_us = option("fake_row_us");
    lie = option("fake_lie");
    back = option("fake_back");
}
void retro_deinit(void) {}
void retro_get_system_info(struct retro_system_info *info)
{
    *info = (struct retro_system_info){ .library_name = "Pretend", .library_version = "1", .valid_extensions = "bin" };
}
void retro_get_system_av_info(struct retro_system_av_info *av)
{
    *av = (struct retro_system_av_info){ .geometry = { WIDE, HIGH, WIDE, HIGH, 0 }, .timing = { 60, 48000 } };
}
bool retro_load_game(const struct retro_game_info *game) { (void)game; return true; }
void retro_unload_game(void) {}
void retro_run(void)
{
    poll_pad();
    pad(0, RETRO_DEVICE_JOYPAD, 0, RETRO_DEVICE_ID_JOYPAD_A);
    frame++;
    work(row_us * 10);                          /* the console's own blank */
    bool takes_back = back && frame % 7 == 3;
    for (unsigned row = 0; row < HIGH; row++) {
        work(row_us);
        draw(row, lie && row == 100);
        if (line && (row + 1) % strip == 0)
            line(row + 1 - strip, strip, picture[row + 1 - strip], WIDE, sizeof(picture[0]));
        if (takes_back && row == HIGH / 2) {
            if (line)
                line(0, 0, NULL, 0, 0);
            for (unsigned again = 0; again <= row; again++)
                draw(again, 1);
            takes_back = false;
            line = line;
        }
    }
    if (lie)
        draw(100, 0);
    show(picture, WIDE, HIGH, sizeof(picture[0]));
}
"""


def build(out, *sources, more=()):
    made = subprocess.run([cc, *STRICT, "-I", str(ROOT / "apps/player"), "-I", str(LAB), "-o", str(out),
                           *map(str, sources), *more], capture_output=True, text=True)
    assert made.returncode == 0, made.stderr
    return out


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)

    # The rule in made-up time.
    check = build(tmp / "ahead-check", LAB / "ahead-check.c")
    ran = subprocess.run([check, "400"], capture_output=True, text=True, timeout=300)
    assert ran.returncode == 0, ran.stderr
    worlds = json.loads(ran.stdout)
    calm, one, pushed, wild = worlds["calm"], worlds["one_stall"], worlds["pushed"], worlds["wild"]
    assert calm["refreshes_counted"] == 0 and calm["mixed"] == 0, calm
    assert calm["off"] <= calm["sparse_frames"] and calm["on"] > 30000, calm
    assert calm["flip_frames"] > 10000 and calm["flip_on"] == calm["flip_frames"], calm
    # One stall shorter than the reach, at any moment by the clock. With a flip nothing may be
    # counted at all. With a copy only a stall that began inside the copy is, and the checker
    # itself stops at any other: that hole is real, so it has to turn up here.
    assert one["stalls_by_the_clock"] > 10000 and one["on"] and one["off"] and one["late_flips"], one
    assert one["flip_counted"] == 0, one
    assert 0 < one["mixed"] <= one["refreshes_counted"] == one["copy_torn"], one
    assert pushed["refreshes_counted"] == 0 and pushed["mixed"] == 0 and pushed["on"] and pushed["off"], pushed
    # The wild worlds must really tear, with a flip as well, or the count has nothing to prove.
    assert 0 < wild["mixed"] <= wild["refreshes_counted"] and wild["flip_counted"] > 0, wild
    print(f"ok - the rule held on {sum(w['frames'] for w in (calm, one, pushed, wild))} made-up frames: "
          f"{one['stalls_by_the_clock']} single stalls tore nothing with a flip and {one['copy_torn']} pictures "
          f"with a copy, all counted, as were {wild['mixed']} torn refreshes under stalls of any length")

    # What one stall costs each way, for the document's table.
    ran = subprocess.run([check, "--stalls", "800"], capture_output=True, text=True, timeout=300)
    assert ran.returncode == 0, ran.stderr
    table = json.loads(ran.stdout)
    copy_torn = soon_torn = 0
    for console in table["consoles"]:
        top = console["buttons_to_top_ms"]
        assert top["copy"] < top["flip"] < top["late_reading"] < 16.7, console
        for length, cost in console["per_100_stalls"].items():
            where = (console["name"], length, cost)
            copy_torn += cost["copy_last"][1] + cost["copy_soon"][1]
            soon_torn += cost["flip_soon"][1]
            if float(length) < table["reach_ms"]:
                assert cost["flip_last"][1] == 0 and cost["flip_soon"][1] == 0, where
            if float(length) <= 1.5:        # a short stall costs a frame nothing if it goes on screen as soon as it can
                assert cost["flip_soon"][0] == 0 and cost["late_reading"] == 0, where
            # With a lead in hand: never torn here, also by a stall twice the reach, and fewer
            # repeated pictures than at the last moment.
            assert cost["flip_far"][1] == 0 and cost["flip_far"][0] <= cost["flip_last"][0], where
            if float(length) <= 0.5:
                assert cost["flip_far"][0] == 0, where
    assert copy_torn > 0 and soon_torn > 0, table
    print(f"ok - in {table['stalls']} stalls of each length none shorter than the reach showed two pictures with a "
          "flip, some did with a copy, and none of any length did with a flip that waits for a lead on the light")

    rule = (LAB / "ahead-screen.h").read_text()
    def broken(item):
        n, (what, old, new) = item
        assert rule.count(old) == 1, f"the rule no longer reads as this test expects: {what}"
        there = tmp / f"broken{n}"
        there.mkdir()
        (there / "ahead-screen.h").write_text(rule.replace(old, new))
        shutil.copy(LAB / "ahead-check.c", there)
        made = subprocess.run([cc, "-O2", "-o", str(there / "check"), str(there / "ahead-check.c")],
                              capture_output=True, text=True)
        assert made.returncode == 0, made.stderr
        ran = subprocess.run([there / "check", "400"], capture_output=True, text=True, timeout=300)
        assert ran.returncode == 1 and "ahead-check: world" in ran.stderr, f"not found out: a rule that {what}"

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(broken, enumerate(BROKEN)))
    print(f"ok - {len(BROKEN)} broken rules were each found out")

    # The probe and the race, on a pretend console.
    (tmp / "console.c").write_text(CONSOLE)
    console = build(tmp / "console.so", tmp / "console.c", more=["-shared", "-fPIC"])
    game = tmp / "game.bin"
    game.write_bytes(b"game")
    probe = build(tmp / "line-probe", LAB / "line-probe.c", more=["-ldl"])

    ran = subprocess.run([probe, console, game, "--frames", "120", "--warm", "10"], capture_output=True, text=True,
                         timeout=120)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    told = json.loads(ran.stdout)
    assert told["rows_wrong"] == 0 and told["rows_given"] >= 110 * 144, told
    ran = subprocess.run([probe, console, game, "--frames", "120", "--warm", "10", "--options", "fake_back=1"],
                         capture_output=True, text=True, timeout=120)
    assert ran.returncode == 0 and json.loads(ran.stdout)["rows_wrong"] == 0, ran.stdout + ran.stderr
    ran = subprocess.run([probe, console, game, "--frames", "120", "--warm", "10", "--options", "fake_lie=1"],
                         capture_output=True, text=True, timeout=120)
    assert ran.returncode == 1 and json.loads(ran.stdout)["rows_wrong"] >= 100, ran.stdout + ran.stderr
    print("ok - the probe passes a core that hands over its picture and catches one that changes a row afterwards")

    if subprocess.run([cc, "-E", "-"], input=b"#include <drm/drm.h>\n#include <drm/drm_mode.h>\n",
                      capture_output=True).returncode:
        print("skip - the race needs the kernel's display headers")
        raise SystemExit(0)
    race = build(tmp / "core-race", LAB / "core-race.c", more=["-ldl"])

    def play(*more):
        ran = subprocess.run([race, console, game, "--panel", "model", "--screen", "--seconds", "5", *more],
                             capture_output=True, text=True, timeout=180)
        lines = [line for line in ran.stdout.splitlines() if line.startswith("{")]
        assert lines, ran.stdout + ran.stderr
        return ran.returncode, json.loads(lines[-1])

    # However this machine stalls: every refresh that showed two pictures was counted, and
    # with a flip the two pictures were only ever used as a flip allows.
    runs = [(more, way) for more, ways in (
        (["--options", "fake_row_us=30"], ("flip far", "copy last", "flip soon")),
        (["--options", "fake_row_us=30,fake_back=1"], ("flip far", "copy soon")),
        (["--options", "fake_row_us=30", "--stall", "7/3"], ("flip last", "flip far", "copy far")),
        (["--options", "fake_row_us=30", "--strip", "8"], ("flip soon",))) for way in ways]
    heavy = [(["--options", "fake_row_us=60", "--stall", "30/11", "--reach", "0", "--allow", "0.2"],
              way) for way in ("flip last", "copy last")]

    def one(run):
        more, way = run
        commit, decide = way.split()
        return play(*more, "--commit", commit, "--decide", "8" if decide == "far" else decide)

    # Two busy consoles and their long stalls can starve the third one of
    # frames on a two-core host. Give each slow console the clock to itself.
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(one, runs + [(["--options", "fake_row_us=30,fake_lie=1"], "flip far")]))
    lie = results.pop()
    results.extend(map(one, heavy))
    runs.extend(heavy)
    for (more, way), (code, told) in zip(runs, results, strict=True):
        commit, decide = way.split()
        screen = told["screen"]
        assert code == 0 and told["end"] == "done", (more, way, told)
        assert told["commit"] == commit and told["decide"] == decide and told["flip_faults"] == 0, (more, way, told)
        assert screen["mixed_unexplained"] == 0 and screen["unjudged"] == 0, (more, way, told)
        assert screen["mixed"] <= screen["counted"], (more, way, told)
        assert told["frames"] > 100 and screen["new"] > 50, (more, way, told)
    print(f"ok - against a panel made from the clock no refresh showed two pictures without being counted "
          f"({len(runs)} runs)")

    # And the pretend screen is no rubber stamp: a row that is not the picture's is seen.
    code, told = lie
    if told["on"] - told["on_finished"] < 10:
        print("skip - no frame was shown while still drawn on this machine, so the lie had nowhere to show")
    else:
        assert code == 1 and told["screen"]["mixed_unexplained"] > 0, told
        print("ok - the pretend screen sees a row that is not the finished picture's")
