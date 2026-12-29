#!/usr/bin/env python3
"""trial.py --installed, --way-back and --ends: only a start that is what it should be passes."""
import json
from pathlib import Path
import runpy
import tempfile
import types

TRIAL = runpy.run_path(str(Path(__file__).resolve().parents[2] / "uboot-fast/jump/trial.py"), run_name="trial")
own_build, space = TRIAL["own_build"], TRIAL["own_build"].__globals__


class Unit:
    """What A answers. how: what each start from memory leaves, last: the ordinary restart."""
    def __init__(self, how, last=("", 0, 0.1), ready="contract\n123", dies=False, words=""):
        self.how, self.last, self.ready, self.dies, self.words = list(how), last, ready, dies, words
        self.boot, self.now, self.jumps = 0, None, []

    def ssh(self, command, data=None, check=True, timeout=600, closing=False):
        if data == TRIAL["STARTED"].encode():
            return json.dumps(dict(zip(("loader", "unfinished", "entered"), self.now)))
        if "bird_release=" in command:
            return "v1"
        if command == "cat /proc/cmdline":
            return "quiet " + self.words
        if "application-contract-ready" in command:
            if self.dies:
                self.boot += 1
            return self.ready.replace("contract", "/run/bird/application-contract-ready")
        if "reboot.target" in command:
            assert closing and "devmem 0x030090b8 32" in command
            self.boot, self.now = self.boot + 1, self.last
        return ""

    def jump(self, payload, module, before=""):
        was, self.boot, self.now = self.boot, self.boot + 1, self.how.pop(0)
        self.jumps.append(before)
        return was, 100.0

    def wait(self, previous, limit):
        assert self.boot != previous
        return self.boot


def result(unit, times=1, back=None, start=None, ends="start"):
    with tempfile.TemporaryDirectory() as folder:
        space.update(ssh=unit.ssh, jump=unit.jump, wait=unit.wait, boot_id=lambda: unit.boot, gate=lambda: "70 %",
                     time=types.SimpleNamespace(sleep=lambda s: None),
                     save_sample=lambda path, boot, probe: path.write_text("{}\n") and boot == unit.boot)
        args = types.SimpleNamespace(way_back=back, times=times, start=start, ends=ends, out=Path(folder), probe=None)
        try:
            return own_build(args, b"", b"", "v1"), len(list(Path(folder).glob("*.json")))
        except SystemExit as error:
            return str(error)


ours, back = ("bird-boot 1", 0, 130.0), ("", 1, 130.0)
assert result(Unit([ours] * 10), times=10) == (0, 10)
unit = Unit([back])
assert result(unit, back=Path("uboot.bin")) == (0, 1)
assert unit.jumps == ["devmem 0x07000118 32 0x42534601\n"]
unit = Unit([ours, ours], ready="123")
assert result(unit, times=2) == (1, 1) and unit.boot == 1, "read the first failure before any restart"
for what, unit, more in (
        ("the card's own loader", Unit([ours, ("", 2, 0.1)]), dict(times=2)),
        ("another loader", Unit([("", 1, 130.0)]), {}),
        ("another loader", Unit([ours]), dict(back=Path("x"))),
        ("restarted by itself", Unit([ours], dies=True), {}),
        ("not clean", Unit([ours], last=("", 1, 0.1)), {}),
        ("not clean", Unit([ours], last=ours), {})):
    said = result(unit, **more)
    assert isinstance(said, str) and what in said, (what, said)

# A bird-boot in two parts with U-Boot behind it. ends: who had to start the card's own build.
two, trial, spare = dict(back=Path("x"), start=Path("START")), "bird.trial=1", "bird.trial=1 bird.spare=1"
theirs, own = ("", 1, 0.1), ("", 0, 0.1)
for ends, how, words, fine in (
        ("start", ours, trial, True), ("start", ours, spare, False), ("start", ("", 0, 130.0), "", False),
        ("spare", ours, spare, True), ("spare", ours, trial, False),
        ("uboot", ("", 2, 130.0), "", True), ("uboot", ours, trial, False), ("uboot", ("", 0, 130.0), trial, False),
        ("restart", theirs, "", True), ("restart", own, "", False), ("restart", ("", 1, 130.0), "", False)):
    unit = Unit([how], words=words)
    said = result(unit, ends=ends, **two)
    assert (said == (0, 1)) is fine, (ends, how, words, said)
    assert unit.jumps == [""], "START counts from zero"

# The way back's sector: U-Boot lies there in one piece.
with tempfile.TemporaryDirectory() as folder:
    boot, proper = Path(folder), bytes(range(256)) * 700 + b"end"
    (boot / "extlinux").mkdir()
    (boot / "extlinux/extlinux.conf").write_text("LABEL BIRD\n  APPEND bird_release=v1 quiet\n")
    for name in ("KERNEL", "bird-initramfs.cpio.gz", "dtb.img"):
        (boot / name).write_bytes(name.encode() * 900)
    space.update(device_tree=lambda blob: blob)
    image = TRIAL["image"]
    import runpy as real
    image.__globals__.update(runpy=real, device_tree=lambda blob: blob)
    release, disk, at = image(boot, uboot=proper, fed=True)
    assert release == "v1" and disk[at * 512:at * 512 + len(proper)] == proper
    assert b"UBOOT   BIN" not in image(boot, fed=True)[1]
print("ok - bird-boot's trials notice another loader, a restart and a start that never gets ready")
