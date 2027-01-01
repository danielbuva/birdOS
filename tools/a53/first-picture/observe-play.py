#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Add a bounded input replay to a disposable game process, or compare its logs."""
import argparse
from pathlib import Path
import re

# Start, Right, A, B on the first joypad. The intervals are one-based, end exclusive.
PULSES = ((10, 15, 3), (30, 45, 7), (65, 70, 8), (78, 83, 0), (90, 96, 3),
          (174, 182, 3), (190, 196, 8), (254, 259, 3), (271, 276, 8))
PRESS = {i: 1 << bit for start, end, bit in PULSES for i in range(start, end)}
WINDOWS = (104, 296)
FIELDS = ("step", "restored", "buttons", "callbacks", "width", "height",
          "pixels", "RAM", "audio frames", "audio")
ROW = re.compile(r"(\d+) ([01]) ([0-9a-f]{1,4}) (\d+) (\d+) (\d+) "
                 r"([0-9a-f]{16}) ([0-9a-f]{16}) (\d+) ([0-9a-f]{16})", re.ASCII)
HARDWARE = (1 << 64) - 1


def instrument(source, steps):
    if "lab_play_begin" in source or steps not in WINDOWS:
        raise ValueError("already instrumented or unsupported window")
    start = "/**\n * core_init_libretro_cbs:"
    table = ", ".join(str(PRESS.get(i, 0)) for i in range(steps + 1))
    lab = (f"#define LAB_STEPS {steps}\n"
           f"static const unsigned lab_press[LAB_STEPS + 1] = {{ {table} }};\n"
           + Path(__file__).with_name("play.h").read_text() + "\n")
    setter = "   runloop_st->current_core.retro_set_"
    apply = "      bird_resume_apply();"
    run = "   current_core->retro_run();"
    for old, new in (
        (start, lab + start),
        (setter + "video_refresh(video_driver_frame);", setter + "video_refresh(lab_video);"),
        (setter + "audio_sample(audio_driver_sample);", setter + "audio_sample(lab_sample);"),
        (setter + "audio_sample_batch(audio_driver_sample_batch);", setter + "audio_sample_batch(lab_batch);"),
        (setter + "input_state(state_cb);", "   lab_play_input = state_cb;\n" + setter + "input_state(lab_pad);"),
        (apply, apply + "\n      lab_loaded = bird_resume == BIRD_RESUME_IDLE ? 1 : 2;"),
        (run, "   lab_play_begin();\n" + run + "\n   lab_play_end(current_core);"),
    ):
        if source.count(old) != 1:
            raise ValueError(f"unexpected runloop.c at {old!r}")
        source = source.replace(old, new)
    return source


def parse(lines, steps, resume, n64_pattern):
    if steps not in WINDOWS or len(lines) != steps or (n64_pattern and steps != 104):
        raise ValueError(f"need a complete window of {steps} steps")
    rows = []
    for n, line in enumerate(lines, 1):
        match = ROW.fullmatch(line)
        if not match:
            raise ValueError(f"malformed record at step {n}")
        row = tuple(int(s, 16 if i in (2, 6, 7, 9) else 10)
                    for i, s in enumerate(match.groups()))
        step, loaded, buttons, calls, w, h, pixels, memory, frames, audio = row
        if step != n or loaded != (resume and n > 2):
            raise ValueError(f"wrong step or restore at step {n}")
        if buttons and buttons != PRESS.get(n):
            raise ValueError(f"unexpected button at step {n}")
        if calls != 1 or not w or not h or (n64_pattern and pixels != HARDWARE):
            raise ValueError(f"need one valid video callback at step {n}")
        if bool(memory) != (pixels == HARDWARE and n % 16 == 0):
            raise ValueError(f"unexpected or missing RAM sample at step {n}")
        if not frames and audio != 14695981039346656037:
            raise ValueError(f"invalid empty audio at step {n}")
        rows.append(row)
    if not any(r[6] for r in rows[2 if resume else 0:]):
        raise ValueError("no new video in the window")
    if any(r[6] == HARDWARE for r in rows) and not any(r[7] for r in rows):
        raise ValueError("no RAM sample for hardware output")
    input_read, audio_sent = any(r[2] for r in rows), any(r[8] for r in rows)
    if n64_pattern:
        if input_read or audio_sent:
            raise ValueError("unexpected input or sound from test cartridge")
    elif not (input_read and audio_sent):
        raise ValueError("missing button or audio coverage")
    return rows


def compare(before, after, steps, resume, n64_pattern=False):
    left, right = (parse(lines, steps, resume, n64_pattern) for lines in (before, after))
    for n, (a, b) in enumerate(zip(left, right), 1):
        if a != b:
            diff = ", ".join(name for name, x, y in zip(FIELDS, a, b) if x != y)
            raise ValueError(f"first difference at step {n} in {diff}")
    return (f"{steps} equal steps, {sum(bool(r[2]) for r in left)} with test input, "
            f"{sum(r[8] for r in left)} audio frames, {sum(bool(r[7]) for r in left)} RAM samples")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    edit = commands.add_parser("instrument", help="edit runloop.c in a disposable RetroArch tree")
    check = commands.add_parser("compare", help="compare complete logs with identical starting data")
    for p in (edit, check):
        p.add_argument("steps", type=int, choices=WINDOWS)
    check.add_argument("mode", choices=("fresh", "resume"))
    check.add_argument("before", type=Path)
    check.add_argument("after", type=Path)
    check.add_argument("--n64-pattern", action="store_true", help="the silent N64 test cartridge only")
    args = parser.parse_args()
    try:
        if args.action == "instrument":
            path = Path("runloop.c")
            path.write_text(instrument(path.read_text(), args.steps))
        else:
            print(compare(args.before.read_text().splitlines(), args.after.read_text().splitlines(),
                          args.steps, args.mode == "resume", args.n64_pattern))
    except (OSError, ValueError) as error:
        parser.error(str(error))
