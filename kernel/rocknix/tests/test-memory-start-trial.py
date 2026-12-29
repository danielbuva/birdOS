#!/usr/bin/env python3
"""The feeder trial.py leaves on the handheld: a lease nobody renews ends in an orderly restart."""
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

TRIAL = runpy.run_path(str(Path(__file__).resolve().parents[2] / "uboot-fast/jump/trial.py"), run_name="trial")


def on_host(tmp, text):
    """Run the handheld's script against the simulated kernel and timer."""
    text = re.sub(r"/(?:proc/|run/|dev/kmsg|sys/|storage/)", lambda match: f"{tmp}{match[0]}", text)
    env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"}
    return subprocess.run(["sh", "-c", text], env=env, capture_output=True, text=True, timeout=10)


def feeder(tmp, uptime):
    (tmp / "proc/uptime").write_text(f"{uptime}.00 0.00\n")
    return on_host(tmp, TRIAL["FEEDER"])


def program(tmp, name, text):
    (tmp / name).write_text("#!/bin/sh\n" + text)
    (tmp / name).chmod(0o755)


def until(what, limit=10):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


def early_script(files):
    """The last /bird-early.sh, the one Linux keeps."""
    at = files.rindex(b"bird-early.sh\0")
    return files[at + 14:files.rindex(b"070701")].strip(b"\0")


with tempfile.TemporaryDirectory() as name, patch.dict(os.environ):
    tmp = Path(name)
    sid = tmp / "sys/bus/nvmem/devices/fake-sid/nvmem"
    sid.parent.mkdir(parents=True)
    sid.write_bytes(bytes(range(32)))
    identity = tmp / "chip.json"
    os.environ["CHIP_JSON"] = str(identity)
    identity.write_text('{"sid": "invalid"}')
    try:
        TRIAL["for_unit"]("exit 0")
    except SystemExit as error:
        assert "invalid chip" in str(error)
    else:
        raise AssertionError("accepted a malformed chip digest")
    identity.write_text(json.dumps({"sid": hashlib.sha256(sid.read_bytes()[:16]).hexdigest()}))
    if not shutil.which("sha256sum"):
        program(tmp, "sha256sum", "exec shasum -a 256\n")
    remote = lambda: TRIAL["for_unit"]("echo reached")[2]
    assert on_host(tmp, remote()).stdout == "reached\n"
    sid.write_bytes(b"x" * 16)
    identity.write_text(json.dumps({"sid": hashlib.sha256(sid.read_bytes()).hexdigest()}))
    assert on_host(tmp, remote()).returncode == 78
    sid.unlink()
    assert on_host(tmp, remote()).returncode == 78

    gate = TRIAL["gate"]
    healthy = "70 3920000 1 Good 0 1 1 Good 4990000 44000 42314600 0x00000000 Discharging".split()
    def try_power(readings):
        with patch.dict(gate.__globals__, ssh=lambda line: "\n".join(readings) if line == TRIAL["HEALTH"] else ""):
            return gate()
    assert "USB 4.990 V" in try_power(healthy)
    for i, bad in enumerate(("29", "3300000", "0", "Cold", "2", "0", "0", "Fault", "4500000", "65001", "42315000", "0xB1", "Unknown")):
        changed = healthy.copy()
        changed[i] = bad
        try:
            try_power(changed)
        except SystemExit as error:
            assert "unsafe trial" in str(error)
        else:
            raise AssertionError((i, bad))
    try:
        try_power(["71", *healthy[1:-1], "Charging"])
    except SystemExit as error:
        assert "unsafe trial" in str(error)
    else:
        raise AssertionError("charging above the development limit")
print("ok - a different chip on the cable, unsuitable power and an armed timer all prevent a trial")


