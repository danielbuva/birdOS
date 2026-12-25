#!/usr/bin/env python3
"""variants.py finds the best of many forms and reads a handheld's answer. try_all.py waits
while something is wrong, loses at most one run when stopped, and puts the clock back."""
from pathlib import Path
import contextlib
import hashlib
import io
import itertools
import json
import os
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53"))
import try_all  # noqa: E402
import variants  # noqa: E402

with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)

    # A hill where A and B only pay together, C=2 breaks the result and P is out of the model's sight.
    spec = folder / "spec.json"
    spec.write_text(json.dumps({"name": "t", "build": "", "program": "{out}/p", "run": ["in"], "count": ".", "knobs": {
        "A": [0, 1], "B": [0, 1, 2], "C": [0, 1, 2], "flag": ["", "-O3"], "P": [1, 0]}, "blind": ["P"]}))

    def cost(lab, form, run="run"):
        a, b, c, flag, p = form
        out = lab.folder(form)
        out.mkdir(parents=True, exist_ok=True)
        (out / "p").write_text(repr(form))
        lab.same[repr(form), run] = 1
        cycles = None if c == 2 else 1000 - 30 * (b == 1) - 40 * (a and b == 2) + 5 * (a and b != 2) - 7 * (flag == "-O3") + c
        # The rest of the program costs as much again, so the whole changes by half.
        lab.whole[hashlib.sha256((out / "p").read_bytes()).hexdigest(), run] = cycles and cycles + 1000
        return cycles
    variants.Lab.cost = cost
    sys.argv = ["variants.py", "search", str(spec), "--out", str(folder / "out"), "--plugin", "x", "--restarts", "6"]
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        variants.main()
    result = json.loads((folder / "out/result.json").read_text())
    best = min((f for f in result["all"] if not f["blind"]), key=lambda f: f["change"])
    assert best["text"] == "A=1 B=2 flag=-O3" and (best["change"], best["whole"]) == (-4.7, -2.35), best
    assert result["all"][0]["text"] == "as it is" and not any(f["form"]["C"] == 2 for f in result["all"])
    assert {f["text"] for f in result["all"] if f["blind"]} == {"P=0", "A=1 B=2 flag=-O3 P=0"}

    # A handheld that is 10% slower in one round, likes P=0 and not -O3.
    lines, first = ['{"cut off'], result["all"][0]["id"]
    for round_, form in itertools.product((1, 2, 3), result["all"]):
        real = 1000 * (1 + (0 if form["blind"] else form["whole"]) / 100) + 20 * bool(form["form"]["flag"]) - 80 * (form["form"]["P"] == 0)
        lines.append(json.dumps({"round": round_, "id": form["id"], "cycles": real * (1.1 if round_ == 2 else 1)}))
    (folder / "runs").write_text("\n".join(lines))
    variants.HISTORY = folder / "history"
    sys.argv = ["variants.py", "read", str(folder / "out"), str(folder / "runs"), "--save"]
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        variants.main()
    text = said.getvalue().splitlines()
    assert text[3].split() == ["-8.00%", "+0.00%?", "P=0"], text[3]
    assert any(line.split()[:1] == ["+1.65"] and line.endswith("flag=-O3") for line in text), "\n".join(text)
    saved = [json.loads(x) for x in variants.HISTORY.read_text().splitlines()]
    assert [x.get("blind") for x in saved] == [True, None] and variants.off(saved)[1] == 2.0, saved

    # The runner, on a made-up unit.
    root, kit = folder / "root", folder / "kit"
    files = {try_all.CLOCK: "ondemand", try_all.SPEED: "1416000", "sys/class/power_supply/axp20x-battery/capacity": "50",
             "sys/class/thermal/thermal_zone0/temp": "40000", "sys/class/thermal/thermal_zone1/temp": "50000", "sys/devices/system/cpu/cpu3/online": "1"}
    for name, value in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(value)
    kit.mkdir()
    (kit / "why").write_text('#!/bin/sh\necho "{\\"why\\":\\"$5\\",\\"cycles\\":$(wc -c <runs.jsonl)}"\n')
    os.chmod(kit / "why", 0o755)
    (kit / "kit.json").write_text(json.dumps({"forms": [{"id": f"p{n}", "run": ["in"]} for n in range(25)]}))
    try_all.__file__ = str(kit / "try_all.py")
    unit, battery = try_all.Unit(str(root)), root / "sys/class/power_supply/axp20x-battery/capacity"
    slept = []

    def sleep(seconds):
        slept.append((root / try_all.CLOCK).read_text())
        battery.write_text("29" if len(slept) == 1 else "31")
    try_all.time = type("Clock", (), {"sleep": staticmethod(sleep), "monotonic": staticmethod(try_all.time.monotonic)})

    def go(*words):
        sys.argv = ["try_all.py", *words]
        with contextlib.redirect_stdout(io.StringIO()):
            try_all.main(unit)
        assert (root / try_all.CLOCK).read_text() == "ondemand", "the clock was not put back"
        return [json.loads(x) for x in (kit / "runs.jsonl").read_text().splitlines() if x.endswith("}")]
    battery.write_text("21")
    rows = go("--rounds", "2")
    assert slept == ["ondemand"] * 2, "it must rest at the old clock, and not go on at 29%"
    runs = [r["id"] for r in rows if "cycles" in r]
    assert len(runs) == 2 * 27 and runs.count("p0") == 6 and set(runs) == {f"p{n}" for n in range(25)} and runs[:27] != runs[27:]
    with (kit / "runs.jsonl").open("a") as log:
        log.write('{"round": 3, "id"')         # power gone in the middle of a line
    rows = go("--rounds", "3")
    assert [r["round_done"] for r in rows if "round_done" in r] == [1, 2, 3]
    (root / "sys/class/thermal/thermal_zone1/temp").write_text("73000")
    assert unit.trouble(None) == "heat"
    (root / "sys/class/thermal/thermal_zone1/temp").write_text("65000")
    assert unit.trouble(None) is None and unit.trouble("heat") == "heat"
    (root / "run/bird").mkdir(parents=True)
    (root / "run/bird/content-runner-1.state").touch()
    assert unit.trouble(None) == "a game is running"

print("PASS: the search climbs, the reader compares within rounds, the runner waits, resumes and puts the clock back")
