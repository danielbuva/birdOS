#!/usr/bin/env python3
"""tools/a53/battery_rest.py on made-up files: it drains, takes its points and, killed or not,
puts the cable's input, the charger and bird-powerstate back."""
import argparse, os, signal, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53"))
import battery_rest as rest

if not sys.platform.startswith("linux"):
    print("SKIP: needs Linux's fork and signals")
    sys.exit(77)

tmp = Path(tempfile.mkdtemp(prefix="bird-battery-rest-"))


def made_up(name, limit="1500000"):
    root = tmp / name
    for path, value in {rest.USB + "input_current_limit": limit, rest.USB + "online": "1",
                        rest.BATTERY + "charge_behaviour": "[auto] inhibit-charge", rest.BATTERY + "capacity": "70",
                        rest.BATTERY + "voltage_now": "4100000", rest.BATTERY + "status": "Not charging",
                        rest.BATTERY + "health": "Good", rest.SOC: "45000", rest.GROUP: "1"}.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(value + "\n")
    return rest.Board(root)


def stopped(pid, wait=0):
    """WAIT: on a busy computer it takes the signal a little later, and nothing here waits as the tool does."""
    end = time.monotonic() + wait
    while not (is_so := Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "T") and time.monotonic() < end:
        time.sleep(0.005)
    return is_so


options = argparse.Namespace(points=3, step=8, rest=2, floor=25, load=0, drain_limit=5)
stand_in = subprocess.Popen(["sleep", "60"])
try:
    board = made_up("run")
    seen = []

    def sleep(_):
        limit = board.read(rest.USB + "input_current_limit")
        seen.append((limit, board.read(rest.BATTERY + "charge_behaviour"), stopped(stand_in.pid, 5)))
        if limit == "100000":
            board.write(rest.BATTERY + "capacity", str(int(board.read(rest.BATTERY + "capacity")) - 4))

    out = tmp / "run.tsv"
    rest.run(str(out), options, board, [stand_in.pid], sleep=sleep, clock=lambda: 1.0)
    assert {s[1:] for s in seen} == {("inhibit-charge", True)}, seen
    assert {s[0] for s in seen} == {"100000", "1500000"}
    assert board.read(rest.USB + "input_current_limit") == "1500000"
    assert board.read(rest.BATTERY + "charge_behaviour") == "auto"
    assert not stopped(stand_in.pid)
    assert board.read(rest.GROUP) == "0", "the guard stayed in the unit's group"
    text = rest.report(out.read_text())
    assert [line.split()[0] for line in text.splitlines()[1:]] == ["70%", "62%", "54%"], text
    print("ok - three resting points, and everything back")

    board = made_up("stuck", limit="100000")
    rest.run(str(tmp / "stuck.tsv"), options, board, [stand_in.pid], sleep=lambda _: None, clock=lambda: 1.0)
    assert board.read(rest.USB + "input_current_limit") == "500000"
    assert "stopped draining" in rest.report((tmp / "stuck.tsv").read_text())
    print("ok - a cable that carries it all ends the run; a minimum found at the start is not put back")

    board = made_up("killed")
    child = os.fork()
    if not child:
        rest.run(str(tmp / "killed.tsv"), options, board, [stand_in.pid], sleep=lambda _: time.sleep(60))
        os._exit(0)
    for _ in range(100):
        if stopped(stand_in.pid) and board.read(rest.USB + "input_current_limit"):
            break
        time.sleep(.05)
    time.sleep(.5)
    board.write(rest.USB + "input_current_limit", "100000")  # as in a drain
    os.kill(child, signal.SIGKILL)
    os.waitpid(child, 0)
    for _ in range(100):
        if not stopped(stand_in.pid):
            break
        time.sleep(.05)
    assert not stopped(stand_in.pid) and board.read(rest.USB + "input_current_limit") == "1500000"
    assert board.read(rest.BATTERY + "charge_behaviour") == "auto"
    print("ok - killed outright: the guard puts it all back")
finally:
    stand_in.kill()