# Observe one boot through the guarded connection, including the measuring
# program in /run. The counter has kept running since before this START.
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "sample.json"
    here = "abcde012-4567-8123-badc-fedcba987654"
    addr = "0A:12:5F:34:67:89"
    identity = dict(boot_id=here, release_id="v1", kernel_release="linux", manifest_sha256="c"*64)
    readings = dict(**identity, systemd_state="running", failed_units=[], failed_autostart_steps=[],
                    launcher_log="direct launcher start boot_ms=13\n"
                                 "input /dev/input/event0 name=pad map=pad ready_boot_ms=14\n"
                                 f"first_frame_visible boot_ms=20 input_ready=1\nstorage_ready boot_ms=80\n{addr}\n")
    record = struct.pack("<QQqqQ", 24_000_000, 144_000_000, 1, 0, 144_000_048)
    clock = dict(**identity, reading=base64.b64encode(record).decode())

    def read_sample(command, data=None, timeout=30):
        if command == "cat /sys/block/mmcblk0/device/cid":
            return "01"*16
        assert command == "LC_ALL=C /usr/bin/python3 -B -" and timeout == 30
        if data.startswith(b"PROBE = 'RUxG'\n"):
            return json.dumps(clock)
        assert data.startswith(f"KIND = 'boot'\nEXPECTED_BOOT = '{here}'\n".encode())
        return json.dumps(readings)

    save = TRIAL["save_sample"]
    with patch.dict(save.__globals__, ssh=read_sample):
        assert save(path, here, b"ELF", "a"*64)
        sample = json.loads(path.read_text())
        assert addr not in path.read_text() and here not in path.read_text()
        assert sample["boot_id"] == sample["boot_clock"]["boot_id"] == TRIAL["masked"](here.upper())
        assert TRIAL["masked"](here) != TRIAL["masked"](here[:-1]+"3")
        TRIAL["benchmark"]()["pair_boot_clock"](sample, sample["boot_clock"])
        assert sample["metrics"]["counter_to_usable"] == 5020.001
        assert sample["boot_clock"]["counter_window_ticks"] == 48
        assert sample["trial_image"] == "a"*64
        assert sample["device_and_card"] == hashlib.sha256(
            bytes.fromhex(TRIAL["expected_chip"]()+"01"*16)).hexdigest()
        readings["failed_units"] = ["late"]
        assert not save(path, here, b"ELF")
        path.unlink()
        clock["boot_id"] = "another"
        readings["failed_units"] = []
        assert not save(path, here, b"ELF") and not path.exists(), "accepted a clock from another start"
    with patch.dict(TRIAL["keep"].__globals__, ssh=lambda *a, **kw: f"{addr} {here} tick=ff:00:11"):
        TRIAL["keep"](path, "dmesg")
        assert path.read_text() == f"xx:xx:xx:xx:xx:xx {sample['boot_id']} tick=ff:00:11\n"
print("ok - a trial pairs the clock and the menu on the same boot")


