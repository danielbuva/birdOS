#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Real trace formats and the KMS loop, without any private recording."""
import gzip
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53/press"))
import observe
import replay
import swaps
import frame_clock as clock


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"accepted bad input to {fn.__name__}")


def read(path, kind):
    return list(replay.frames(path, kind, 1500, 70, 300))


def formats(d):
    p = d / "frame-clock"
    clock.create(p)
    with p.open("r+b") as f:
        f.write(clock.HEADER.pack(1, 3, 0, 0, 2, 3, 50, 51))
        for i in range(3):
            f.write(clock.FRAME.pack(10*i+4, 10*i+12, 7, 2, int(not i), int(i == 1)))
    real, duplicate, none = read(p, "clock")
    assert real == (7, 1500000, 70000, 300000, 0)
    assert duplicate == none == (7, 0, 70000, 300000, 1)
    with p.open("r+b") as f:
        f.seek(clock.HEADER.size)
        f.write(clock.FRAME.pack(4, 12, 7, 2, 2, 0))
    reject(read, p, "clock")
    assert next(replay.frames(p, "clock", 1500, 70, 300, True)) == (7, 3000000, 70000, 300000, 2)
    with p.open("r+b") as f:
        f.write(clock.HEADER.pack(1, 3, 0, 1, 2, 3, 50, 51))
    reject(read, p, "clock")

    p = d / "swaps.log"
    with p.open("wb") as f:
        f.write(struct.pack("<Q", 2))
        for args in [(10, 3, 0, 0), (12, 6, 0, 0)]:
            f.write(struct.pack("<QQII", *args))
        f.truncate(8 + 24 * 40000)
    assert read(p, "swaps") == [(3, 1500000, 70000, 300000, 0)]
    p.write_bytes(p.read_bytes()[:-1])
    reject(read, p, "swaps")

    p = d / "sample.gz"
    p.write_bytes(gzip.compress(b"[20, 30, 42]"))
    assert [r[0] for r in read(p, "stamps")] == [10, 12]
    assert [r[0] for r in read(p, "intervals")] == [20000000, 30000000, 42000000]
    for raw in (b"[22, 3]", b"[null]", b"[false]", b"[2.2]", b"[NaN]"):
        p.write_bytes(gzip.compress(raw))
        reject(read, p, "stamps")
    p = d / "costs"
    row = "100 150 180 200 350 350 -100 300"
    p.write_text(f"{replay.COLUMNS}\n{row}\nend 1\n")
    assert read(p, "costs") == [(30, 20, 50, 300000, 0)]
    for bad in [row.replace("180 200", "180 0"), row.replace("150", "99"), row + "\n" + row]:
        p.write_text(f"{replay.COLUMNS}\n{bad}\nend 1\n")
        reject(read, p, "costs")
    reject(replay.encode, [])


