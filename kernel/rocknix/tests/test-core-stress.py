#!/usr/bin/env python3
"""core-stress.py: the order of its steps, its note, and that it always puts everything back."""
import importlib.util
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("core_stress", ROOT / "tools/system/core-stress.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

FOUND = {cs.GOVERNORS[0]: "ondemand", cs.GOVERNORS[1]: "simple_ondemand", **{c: "1" for c in cs.CORES}}


def unit(tmp, **more):
    for name, value in {**FOUND, "sys/class/power_supply/battery/capacity": "70",
                        "sys/class/thermal/thermal_zone0/temp": "41000"}.items():
        (tmp / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp / name).write_text(value)
    (tmp / cs.NOTE).parent.mkdir(parents=True, exist_ok=True)
    (tmp / "run/bird").mkdir(parents=True, exist_ok=True)
    (tmp / "dev").mkdir(exist_ok=True)
    (tmp / cs.WATCHDOG).write_text("")
    return cs.Unit(tmp, 0, **{"kernel": lambda: "", **more})


def as_found(u):
    return all(u.get(name) == value for name, value in FOUND.items())


def stops(u, kind, rounds, why):
    try:
        cs.run(u, kind, rounds)
    except cs.Stop as e:
        assert why in str(e), e
    else:
        raise AssertionError(f"did not stop: {why}")


with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    u = unit(tmp)
    assert cs.run(u, "both", 1) == 1 and as_found(u)
    steps = [line[8:].strip() for line in (tmp / cs.NOTE).read_text().splitlines() if line.strip()]
    assert steps == ["start both 1", "round 1", "cpu clock powersave", "gpu clock powersave", "cpu1 off", "cpu2 off",
                     "cpu3 off", "cpu clock ondemand", "gpu clock simple_ondemand", "cpu1 on", "cpu2 on", "cpu3 on",
                     "end after 1"], steps

    # A long run goes round its room on the card, and the newest line still wins.
    size = (tmp / cs.NOTE).stat().st_size
    assert cs.run(unit(tmp), "both", 300) == 300
    assert cs.last(tmp).endswith("end after 300") and (tmp / cs.NOTE).stat().st_size == size

    # The clock alone touches no core, the cores alone hold the clock.
    u = unit(tmp)
    cs.run(u, "clock", 2)
    assert "off" not in (tmp / cs.NOTE).read_text() and as_found(u)
    u = unit(tmp)
    cs.run(u, "cores", 2)
    assert (tmp / cs.NOTE).read_text().count("clock powersave") == 2 and as_found(u)

    # A core that does not come back, and what a run may not go on with.
    u = unit(tmp)
    real = u.put
    u.put = lambda name, value: None if name == cs.CORES[1] and value == "0" else real(name, value)
    stops(u, "both", 5, "cpu2/online stayed")
    assert as_found(u) and cs.last(tmp).endswith("end after 0")
    dog = (tmp / cs.WATCHDOG).read_text()
    assert dog.endswith("1V") and dog.count("V") == 1, "the watchdog is let go, whatever happened"
    u = unit(tmp)
    (tmp / "sys/class/power_supply/battery/capacity").write_text("19")
    stops(u, "both", 5, "battery")
    u = unit(tmp)
    (tmp / "sys/class/thermal/thermal_zone0/temp").write_text("80000")
    stops(u, "both", 5, "heat")
    log = [""]
    u = unit(tmp, kernel=lambda: log.append("BUG: x") or "\n".join(log))
    stops(u, "clock", 20, "kernel error")
    assert as_found(u)
    u = unit(tmp)
    (tmp / "run/bird/content-runner-x.state").touch()
    stops(u, "both", 5, "a game")
print("ok")