# The late code of a kernel in two parts ends the archive's file, and only its own kernel starts with it.
with tempfile.TemporaryDirectory() as folder:
    boot = Path(folder)
    (boot / "extlinux").mkdir()
    (boot / "extlinux/extlinux.conf").write_text("LABEL BIRD\n  APPEND bird_release=v1\n")
    for name, data in (("KERNEL", b"whole"), ("dtb.img", b"tree"), ("bird-initramfs.cpio.gz", b"\x1f\x8barchive"), ("split", b"front")):
        (boot / name).write_bytes(data)
    late = b"BIRDLATE" + (4096).to_bytes(8, "little") + hashlib.sha256(b"front").digest() + hashlib.sha256(b"late" * 1024).digest()[:16] + b"late" * 1024
    disk = TRIAL["image"](boot, boot / "split", fed=True, late=late)[1]
    at = disk.index(b"\x1f\x8barchive")
    assert disk[at:at + 8192] == b"\x1f\x8barchive".ljust(4032, b"\0") + late
    assert b"BIRDLATE" not in TRIAL["image"](boot, fed=True)[1]
    for damaged in (b"", b"?" + late[1:], late[:8] + bytes(8) + late[16:], late[:-1], late[:-1] + b"!"):
        try:
            TRIAL["image"](boot, boot / "split", fed=True, late=damaged)
        except SystemExit:
            pass
        else:
            raise AssertionError("a damaged late part was allowed onto the card")
    try:
        TRIAL["image"](boot, fed=True, late=late)
    except SystemExit as error:
        assert "another kernel" in str(error)
    else:
        raise AssertionError("a kernel started with the late code of another")
    (boot / "split").write_bytes(bytes.fromhex("5b2a4d1838000000") + b"arm64-2\0" + bytes(32) + (4096).to_bytes(8, "little") + bytes(8))
    try:
        TRIAL["image"](boot, boot / "split", fed=True)
    except SystemExit as error:
        assert "needs its late code" in str(error)
    else:
        raise AssertionError("a kernel started without its late code")

    # The four-core arm uses its own START, kernel frame list and middle format.
    parts = runpy.run_path(str(TRIAL["ROOT"] / "tools/kernel-split/middle.py"))
    pair = parts["pair"]
    packer = (lambda data: data, lambda data, size: data)
    front = pair["framed"](*packer, b"front")
    head, data = parts["in_frames"](4096, bytes(4096), packer)
    mid = parts["wrap"](head + data)
    front = front[:48] + struct.pack("<Q2I", len(late)-64, 0, len(mid)) + front[64:]
    (boot / "split").write_bytes(front)
    tail = late[:16] + hashlib.sha256(front).digest() + late[48:]
    exact = dict(start=pair["FRAMED"], middle=mid, late=tail)
    assert mid in TRIAL["image"](boot, boot / "split", fed=True, **exact)[1]
    for bad in (dict(start=pair["MARK"]), dict(middle=bytes(len(mid))), dict(middle=mid[:-1]),
                dict(middle=mid.replace(b"BMIDDLE2", b"BMIDDLE1")),
                dict(middle=mid[:528] + b"!" + mid[529:]),
                dict(middle=mid[:36] + bytes(4) + mid[40:]),
                dict(middle=mid[:32] + bytes([255])*4 + mid[36:])):
        try:
            TRIAL["image"](boot, boot / "split", fed=True, **{**exact, **bad})
        except SystemExit:
            pass
        else:
            raise AssertionError("unmatched parts in a memory start")

    # A build with both kernels: the late code is FAST's, and START finds both files. A kernel of the caller's own is the only one.
    (boot / "FAST").write_bytes(b"front")
    disk = TRIAL["image"](boot, fed=True, late=late)[1]
    assert disk.count(b"KERNEL     ") == disk.count(b"FAST       ") == 1 and b"whole" in disk and b"front" in disk
    assert b"FAST       " not in TRIAL["image"](boot, boot / "FAST", fed=True, late=late)[1]
    (boot / "FAST").unlink()     # and both of another build beside an installed one that has only one
    given = TRIAL["image"](boot, boot / "KERNEL", fed=True, late=late, fast=b"front")[1]
    assert given == disk
    (boot / "FAST").write_bytes(b"other")
    try:
        TRIAL["image"](boot, fed=True, late=late)
    except SystemExit as error:
        assert "another kernel" in str(error)
    else:
        raise AssertionError("FAST was taken with the late code of another")

    # One comparison changes just the panel word, keeping START and the entire
    # FAT layout. Check the arguments that actually reach START, including
    # those inherited from the card.
    (boot / "FAST").unlink()
    tree = runpy.run_path(str(TRIAL["ROOT"] / "tools/system/small_tree.py"))
    root = tree["Node"](b"")
    node = tree["Node"](b"panel@0")
    node.props = [(b"compatible", b"anbernic,rg34xx-sp-panel\0panel-mipi-dpi-spi\0"),
                  (b"label", b"anbernic,rg34xx-sp-v2-panel\0")]
    root.children.append(node)
    (boot / "dtb.img").write_bytes(tree["write"](root, bytes(16), 0))
    selector = boot / "extlinux/extlinux.conf"
    plain = selector.read_text().strip()
    named = "bird.panel=original"
    control = "bird.control=000000"
    trial = TRIAL["image"]
    same = trial(boot, extra=control, start=b"the start", fed=True, archive_last=True)[1]
    first = trial(boot, extra=named, start=b"the start", fed=True)[1]
    assert trial(boot, extra=" "+named+" ", start=b"the start", fed=True)[1] == first
    for wrong in ("\n", "\r", "\0"):
        try:
            trial(boot, extra=named+wrong, start=b"the start", fed=True)
        except SystemExit as error:
            assert "one line" in str(error)
        else:
            raise AssertionError("accepted another line in a trial selector")
    assert first != same and first.replace(named.encode(), control.encode()) == same
    # The exact bytes as seen by a guest, including file order. Fail before opening USB.
    (boot/"payload").write_bytes(TRIAL["LBA"] + b"bird-harness-watchdog-kept")
    (boot/"START").write_bytes(b"the start")
    def contact(*args, **kwargs):
        raise SystemExit("would open USB")
    for expected, why in ((same, "differs from --expect-image"), (first, "would open USB")):
        argv = ["trial.py", str(boot), str(boot/"payload"), str(boot/"out"), "--linux-dog", "--start", str(boot/"START"),
                "--append", named+" ", "--expect-image", hashlib.sha256(expected).hexdigest()]
        with patch.object(sys, "argv", argv), patch.dict(TRIAL["main"].__globals__, ssh=contact), \
                patch.dict(os.environ, BIRDJUMP_KO=str(boot/"payload"), BIRD_USB_SLOT="0"):
            try:
                TRIAL["main"]()
            except SystemExit as error:
                assert why in str(error), error
            else:
                raise AssertionError("trial ran without an assigned device")
    assert first.index(b"the start") < first.index(b"\x1f\x8barchive")
    assert trial(boot, extra=control, start=b"the start", fed=True)[1] != same
    selector.write_text(plain + " " + named + "\n")
    assert trial(boot, start=b"the start", fed=True)[1] == first
    for inherited, extra in ((named, named), (named, "bird.panel=revised"), ("bird.panel=revised", ""),
                             ("", named + "-other"), ("", "bird.panel="), ("", "bird.panel=revised")):
        selector.write_text(plain + " " + inherited + "\n")
        try:
            trial(boot, extra=extra, fed=True)
        except SystemExit as error:
            assert "bird.panel" in str(error)
        else:
            raise AssertionError((inherited, extra))
