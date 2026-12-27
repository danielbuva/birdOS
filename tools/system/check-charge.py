"""Exercise the static power worker with fake endpoints. No device mounts."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


def wait_for(check, label, timeout=4):
    start = time.monotonic()
    while not check():
        if worker.poll() is not None or time.monotonic() - start > timeout:
            raise RuntimeError(f"power worker failed at {label}, exit {worker.poll()}")
        time.sleep(.01)


def setting(limit=70, passthrough=0):
    stage = state.with_suffix(".tmp")
    stage.write_bytes(bytes([66, 49, limit, passthrough]))
    stage.rename(state)


def expect(path, value, timeout=4):
    wait_for(lambda: path.read_text().strip() == str(value), (path, value), timeout)


def launch(*args):
    def enter():
        os.chroot(root)
        os.chdir("/")

    with open(log, "a") as lines:  # as bird-init does
        return subprocess.Popen(["/power", *args], preexec_fn=enter, cwd=root, stdout=lines)


def stop():
    worker.terminate()
    if worker.wait(timeout=3):
        raise RuntimeError("unclean charger exit")
    assert not ready.exists()


def usage():
    info = Path(f"/proc/{worker.pid}/smaps_rollup")
    if info.is_file():
        for line in info.read_text().splitlines():
            if line.split()[0] in ("Pss:", "Anonymous:", "Private_Dirty:"):
                print(line)


if len(sys.argv) != 2 or os.geteuid() != 0 or not __debug__:
    raise SystemExit("run as root with a bird-powerstate binary and Python checks enabled")
with tempfile.TemporaryDirectory(prefix="bird-power.") as directory:
    root = Path(directory)
    shutil.copyfile(sys.argv[1], root / "power").chmod(0o700)
    state = root / "storage/bird-data/Bird/state/battery-policy"
    ready = root / "run/bird-powerstate/charge-ready"
    unit = root / "storage/.config/system.d/bird-charge-limit.service"
    active = root / "run/bird/content-session.pid"
    log = root / "run/bird/log/powerstate"
    cpu = root / "sys/devices/system/cpu/cpufreq/policy0/scaling_governor"
    battery = root / "sys/class/power_supply/battery"
    usb = battery.parent / "axp20x-usb"
    gadget = root / "sys/kernel/config/usb_gadget/birdlink"
    udc = root / "sys/class/udc/musb-hdrc.2.auto"
    for parent in (state, ready, unit, active, log, cpu, gadget / "configs/c.1/MaxPower"):
        parent.parent.mkdir(parents=True, exist_ok=True)
    for path in (battery, usb, udc):
        path.mkdir(parents=True)
    status = battery / "status"
    capacity = battery / "capacity"
    budget = usb / "input_current_limit"
    online = usb / "online"
    for path, value in ((cpu, "performance"), (active, 123), (status, "Not charging"),
                        (capacity, 46), (budget, 100000), (online, 1),
                        (battery / "present", 1), (battery / "health", "Good"),
                        (battery / "uevent", ""), (usb / "health", "Good"),
                        (usb / "voltage_now", 5100000), (gadget / "UDC", udc.name),
                        (gadget / "configs/c.1/MaxPower", 500), (udc / "function", "birdlink"),
                        (udc / "state", "configured")):
        path.write_text(f"{value}\n")
    setting()
    # Both absence of opt-in and a preexisting local owner forbid writes.
    for mode in ([], ["--charge-policy"]):
        if mode:
            unit.symlink_to("/dev/null")
        with launch(*mode) as worker:
            try:
                wait_for(lambda: log.exists() and "initial status=" in log.read_text(), "legacy")
                assert not ready.exists() and status.read_text().strip() == "Not charging"
                expect(cpu, "performance")
            finally:
                worker.terminate()
        log.unlink()
    unit.unlink()
    with launch("--charge-policy") as worker:
        try:
            wait_for(ready.exists, "first sample")
            expect(status, "Charging")
            expect(budget, 100000)
            expect(budget, 500000, 24)
            usage()
            # Later negotiation must survive a settings event and the timer.
            budget.write_text("100000\n")
            capacity.write_text("70\n")
            setting()
            expect(status, "Not charging")
            capacity.write_text("69\n")
            (battery / "uevent").write_text("")
            setting()
            expect(battery / "uevent", "change")
            expect(status, "Not charging")
            capacity.write_text("68\n")
            setting()
            expect(status, "Charging")
            setting(70, 1)
            expect(status, "Not charging")
            setting(70, 0)
            expect(status, "Charging")
            expect(budget, 100000)
            # Configured USB and PMIC detection are independent. Limit a
            # late high setting even after initial recovery has finished.
            budget.write_text("2000000\n")
            setting()
            expect(budget, 500000)
            budget.write_text("250000\n")
            setting(70, 1)
            expect(status, "Not charging")
            expect(budget, 250000)
            (udc / "state").write_text("not attached\n")
            budget.write_text("1500000\n")
            capacity.write_text("71\n")
            setting()
            expect(budget, 100000)
            expect(status, "Not charging")
            setting(70, 1)
            expect(budget, 1500000)
            setting(70, 0)
            expect(budget, 100000)
            (udc / "state").write_text("suspended\n")
            capacity.write_text("68\n")
            setting()
            expect(status, "Charging")
            expect(budget, 100000)
            (udc / "state").write_text("configured\n")
            setting()
            expect(budget, 500000)
            budget.write_text("900000\n")
            capacity.write_text("70\n")
            setting()
            expect(budget, 500000)
            # Invalid replacements must preserve the saved 70% ceiling.
            state.write_bytes(b"B1\x50\x00!")
            capacity.write_text("72\n")
            status.write_text("Charging\n")
            expect(status, "Not charging", 13)
            expect(budget, 100000)
            # A disconnect must never restore an earlier attachment.
            online.write_text("0\n")
            setting()
            time.sleep(.2)
            online.write_text("1\n")
            capacity.write_text("50\n")
            (battery / "health").write_text("Overheat\n")
            budget.write_text("2000000\n")
            setting()
            expect(budget, 500000)
            expect(status, "Not charging")
            budget.write_text("100000\n")
            (battery / "health").write_text("Good\n")
            setting()
            expect(status, "Charging")
            expect(budget, 100000)
            # A failed online read may hide a different USB attachment.
            budget.write_text("1500000\n")
            capacity.write_text("71\n")
            setting()
            expect(budget, 100000)
            online.write_text("unknown\n")
            setting()
            wait_for(lambda: "usb_input=forgotten" in log.read_text(), "lost USB state")
            online.write_text("1\n")
            capacity.write_text("50\n")
            setting()
            expect(status, "Charging")
            expect(budget, 100000)
            budget.write_text("2000000\n")
            capacity.write_text("71\n")
            setting()
            expect(budget, 100000)
        finally:
            stop()
    expect(budget, 500000)
    state.write_bytes(b"bad")
    capacity.write_text("46\n")
    status.write_text("Charging\n")
    with launch("--charge-policy") as worker:
        try:
            wait_for(ready.exists, "invalid record")
            expect(status, "Not charging")
            state.unlink()
            expect(status, "Charging")
            (battery / "uevent").write_text("")
            budget.unlink()
            setting(50)
            capacity.write_text("50\n")
            setting(50)
            expect(status, "Not charging")
        finally:
            stop()
    state.unlink()
    state.parent.rmdir()
    with launch("--charge-policy") as worker:
        try:
            wait_for(ready.exists, "new data partition")
            assert state.parent.is_dir() and not state.exists()
            expect(status, "Charging")
        finally:
            stop()
    # Emulate the driver's enum read format, then inspect each command.
    # Standby alone must not cause an enable write. A lost enable bit must
    # be repaired even with a misleading "Charging" status.
    control = battery / "charge_behaviour"
    latch = battery / "charge_faults"
    latch.write_text("0\n")
    auto, paused = "[auto] inhibit-charge\n", "auto [inhibit-charge]\n"
    status.write_text("Not charging\n")
    control.write_text(auto)
    capacity.write_text("46\n")
    setting()
    with launch("--charge-policy") as worker:
        try:
            wait_for(ready.exists, "behaviour")
            expect(control, auto.strip())
            status.write_text("Charging\n")
            control.write_text(paused)
            setting()
            expect(control, "auto")
            control.write_text(auto)
            capacity.write_text("70\n")
            setting()
            expect(control, "inhibit-charge")
            control.write_text(paused)
            (battery / "uevent").write_text("")
            capacity.write_text("69\n")
            setting()
            expect(battery / "uevent", "change")
            expect(control, paused.strip())
            # Simulate an already-consumed notification at 68%. The live
            # latch must still prevent a restart even with Good strings.
            latch.write_text("8\n")
            os.utime(latch, (1, 1))
            capacity.write_text("68\n")
            setting()
            wait_for(lambda: latch.stat().st_mtime > 1, "driver review")
            expect(latch, "8")
            expect(control, paused.strip())
            latch.write_text("0\n")
            setting()
            expect(control, "auto")
            control.write_text(auto)
            latch.write_text("2\n")
            setting()
            expect(control, "inhibit-charge")
            # A failed fault read still allows an independent cutoff.
            latch.unlink()
            control.write_text(auto)
            capacity.write_text("70\n")
            setting()
            expect(control, "inhibit-charge")
            latch.write_text("0\n")
            capacity.write_text("68\n")
            control.write_text(auto)
            setting(70, 1)
            expect(control, "inhibit-charge")
            control.write_text("unknown\n")
            setting(70, 0)
            time.sleep(.2)
            expect(control, "unknown")
            control.write_text(paused)
            setting()
            expect(control, "auto")
            expect(status, "Charging")
        finally:
            stop()
print("PASS isolated power worker")
