#!/usr/bin/env python3
"""tools/a53/ahead: when a picture may go on screen just ahead of the panel's light.

The rule (ahead-screen.h) is tried in made-up time, where nothing depends on
this machine, and must hold for both ways of going on screen: with a flip no
single stall shorter than the reach may show two pictures, with a copy only one
that begins inside the copy may, and that one is counted. Nine broken copies of
the rule must each be found out. test-ahead-screen.py has the parts in real time.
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
