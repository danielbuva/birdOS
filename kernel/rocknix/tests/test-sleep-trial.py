#!/usr/bin/env python3
"""Run kernel/uboot-fast/check/sleep-trial.py against a made-up /sys."""
import contextlib
import importlib.util
import io
from pathlib import Path
import struct
import sys
import tempfile

if not sys.platform.startswith("linux"):
    print("SKIP: needs CLOCK_BOOTTIME")
    raise SystemExit(77)

TOOL = Path(__file__).resolve().parents[2] / "uboot-fast/check/sleep-trial.py"
spec = importlib.util.spec_from_file_location("trial", TOOL)
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)
FILES = {"power/mem_sleep": "s2idle [deep]", "power/wakeup_count": "7", "power/state": "freeze mem",
         "class/rtc/rtc0/wakealarm": "", "class/power_supply/battery/capacity": "55",
         "class/power_supply/battery/charge_behaviour": "[auto] inhibit-charge"}
writes = []


def attempt(arguments, stage=0x70, **changed):
    """Returns what it printed, how it stopped and what it wrote."""
    with tempfile.TemporaryDirectory() as root:
        for name, text in (FILES | {key.replace("__", "/"): value for key, value in changed.items()}).items():
            file = Path(root) / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        words = [0] * 16
        words[3:6] = stage, 0x88, 0xFFFFFF00
        nvmem = Path(root) / "class/rtc/rtc0/device/nvmem0"
        nvmem.mkdir(parents=True)
        (nvmem / "nvmem").write_bytes(struct.pack("<16I", *words))
        trial.SYS, trial.MIB = root, 1
        trial.time.sleep = lambda _: None
        trial.ticks = lambda: ((lambda: 0x1FFFFFF00 + 24000 * 180), None)  # the low half wraps
        writes.clear()
        real = write
        trial.write = lambda name, text: (writes.append((name.rsplit("/", 1)[1], text)), real(name, text))
        output, error = io.StringIO(), None
        with contextlib.redirect_stdout(output):
            try:
                trial.main(arguments)
            except SystemExit as stop:
                error = str(stop)
        return output.getvalue(), error


write = trial.write
output, error = attempt(["run", "2", "10"])
assert error is None and "median 180.0 [180.0-180.0] ms, n=2" in output, (output, error)
order = [name for name, _ in writes]
assert order.index("charge_behaviour") < order.index("state") and writes[-1] == ("charge_behaviour", "auto"), writes
assert ("wakeup_count", "7") == writes[order.index("state") - 1], writes
for arguments, changes, message in (
        (["run"], {"stage": 0x40}, "did not finish"),
        (["run"], {"power__mem_sleep": "[s2idle]"}, "offers no deep sleep"),
        (["run"], {"class__power_supply__battery__capacity": "69"}, "between 20% and 60%"),
        (["run", "1", "3600"], {}, "5 to 60")):
    output, error = attempt(arguments, **changes)
    assert error and message in error, (message, error)
    assert ("state", "mem") not in writes or "stage" in changes, writes
output, error = attempt(["run"], class__power_supply__battery__charge_behaviour="auto [inhibit-charge]")
assert error is None and writes[-1] != ("charge_behaviour", "auto"), "a stopped charger must stay stopped"
output, error = attempt(["status"])
assert error is None and "stage=0x70 irq=0x88" in output and not writes, output
print("PASS sleep trial order, refusals and charger restore")