def model(d):
    exe = replay.build(d)
    rows = [(3000000, 1500000, 70000, 300000, 0)] * 12000
    budget = replay.budget_us(rows)
    assert budget == 4570
    reject(replay.budget_us, [])
    # Six successive 18 ms runs. The old single-run bound, even with
    # the margin from two equal controls, loses the last picture.
    burst = [(3000000, 1500000, 70000, 300000, replay.AFTER)] * 1550
    burst[1000:1006] = [(18000000, 1000000, 70000, 300000, replay.AFTER)] * 6
    peak = replay.budget_us(burst)
    assert peak == 25738
    old, new = [replay.run(exe, len(burst), replay.encode(burst), 60, 40, 0, replay.qualify([p, p]))
                for p in (19070, peak)]
    assert old["arms"]["three"]["late"] == 0 and old["arms"]["shrink"]["late"] == 1
    assert not new["failed"] and new["arms"]["shrink"]["late"] == 0
    # A GPU backlog can persist independently. Do not add work twice
    # when the CPU and GPU overlap, or assume a whole frame in fast forward.
    assert replay.budget_us([(1000000, 18000000, 70000, 300000, 0)] * 6) == peak
    assert replay.budget_us([(12000000, 5000000, 70000, 300000, 0)] * 6) == 17070
    assert replay.budget_us([(8000000, 1000000, 70000, 300000, replay.FAST)] * 2) == 17070
    reject(replay.qualify, [budget])
    assert replay.qualify([3511, 8233]) == 12955
    assert replay.qualify([10000, 11000]) == 13750
    assert replay.qualify([2100, 4000]) == 8334
    assert replay.qualify([100000, 1]) == 100000
    a = replay.run(exe, len(rows), replay.encode(rows), 60, 64, 0, budget)
    assert not a["failed"]
    assert a["arms"]["three"]["p50_ms"] - a["arms"]["shrink"]["p50_ms"] >= 11
    assert a["arms"]["shrink"]["sleeps"] and a["arms"]["both"]["sleeps"]
    b = replay.run(exe, len(rows), replay.encode(rows), 120, 48, 3, 0)
    assert not b["failed"] and not b["arms"]["both"]["sleeps"]
    # Each sound order gets a clean run and a separate run with breaks.
    moved = list(replay.disturbed(rows))
    assert moved[0][0] == 1000000 and moved[-1][0] == 3000000
    assert moved[3000][0] == 9000000 and moved[3000][4] == replay.BREAK | replay.RESTORE
    assert sum(r[4] == replay.FAST for r in moved) == 12
    assert moved[8000][4] == replay.QUIET and moved[10000][4] == replay.DISPLAY
    cases = list(replay.exercise(exe, rows[:3600], budget))
    assert len(cases) == 128
    assert sum(r["cold"] for r in cases) == 32
    assert all(r["ring_ms"] == 64 for r in cases if r["cold"])
    # At 64 ms the actual stream opens with nothing to give the first
    # pull. The smaller rings are already half full on first use.
    first = replay.encode(rows[:1])
    for ms in (40, 48, 64):
        warm = replay.run(exe, 1, first, 60, ms, 0, budget)
        cold = replay.run(exe, 1, first, 60, ms, 0, budget, cold=True)
        for arm in replay.ARMS:
            assert warm["arms"][arm]["gaps"] == 0
            assert cold["arms"][arm]["gaps"] == (ms == 64)
            assert cold["arms"][arm]["dry_ns"] == (512 * 10**9 // 48000 if ms == 64 else 0)
    assert all(r["arms"]["both"]["stopped"] == r["events"] for r in cases)
    # Run 903, just after a restart, used to cost an extra short pull
    # even when the total time without sound fell. Cover the previous
    # flip at 60 Hz and the second refresh of that picture at 120 Hz.
    verdict = replay.verdict(cases)
    for arm in ("shrink", "both"):
        assert verdict[arm]["decision"] == "trial"
        assert verdict[arm]["minimum_gain_ms"] >= 6.5
        for hz, phase in [(60, 2), (120, 1), (120, 2)]:
            check, = [r["arms"] for r in cases if r["cold"] and r["hz"] == hz and
                      r["phase"] == phase and r["events"] and r["audio"] == "after"]
            for metric in ("gaps", "dry_ns", "first_sound"):
                assert check[arm][metric] == check["three"][metric]
    rows[900] = (18700000, 1500000, 70000, 300000, 0)
    saved = replay.run(exe, len(rows), replay.encode(rows), 60, 64, 0, budget)
    assert saved["arms"]["shrink"]["sleeps"] and not saved["arms"]["shrink"]["late"]
    rows[900] = (21000000, 1500000, 70000, 300000, 0)
    rejected = replay.run(exe, len(rows), replay.encode(rows), 60, 64, 0, budget)
    assert "shrink.late" in rejected["failed"] and "both.stopped" in rejected["failed"]
    assert replay.verdict([a])["shrink"]["decision"] == "trial"
    assert replay.verdict([a, rejected])["shrink"]["decision"] == "reject"
    assert replay.verdict([a, dict(rejected, test=2)])["shrink"]["first_picture"] == {
        "run": 901, "test": 2, "hz": 60, "ring_ms": 64, "phase": 0}
    rows[900] = (31000000, 1500000, 70000, 300000, 0)
    gap = replay.run(exe, len(rows), replay.encode(rows), 60, 64, 0, budget)
    assert gap["arms"]["late"]["gaps"] == gap["arms"]["two"]["gaps"] == 1
    assert "late.dry_ns" in gap["failed"] and gap["arms"]["late"]["first_sound"] == 901
    reject(replay.verdict, [b])
    rows[900] = (12553000, 1800000, 100000, 300000, 0)
    results = list(replay.matrix(exe, rows, 8334))
    assert len(results) == 32
    policies = replay.verdict(results)
    assert policies["shrink"]["decision"] == "no gain"
    assert policies["shrink"]["failures"] == []
    assert policies["late"]["decision"] == policies["both"]["decision"] == "reject"

    # A short CPU run can still leave GPU work for the first burst of
    # fast forward. Charging only submission loses the next normal flip.
    burst = [(300000, 2500000, 140000, 300000, replay.AFTER)] * 1550
    for i in range(563, 575):
        burst[i] = (*burst[i][:4], replay.AFTER | replay.FAST)
    burst[863] = (*burst[863][:4], replay.AFTER | replay.QUIET)
    for ms in (40, 48, 64):
        result = replay.run(exe, len(burst), replay.encode(burst), 60, ms, 1, 8334, cold=ms == 64)
        for arm in ("shrink", "both"):
            data = result["arms"][arm]
            assert data["sleeps"] and not data["first_picture"] and not data["first_sound"]
            for metric in ("late", "held", "dropped", "gaps", "dry_ns"):
                assert data[metric] == result["arms"]["three"][metric]
            # Even a gap shared with the control ends a moving trial.
            assert data["stopped"] == (ms == 64)


def screen(d):
    # The extra held picture appears only at the slower speed.
    # There is one bound, from the slower controls.
    n = 3600
    a, b, test = (d / x for x in ("a.clock", "b.clock", "test.clock"))
    for path in (a, b, test):
        clock.create(path)
        with path.open("r+b") as f:
            f.write(clock.HEADER.pack(1, n, 0, 0, 1, 2, 4000000*n+2, 4000000*n+3))
            for i in range(n):
                cost = 3400000 if path == test and i == 1500 else 1500000
                f.write(clock.FRAME.pack(4000000*i+2, 4000000*i+2+cost, cost, 0, 1, 0))
    command = [sys.executable, "-B", replay.__file__, "clock", "--gpu-us", "1500",
               "--screen", "--exercise", "--control", a, "--control", b,
               "--cpu-scale", "4", "--cpu-scale", "1"]
    result = subprocess.run(command + [test], text=True, stdout=subprocess.PIPE)
    assert result.returncode == 1
    record = json.loads(result.stdout)
    assert record["budget_us"] == 9500 and record["tested_scales"] == [1, 4]
    policies = record["policies"]
    for name in ("shrink", "both"):
        assert policies[name]["trial_us"] == 0 and not policies[name]["failures"]
        assert policies[name]["decision"] == "no gain"
    assert policies["late"]["trial_us"] == 0 and policies["late"]["comparisons"] == 256
    assert policies["late"]["first_picture"]["cpu_scale"] == 4
    # A fresh, independent check at the recorded speed alone can
    # still qualify. The slowest scale must decide the full screen.
    quick = subprocess.run(command[:-4] + [test], check=True, text=True, stdout=subprocess.PIPE)
    record = json.loads(quick.stdout)
    assert record["tested_scales"] == [1] and record["budget_us"] == 8334
    for candidate in record["policies"].values():
        assert candidate["trial_us"] == 8334 and candidate["comparisons"] == 128
    for path in (a, b):
        assert subprocess.run(command + [path], capture_output=True).returncode == 2


def gate(d):
    # The two controls are close so the observed spread doesn't veto
    # the trial by itself. Only the first exceeds the limit on a retry.
    def capture(name, late):
        path = d / name
        path.mkdir(exist_ok=True)
        flips, rows = [], []
        for i in range(900):
            plan = (i+1) * 16666500
            wake = plan + (late if i == 450 else 100000)
            q, v = wake + 500000, plan + 16666500
            flips.extend([f"Q {q} {i}", f"B {q} 0", f"V {v} {i}"])
            rows.append(f"{plan} {wake} {q} 1 {v} {v} 0 32000000")
        (path / "trace").write_text("\n".join(flips) + f"\nend {len(flips)}\n")
        (path / "costs").write_text(replay.COLUMNS + "\n" + "\n".join(rows) + f"\nend {len(rows)}\n")
        return path / "costs"

    limit = 6333250
    a, b, test = capture("a", limit), capture("b", limit - 100000), capture("test", 100000)
    command = [sys.executable, "-B", replay.__file__, "costs", "--screen", "--exercise",
               "--control", a, "--control", b, test]
    run = subprocess.run(command, capture_output=True, text=True)
    result = json.loads(run.stdout)
    assert result["wake_limit_ns"] == result["worst_wake_ns"] == limit
    assert result["policies"]["shrink"]["trial_us"] > 0
    capture("a", limit + 1)
    run = subprocess.run(command, capture_output=True, text=True)
    result = json.loads(run.stdout)
    assert run.returncode == 1 and result["worst_wake_ns"] == limit + 1
    for p in result["policies"].values():
        assert p["trial_us"] == 0 and "gate" in p["failures"] and p["comparisons"] == 128
    capture("a", 100000)
    capture("b", 100000)
    capture("test", limit - 1)
    run = subprocess.run(command + ["--commit-us", "2000"], capture_output=True, text=True)
    result = json.loads(run.stdout)
    assert run.returncode == 1 and result["wake_limit_ns"] == limit - 500000
    assert "gate" in result["policies"]["shrink"]["failures"]


def direct(d):
    # One older picture per edge. The second release takes one extra game run.
    events = ["S 1 0"]
    edges = []
    for i in range(8):
        t = (i + 1) * 1000000
        events.append(f"R {t} {i}")
        if i in (2, 5):
            edges.append([int(i == 2), t - 700000, t - 690000])
            events.append(f"{'I' if i == 2 else 'U'} {t+10} 305")
        events.extend([f"C {t+20} {int(2 <= i < 5)}", f"G {t+30} {255 if 2 <= i < 6 else 0}"])
        if i:
            events.append(f"V {t+50} {i}")
        events.extend([f"Q {t+60} {i+2}", f"B {t+90} 0"])
    events.append("V 9000050 8")
    trace = "\n".join(events) + f"\nend {len(events)}\n"
    (d / "trace").write_text(trace)
    (d / "edges").write_text(json.dumps(edges))
    (d / "costs").write_text(replay.COLUMNS + "\nend 0\n")
    a = observe.observe(d)
    assert a["frames"] == a["pulls"] == 8 and not a["short"]
    assert a["response"]["extra_game_runs"] == {0: 1, 1: 1}
    assert a["response"]["older_pictures"] == {1: 1, 2: 1}
    assert not a["response"]["pad_before_run"]
    scan = a["response"]["estimated_scan_ms"]
    middle = a["response"]["milliseconds"]["to_flip"]["median"] + 293 * 813 / 26000
    assert abs(scan["240"]["median"] - middle) < .001
    assert scan["0"]["median"] < middle < scan["479"]["median"]
    assert observe.failures(a, dict(a, measured=8)) == []
    assert "missing timing" in observe.failures(a, a)
    assert "short" in observe.failures(a, dict(a, measured=8, short=1))
    reject(observe.failures, a, dict(a, frames=9))

    # Keep an end marker and the same row count. A hole at startup is
    # allowed. A hole during play or losing the very last flip is not.
    def timed(root, skip):
        root.mkdir(exist_ok=True)
        (root / "trace").write_text(trace)
        times = [int(s.split()[1]) for s in events if s.startswith("V ")]
        rows = [f"{t-90} {t-80} {t-10} 233333 {t} {t} 0 200"
                for i, t in enumerate(times, 1) if i != skip]
        p = root / "costs"
        p.write_text(replay.COLUMNS + "\n" + "\n".join(rows) + f"\nend {len(rows)}\n")
        return p

    good = timed(d, 2)
    assert not observe.failures(a, observe.observe(d))
    assert len(replay.covered_costs(good)) == 7
    for skip in (6, 8):
        bad = timed(d, skip)
        new = observe.observe(d)
        assert new["first_untimed"] == skip and "missing timing" in observe.failures(a, new)
        assert len(read(bad, "costs")) == 7
        reject(replay.covered_costs, bad)
    controls = [timed(d / name, 1) for name in ("first", "second")]
    command = [sys.executable, "-B", replay.__file__, "costs", "--screen",
               "--control", controls[0], "--control", controls[1], bad]
    failed = subprocess.run(command, text=True, capture_output=True)
    assert failed.returncode == 2 and "missing timing at flip 8" in failed.stderr
    (controls[0].parent / "trace").unlink()
    failed = subprocess.run(command, text=True, capture_output=True)
    assert failed.returncode == 2 and "matching trace" in failed.stderr
    (d / "costs").write_text(replay.COLUMNS + "\nend 0\n")
    for bad in [trace[:-3], trace.replace("Q ", "F ", 1), trace.replace("I ", "U ", 1),
                trace.replace("V 9000050 8", "V 9000050 7"), trace.replace("G ", "Z ", 1)]:
        (d / "trace").write_text(bad)
        reject(observe.observe, d)


def feedback():
    events = ["Q 10 1", "V 20 1 10", "Q 25 2", "C 32 10", "V 40 2 11",
              "Q 45 3", "V 60 3 12", "C 72 10", "Q 85 4", "V 100 4 14", "end 6"]
    run = dict(trace=events, window=[29, 115], presses=[30, 70], arm="control")
    a = swaps.measure(run, "C10")
    assert a["older_pictures"] == {0: 1, 1: 1} and a["estimated_refreshes"] == {2: 2}
    for bad in [events[:-1], events[:4]+events[5:], events[:6]+["V 0 3 0"]+events[7:]]:
        reject(swaps.measure, dict(run, trace=bad), "C10")


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    formats(d)
    model(d)
    screen(d)
    gate(d)
    direct(d)
    feedback()
print("press replay: ok")
