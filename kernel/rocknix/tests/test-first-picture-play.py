#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate both sides of a button, video and sound comparison."""
from pathlib import Path
import runpy

lab = Path(__file__).resolve().parents[3] / "tools/a53/first-picture"
play = runpy.run_path(str(lab / "observe-play.py"))
compare, instrument = play["compare"], play["instrument"]


def reject(call, *args):
    try:
        call(*args)
    except ValueError:
        return
    raise AssertionError("accepted invalid play comparison or source")


def sample(steps, resume=False, cartridge=False):
    rows = []
    for n in range(1, steps + 1):
        button = 0 if cartridge else play["PRESS"].get(n, 0)
        pixels = "ffffffffffffffff" if cartridge else f"{n:016x}"
        memory = n if cartridge and n % 16 == 0 else 0
        audio = "0 cbf29ce484222325" if cartridge else "512 0123456789abcdef"
        rows.append(f"{n} {int(resume and n > 2)} {button:x} 1 320 240 {pixels} {memory:016x} {audio}")
    return rows


def change(rows, step, field, value):
    broken = rows[:]
    row = broken[step - 1].split()
    row[field] = value
    broken[step - 1] = " ".join(row)
    return broken


def check_logs():
    for steps, seen in ((104, 36), (296, 60)):
        for resume in (False, True):
            good = sample(steps, resume)
            assert f"{seen} with test input" in compare(good, good, steps, resume)
            reject(compare, good, good, steps, not resume)
            for fault in (good[1:], good + good[:1], good[::-1],
                          change(good, 2, 1, "1"), change(good, 3, 1, "2"),
                          change(good, 10, 2, "80"), change(good, 21, 3, "0"),
                          change(good, 72, 4, "0"), change(good, 50, 6, "bad"),
                          change(good, 16, 7, "0000000000000001")):
                reject(compare, fault, fault, steps, resume)
            for field, value in ((2, "0"), (4, "319"), (5, "224"), (6, "0000000000000000"),
                                 (8, "511"), (9, "0123456789abcdee")):
                reject(compare, good, change(good, 10, field, value), steps, resume)
    n64 = sample(104, cartridge=True)
    assert "6 RAM samples" in compare(n64, n64, 104, False, True)
    reject(compare, n64, n64, 104, False)
    missing = change(n64, 16, 7, "0000000000000000")
    reject(compare, missing, missing, 104, False, True)
    reject(compare, n64, change(n64, 16, 7, "0000000000000020"), 104, False, True)


def check_rows():
    differences = runpy.run_path(str(lab / "rows.py"))["differences"]
    scan = "scan 10 at=12 seq=3 buffer=8 sig=11223344 inner=254"
    frame = "picture 10 sampled=12 sig=11223344"
    values = [f"{i:08x}" for i in range(64)]
    before = "\n".join((scan, "hashes " + " ".join(values), frame))
    assert not differences(before, before)
    changed = before.replace(values[61], "abcd0001").replace(values[63], "abcd0002")
    assert differences(before, changed.replace("11223344", "55667788")) == [385, 395]
    for bad in (changed, before + "\n" + before, before.replace(values[-1], ""),
                before.replace("at=12", "at=11"), before.replace("hashes", "truncated"),
                before.replace("11223344", "55667788"), before.replace(scan, "")):
        reject(differences, bad, before)


def check_source():
    source = """/**
 * core_init_libretro_cbs:
 */
   runloop_st->current_core.retro_set_video_refresh(video_driver_frame);
   runloop_st->current_core.retro_set_audio_sample(audio_driver_sample);
   runloop_st->current_core.retro_set_audio_sample_batch(audio_driver_sample_batch);
   runloop_st->current_core.retro_set_input_state(state_cb);
      bird_resume_apply();
   current_core->retro_run();
"""
    result = instrument(source, 104)
    assert result.count("current_core->retro_run();") == 1
    assert "lab_loaded = bird_resume == BIRD_RESUME_IDLE ? 1 : 2;" in result
    assert "lab_play_input = state_cb;" in result
    assert result.index("lab_play_begin();") < result.index("retro_run();") < result.index("lab_play_end(current_core);")
    reject(instrument, source, 0)
    for invalid in (source + source, source.replace("state_cb", "other"), result):
        reject(instrument, invalid, 104)


if __name__ == "__main__":
    check_logs()
    check_rows()
    check_source()
    print("play comparison and instrumentation checks passed")