print("ok - the named panel agrees with the tree and the comparison puts every file in the same place")

# --whole: the clock chip's word names this build's whole kernel only as long as the trial runs, also one that fails.
clock, writes = {"word": 0x12345600}, []


def clock_chip(command, **_):
    if command == TRIAL["CARD_CHECK"]:
        if clock.get("fault"):
            raise SystemExit("card error")
        return ""
    for part in command.split(";"):
        words = part.split()
        if len(words) == 4:
            clock["word"] = int(words[3], 16)
            writes.append(clock["word"])
    return f"0x{clock['word']:08X}"


starts_whole = TRIAL["starts_whole"]
starts_whole.__wrapped__.__globals__.update(ssh=clock_chip, wait=lambda *_: "back")
for fails in (False, True):
    writes.clear()
    try:
        with starts_whole("v1"):
            assert clock["word"] == TRIAL["release_word"]("v1", 0x10) and clock["word"] & 255 == 0x10
            if fails:
                raise SystemExit("the trial restarted")
    except SystemExit:
        assert fails
    assert writes == [TRIAL["release_word"]("v1", 0x10), 0x12345600], writes

writes.clear()
clock["fault"] = True
try:
    with starts_whole("v1"):
        pass
except SystemExit as error:
    assert str(error) == "card error", error
else:
    raise AssertionError("a card error after the trial went unnoticed")
assert writes == [TRIAL["release_word"]("v1", 0x10)], writes

# A start whose storage never comes waits for the timer. Switched off, nobody could be there to switch it on.
root = Path(__file__).resolve().parents[3]
record = runpy.run_path(str(root / "kernel/rocknix/trim/test-lean-initramfs.py"))["record"]
script = (root / "kernel/rocknix/stock-root/bird-early.sh").read_bytes()
early = b"".join(gzip.compress(files + record("TRAILER!!!") + bytes(512)) + bytes(5) for files in (
    record("./usr/bin/busybox", b"program"), record("./bird-early.sh", script, 0o100755)))
trial = TRIAL["stays_on"](early)
assert trial.startswith(early) and trial[(len(early) + 3) & ~3:][:2] == b"\x1f\x8b"
kept = early_script(gzip.decompress(trial))
assert b"poweroff" in script and b"poweroff" not in kept
assert len(set(script.splitlines()) ^ set(kept.splitlines())) == 2, "more than one line changed"
try:
    TRIAL["stays_on"](gzip.compress(record("bird-early.sh", b"poweroff -f\n") + record("TRAILER!!!")))
except SystemExit:
    pass
else:
    raise AssertionError("an archive that switches off another way was taken")

with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    for folder in ("proc/sys/kernel", "proc/device-tree/chosen", "run/bird-data/Bird/lab", "dev", "sys/class", "sys/block/mmcblk0"):
        (tmp / folder).mkdir(parents=True)
    log, sysrq = tmp / "log", tmp / "proc/sysrq-trigger"
    log.write_text("")
    program(tmp, "devmem", f'[ $# = 2 ] && {{ cat {tmp}/timer; exit; }}\n'
            f'[ "$3" = 0 ] && echo 0x00000000 >{tmp}/timer\n'
            f'case $1 in *b0) echo feed ;; *) echo "timer $3" ;; esac >>{log}\n')
    program(tmp, "systemctl", f'echo "$*" >>{log}\n')
    program(tmp, "dmesg", f'cat {tmp}/messages\n')
    b = tmp / "sys/class/power_supply/battery"
    u = b.parent / "axp20x-usb"
    temperature = tmp / "sys/class/thermal/thermal_zone0/temp"
    policy = tmp / "storage/bird-data/Bird/state/battery-policy"
    ready = tmp / "run/bird-powerstate/charge-ready"
    power = {b/"capacity": "70", b/"voltage_now": "3900000", b/"present": "1", b/"health": "Good",
             b/"charge_faults": "0", b/"status": "Not charging", u/"online": "1", u/"present": "1",
             u/"health": "Good", u/"voltage_now": "5030000", temperature: "42000", ready: "1"}
    for field, value in power.items():
        field.parent.mkdir(parents=True, exist_ok=True)
        field.write_text(value + "\n")
    policy.parent.mkdir(parents=True)
    policy.write_bytes(b"B1\x46\0")
    (tmp / "timer").write_text("0xB1\n")
    check = TRIAL["POWER_OK"] + "power_ok\n"
    assert on_host(tmp, check).returncode == 0
    for field, bad in ((b/"capacity", "29"), (u/"online", "0"), (u/"voltage_now", "4700000"),
                       (b/"health", "Cold"), (b/"charge_faults", "2"), (temperature, "65001"),
                       (b/"voltage_now", "3900000junk"), (policy, "bad"), (ready, None)):
        before = field.read_bytes()
        if bad is None:
            field.unlink()
        else:
            field.write_text(bad + "\n")
        assert on_host(tmp, check).returncode != 0, field
        field.write_bytes(before)
    (b/"capacity").write_text("71\n")
    (b/"status").write_text("Charging\n")
    assert on_host(tmp, check).returncode != 0
    (b/"status").write_text("Discharging\n")
    assert on_host(tmp, check).returncode == 0
    cmd, messages = tmp / "proc/cmdline", tmp / "messages"
    cmd.write_text("quiet bird.trial=1\n")
    clean = "bird-late: Linux read on from sector 0x400, 81 parts, 0 errors, 0 blocks for a core that waited\n"
    messages.write_text(clean)
    if not shutil.which("setsid"):
        # macOS has the system call but no setsid command. Start a new session
        # in the background child just as the handheld does.
        program(tmp, "setsid", """exec python3 -c 'import os, sys
os.setsid()
os.execvp(sys.argv[1], sys.argv[1:])' "$@"
""")
    program(tmp, "sleep", "exec /bin/sleep 0.0$1\n")
    (tmp / "timer").write_text("0x0\n")
    assert feeder(tmp, 100).returncode == 4, "a timer that doesn't run would never restart"
    (tmp / "timer").write_text("0xB1\n")
    (tmp / "sys/class/watchdog/watchdog0").mkdir(parents=True)
    assert feeder(tmp, 100).returncode == 3, "Linux's driver has the timer"
    (tmp / "sys/class/watchdog/watchdog0").rmdir()

    done = feeder(tmp, 100)
    assert done.returncode == 0, done.stderr
    lease = tmp / "run/bird-trial"
    assert int(lease.read_text()) == 100 + TRIAL["FEED"]
    assert until(lambda: log.read_text().count("feed") > 5)
    assert "reboot" not in log.read_text()
    assert feeder(tmp, 130).returncode == 0 and int(lease.read_text()) == 130 + TRIAL["FEED"]
    time.sleep(0.2)
    lease.write_text("")        # a lease nobody can read is not one that is over
    (tmp / "proc/uptime").write_text("150.00 0.00\n")
    time.sleep(0.2)
    lease.unlink()
    time.sleep(0.2)
    assert "reboot" not in log.read_text(), "a renewed lease ended early"

    assert feeder(tmp, 130).returncode == 0
    (tmp / "proc/uptime").write_text("176.00 0.00\n")
    assert until(sysrq.exists) and until(lambda: sysrq.read_text() == "u\n")
    lines = log.read_text().splitlines()
    at = lines.index("--no-block start reboot.target")
    assert lines[at - 1] == "timer 0", "the firmware's reset can hang beside a running timer"
    assert lines[at + 1:] == ["feed", "timer 0xB1"], "the shutdown needs time, then the timer has to end it"
    assert "uptime 176, lease 175" in (tmp / "run/bird-data/Bird/lab/trial-ended").read_text()
    assert (tmp / "proc/sys/kernel/sysrq").read_text() == "1\n"

    # An error that was retried successfully, a slow start or a later loss of speed
    # must stop the run before a normal restart, even if the host loses the link.
    held = tmp / "run/bird-trial-hold"
    chosen = tmp / "proc/device-tree/chosen"
    mode = tmp / "sys/block/mmcblk0/signal_1v8"
    form = chosen / "bird,boot-form"
    def check_card(good):
        result = on_host(tmp, TRIAL["CARD_CHECK"])
        assert result.returncode == (0 if good else 1) and held.exists() != good, result
        if not good:
            held.unlink()

    for mhz, speed in ((100, "sdr50"), (150, "sdr104")):
        cmd.write_text(f"quiet bird.card18={mhz} bird.trial=1\n")
        form.write_bytes(b"fast\0")
        rate = chosen / "bird,card-mhz"
        rate.write_bytes(mhz.to_bytes(4, "big") + bytes(16))
        mode.write_text(f"{speed} {mhz * 1000000} ready, pins at 1.8 V\n")
        check_card(True)
        # The two card controllers and Wi-Fi have the same driver.
        messages.write_text(clean + "\nmmc2: timeout\nsunxi-mmc 4021000.mmc: data error\n"
                            "sunxi-mmc 4020000.mmc: Got CD GPIO\nmmcblk0: detected capacity change from 0 to 1024")
        check_card(True)
        for fault in ("", clean.replace("0 errors", "11 errors"), "mmc0: timeout", "mmcblk0: error -84",
                      "sunxi-mmc 4020000.mmc: no answer to command 18", "sunxi-mmc 4022000.mmc: send stop command failed",
                      "sunxi-mmc 4020000.mmc: restarting the controller", "sunxi-mmc 4020000.mmc: data error, stop command sent",
                      "mmc0: card 0001 removed", "mmc1: timeout", "mmcblk0: detected capacity change from 1024 to 0",
                      "mmc0: the loader's card can't be taken over: -110", "bird-late: the card can't be read, block 3",
                      "mmc0: back from 1.8 V", "I/O error", "EXT4-fs error", "exFAT-fs corrupt", "SQUASHFS error"):
            messages.write_text(fault)
            check_card(False)
            assert not fault or re.search(TRIAL["CARD_ERRORS"], fault, re.I), fault
        messages.write_text(clean)
        mode.write_text("off 50000000 error\n")
        check_card(False)
        mode.write_text(f"{speed} {mhz * 1000000} ready\n")
        rate.write_bytes((50).to_bytes(4, "big"))
        check_card(False)
        rate.unlink()
        check_card(False)
        assert on_host(tmp, TRIAL["UBOOT_CHECK"]).returncode == 0
        form.write_bytes(b"whole\0")
        check_card(True)

    for lost in (False, True, "power"):
        log.write_text("")
        (tmp / "run/bird-trial-feeds").unlink()
        (tmp / "run/bird-data/Bird/lab/trial-ended").unlink(missing_ok=True)
        (tmp / "timer").write_text("0xB1\n")
        messages.write_text(clean if lost == "power" else clean.replace("0 errors", "1 errors"))
        assert feeder(tmp, 100).returncode == 0
        assert until(lambda: log.read_text().count("feed") > 2)
        if lost == "power":
            (u/"online").write_text("0\n")
        if lost:
            (tmp / "proc/uptime").write_text("146.00 0.00\n")
        else:
            assert on_host(tmp, TRIAL["CARD_CHECK"]).returncode == 1
            messages.write_text(clean)  # The error could scroll out of the log.
        # On lease expiry the feeder writes the hold just after stopping the timer.
        assert until(lambda: "timer 0" in log.read_text() and held.is_file())
        time.sleep(0.15)
        assert "reboot" not in log.read_text() and not (tmp / "run/bird-data/Bird/lab/trial-ended").exists()
        (u/"online").write_text("1\n")
        held.unlink()

    # A stale boot or a timer that still reads nonzero must never reach
    # reboot.target. Exercise the actual commands against files.
    restart = TRIAL["restart"]
    boot_id = tmp / "proc/sys/kernel/random/boot_id"
    boot_id.parent.mkdir()
    boot_id.write_text("here\n")
    messages.write_text(clean)
    # A marker can only go on the observed boot. The next trial's first
    # card check sees it even if the present boot has a clean log.
    unexpected = TRIAL["unexpected"]

    def mark(command):
        if on_host(tmp, command).returncode:
            raise SystemExit("different boot")

    with patch.dict(unexpected.__globals__, ssh=mark):
        for who in ("", "other", "here"):
            try:
                unexpected(who, "trial lost")
            except SystemExit as error:
                assert ("Do not restart" in str(error)) == (who != "here"), error
            else:
                raise AssertionError(who)
            assert held.exists() == (who == "here")
        assert on_host(tmp, TRIAL["CARD_CHECK"]).returncode == 1
        held.unlink()
    for stop, previous, timer, ok in ((True, "other", "0xB1", False), (False, "here", "0xB0", False),
                                      (False, "here", "0x00000000", True), (True, "here", "0xB1", True)):
        sent = []
        with patch.dict(restart.__globals__, ssh=lambda cmd, closing: sent.append(cmd), wait=lambda *_: None):
            restart(previous, stop)
        log.write_text("")
        (tmp / "timer").write_text(timer + "\n")
        result = on_host(tmp, sent[0])
        assert (result.returncode == 0) == ok and ("reboot" in log.read_text()) == ok, result
        held.unlink(missing_ok=True)

    temperature.write_text("65001\n")
    log.write_text("")
    result = on_host(tmp, sent[0])
    assert result.returncode and held.exists() and "reboot" not in log.read_text(), result
    held.unlink()
    temperature.write_text("42000\n")
    # The last read can go wrong after the sample. The shell about to
    # restart must notice it too, before stopping the timer.
    messages.write_text("mmcblk0: error -84")
    log.write_text("")
    result = on_host(tmp, sent[0])
    assert result.returncode and held.is_file() and not log.read_text(), result
    messages.write_text(clean)
    held.unlink()

    # If allocation fails, dd must never start. Exercise the exact command
    # with a directory in place of the card.
    program(tmp, "fallocate", "exit 1\n")
    program(tmp, "dd", f"echo copied >>{tmp}/copy\n")
    sent = []
    with patch.dict(TRIAL["on_card"].__globals__, ssh=lambda command, data: sent.append(command) or
                    "4096 " + hashlib.sha256(b"image").hexdigest()):
        TRIAL["on_card"](b"image", False)
    result = on_host(tmp, sent[0])
    assert result.returncode and not (tmp/"copy").exists(), result

    # A lost link cannot turn an unsuccessful disarm into permission to reboot.
    program(tmp, "devmem", f'[ $# = 2 ] && {{ cat {tmp}/timer; exit; }}\n'
            f'[ "$3" != 0 ] || echo 0x000000B0 >{tmp}/timer\n')
    log.write_text("")
    (tmp / "run/bird-trial-feeds").unlink()
    (tmp / "timer").write_text("0xB1\n")
    try:
        assert feeder(tmp, 100).returncode == 0
        time.sleep(0.15)
        (tmp / "proc/uptime").write_text("146.00 0.00\n")
        assert until(held.is_file)
    finally:
        (tmp / "timer").write_text("0x00000000\n")
    time.sleep(0.15)
    assert "reboot" not in log.read_text()
print("ok - a lease that ends restarts in order, a hanging shutdown leaves the card read-only")
print("ok - a card error blocks both the normal restart and the restart after a lost link")

# --keep: the next trial with the same bytes reads the file that lies there and writes nothing. Any other bytes are written anew.
card, calls = {}, []


def handheld(command, data=None, **_):
    if "python3 -" in command:
        calls.append("read")
        size = re.search(r"= (\d+) \]", command)
        there = card.get("file", b"")
        return "" if size and len(there) != int(size[1]) else f"4096 {hashlib.sha256(there).hexdigest()}"
    calls.append("write")
    card["file"] = data[:-1] + b"?" if card.pop("bad", False) else data
    return ""


on_card = TRIAL["on_card"]
on_card.__globals__["ssh"] = handheld
for disk, keep, damage, want in ((b"one", True, None, ["read", "write", "read"]), (b"one", True, None, ["read"]), (b"two", True, None, ["read", "write", "read"]),
                                 (b"two", True, b"tw0", ["read", "write", "read"]), (b"two", False, None, ["write", "read"]),
                                 (b"longer", True, None, ["read", "write", "read"])):
    card["file"] = damage or card.get("file", b"")
    calls.clear()
    assert on_card(disk, keep) == 4096 and card["file"] == disk
    assert calls == want, (disk, calls)
card["bad"] = True
try:
    on_card(b"three", True)
except SystemExit as error:
    assert "other bytes" in str(error)
else:
    raise AssertionError("a damaged file was taken")

# One whole trial with a unit that answers as it should: the trial, the ordinary restart, and the card's own build again.
run_trial = TRIAL["run_trial"]
unit = {}


def answers(command, data=None, **_):
    unit["said"].append(command)
    if command == TRIAL["CARD_CHECK"] and unit.get("fault"):
        raise SystemExit("card error")
    build, line = ("v1", "bird.trial=1") if unit["runs"] == "trial" else ("v0", "")
    if command.startswith("tr -d") and "bird,boot-form" in command:
        return unit["took"]
    if "reboot.target" in command and not command.endswith(TRIAL["FEEDER"]):
        unit["runs"] = "own"
    return (build if "bird_release" in command else line if command == "cat /proc/cmdline" else
            "/run/bird/application-contract-ready\n71" if "pgrep" in command else "")


def waits(previous, limit):
    unit["runs"] = "trial" if previous == "own" else unit["runs"]
    return unit["runs"]


run_trial.__globals__.update(ssh=answers, wait=waits, boot_id=lambda: unit["runs"], jump=lambda *_: ("own", 1))
with tempfile.TemporaryDirectory() as folder:
    args = SimpleNamespace(append="", out=Path(folder), hang=False, linux_dog=True, minutes=0, sample=False, check=None, keep=False, initrd=None, helpers=0)
    for kind, took, good in ((None, "", True), ("fast", "fast", True), ("whole", "whole", True), ("whole", "fast", False)):
        unit.update(runs="own", took=took, said=[])
        assert run_trial(args, b"", b"", "v1", "v0", kind) == (not good), (kind, took)
        if good:
            assert unit["runs"] == "own" and "trial.img" in unit["said"][-1]
        else:
            assert unit["runs"] == "trial" and "bird-trial-hold" in unit["said"][-1]
            assert not any("reboot.target" in cmd or "rm -f" in cmd for cmd in unit["said"])
        assert (Path(folder) / "trial.txt").is_file()
    args.helpers = 3
    unit.update(runs="own", took="fast", said=[])
    assert run_trial(args, b"", b"", "v1", "v0", "fast") == 1
    assert unit["runs"] == "trial" and "bird-trial-hold" in unit["said"][-1]
    args.helpers = 0
    unit.update(runs="own", took="fast", said=[], fault=True)
    args.check = "exit 1"
    run_trial.__globals__["subprocess"] = SimpleNamespace(run=lambda *_: SimpleNamespace(returncode=1))
    try:
        run_trial(args, b"", b"", "v1", "v0", "fast")
    except SystemExit as error:
        assert str(error) == "card error", error
    else:
        raise AssertionError("a card error allowed a restart")
    assert unit["runs"] == "trial" and not any("rm -f" in c for c in unit["said"])
    unit.update(runs="own", took="fast", said=[], fault=False)
    assert run_trial(args, b"", b"", "v1", "v0", "fast") == 1
    assert unit["runs"] == "trial" and "bird-trial-hold" in unit["said"][-1]
    assert not any("rm -f" in c for c in unit["said"])
    # A build that comes back by itself has a fresh /run. Leave a mark
    # on that boot, without touching its watchdog, image or clock words.
    args.check = None
    with patch.dict(run_trial.__globals__, wait=lambda *_: "returned"):
        unit.update(runs="own", said=[])
        try:
            run_trial(args, b"", b"", "v1", "v0", "fast")
        except SystemExit as error:
            assert "did not come up" in str(error), error
        else:
            raise AssertionError("the trial never came up")
        assert unit["said"][-1] == TRIAL["same_boot"]("returned") + ": >/run/bird-trial-hold"
        assert not any(word in c for c in unit["said"] for word in ("devmem", "reboot.target", "trial.img"))

    # Include a check that reports success but leaves us on another boot.
    for status in (0, 1):
        unit.update(runs="own", said=[])
        args.check = "check"

        def changes_boot(command):
            assert command == TRIAL["same_boot"]("trial") + "check"
            unit["runs"] = "returned"
            return SimpleNamespace(returncode=status)

        with patch.dict(run_trial.__globals__, for_unit=lambda cmd: cmd, subprocess=SimpleNamespace(run=changes_boot)):
            try:
                run_trial(args, b"", b"", "v1", "v0", "fast")
            except SystemExit as error:
                assert "the trial restarted" in str(error), error
            else:
                raise AssertionError("a check changed the boot")
        assert unit["said"][-1] == TRIAL["same_boot"]("returned") + ": >/run/bird-trial-hold"
        assert not any("reboot.target" in c or "trial.img" in c for c in unit["said"])

    args.check, args.linux_dog = None, False
    unit.update(runs="own", said=[])
    assert run_trial(args, b"", b"", "v1", "v0", "fast") == 0
    renewals = [c for c in unit["said"] if c.endswith(TRIAL["FEEDER"])]
    assert len(renewals) == 2 and all(c.startswith(TRIAL["same_boot"]("trial")) for c in renewals)
    unit.update(runs="returned", said=[])
    own = SimpleNamespace(way_back=None, start=True, times=2, ends="start")
    with patch.dict(run_trial.__globals__, gate=lambda: "ready", jump=lambda *_: ("first", 7),
                    started=lambda: {"entered": 1}):
        try:
            TRIAL["own_build"](own, b"", b"", "v0")
        except SystemExit as error:
            assert "the trial restarted" in str(error), error
        else:
            raise AssertionError("continued after an unexpected restart")
        assert unit["said"] == [TRIAL["same_boot"]("returned") + ": >/run/bird-trial-hold"]
for bad in ("boot-failed", "/run/bird/application-contract-ready\n71\nboot-failed", "other\n123",
            "/run/bird/application-contract-ready\n71\n72"):
    assert not TRIAL["healthy"](bad)
print("ok - a trial of one kernel or of either of two ends in the card's own build")
